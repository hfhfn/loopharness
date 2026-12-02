"""学习模式场景会话 —— 一个 stepId 一个实例。"""
import time

from . import paths  # noqa: F401  导入即挂载 ToyAgent-Python 到 sys.path
from .context import context_breakdown
from .mapping import (PENDING_ASK_PATTERN, PENDING_MARKERS, PENDING_OPTIONS,
                      TRACE_MAP, compaction_meta, count_loops, trace_to_seq,
                      _orient_notes)

# ---------------------------------------------------------------- 场景会话

class LearnSession:
    """一个 ToyAgent 场景实例 + 它的对话历史。

    每个 (mode, stepId) 一个实例，状态活在实例里（ToyAgent 的场景是有状态的：
    记忆、挂起审批、定时任务都存在 self 上）。
    """

    def __init__(self, step_id: str):
        self.step_id = step_id
        self.turns = []          # [{input, answer, seq, ms}]
        self._agent = None
        self._error = None
        self._create()

    def _create(self):
        try:
            from toyagent import agents

            if self.step_id not in agents.SCENARIO_ORDER:
                raise ValueError(f"未知场景：{self.step_id}")
            self._agent = agents.create_agent(self.step_id)
        except Exception as e:
            self._error = str(e)
            self._agent = None

    @property
    def ok(self) -> bool:
        return self._agent is not None

    @property
    def error(self) -> str:
        return self._error or ""

    def name(self) -> str:
        if not self._agent:
            return self.step_id
        try:
            return self._agent.name()
        except Exception:
            return self.step_id

    def chat(self, text: str, on_event=None) -> dict:
        """跑一轮，返回 {answer, seq, ms, pending, loopCount}。

        on_event(Event) 用于 SSE 实时推送。trace 是同步产生的（ToyAgent 不流式），
        所以这里做「假流式」：把答案按块吐出，让前端有打字感。
        """
        from ..events import Trace

        trace = Trace(on_event=on_event)
        started = time.time()

        trace.emit("learn.start", stepId=self.step_id, name=self.name())

        if not self.ok:
            msg = f"场景 {self.step_id} 加载失败：{self.error}"
            trace.emit("model.error", detail=msg)
            trace.emit("turn.end", answer=msg, seq=[], tokens=0, ms=0, loopCount=0)
            return {"answer": msg, "seq": [], "ms": 0, "pending": None, "loopCount": 0}

        try:
            answer = self._agent.chat(text)
        except Exception as e:
            msg = f"场景执行出错：{e}"
            trace.emit("model.error", detail=msg)
            trace.emit("turn.end", answer=msg, seq=[], tokens=0, ms=0, loopCount=0)
            return {"answer": msg, "seq": [], "ms": 0, "pending": None, "loopCount": 0}

        answer = answer or ""
        raw_trace = []
        try:
            raw_trace = self._agent.trace() or []
        except Exception:
            pass

        seq = trace_to_seq(raw_trace)

        # 纯 note 场景（提示词工程 / 注册表 / 工作流 / 多智能体）补方向感，
        # 否则图上是一串没有箭头的方框，看不出谁在做什么。
        seq = _orient_notes(seq)

        # step01 这类「最小 MVP」没有 trace（它就是一次直连模型调用，
        # 没有策略、没有工具）。但不画任何动线会让右侧时序图空着 ——
        # 学习者反而看不到「最小」到底有多小。这里补一条最朴素的动线：
        #   输入 → Harness 组装 → 模型调用 → 模型回传 → 最终答案
        if not seq:
            seq = [
                {"lane": "harness", "kind": "note", "label": "组装请求",
                 "detail": "只有一条 user 消息，没有任何策略", "loop": 0},
                {"lane": "harness", "kind": "call", "label": "第1轮 调用",
                 "detail": "", "loop": 1},
                {"lane": "model", "kind": "return", "label": "模型直接作答",
                 "detail": (answer or "")[:80].replace("\n", " "), "loop": 1},
            ]

        loop_count = count_loops(seq)

        # 压缩状态：只有 step05/18 真的做了历史压缩，step17 做 token 预算裁剪。
        # 其余场景如实标注「本场景不涉及」，而不是笼统说全部不实现。
        comp = self._compaction_state(raw_trace, seq)

        # 上下文拆账：用 trace 里真实的「上下文里装了什么」聚合，
        # 而不是笼统说「本场景不提供」。
        from ..tokens import estimate as _est
        ctx = context_breakdown(raw_trace, _est)

        # trace 逐条推送（前端能看见每一步依次亮起）
        for node in seq:
            typ = next((k for k, v in TRACE_MAP.items()
                        if v == (node["lane"], node["kind"])), "note")
            trace.emit("learn.step", **node)

        # 假流式吐答案
        for i in range(0, len(answer), 8):
            trace.emit("model.delta", text=answer[i:i + 8])

        # 挂起态检测：ToyAgent 的审批/提问是文本挂起，不是 UI 卡片
        pending = None
        is_approval = any(m in answer for m in PENDING_MARKERS) and "批准" in answer
        is_ask = (not is_approval) and (
            any(m in answer for m in PENDING_MARKERS)
            or bool(PENDING_ASK_PATTERN.search(answer))
        )
        if is_approval or is_ask:
            kind = "approval" if is_approval else "ask"
            pending = {"kind": kind, "options": PENDING_OPTIONS.get(kind, [])}
            trace.emit("learn.pending", **pending)

        ms = int((time.time() - started) * 1000)
        tokens = _estimate_tokens(text, answer)

        trace.emit(
            "turn.end",
            answer=answer,
            seq=seq,
            tokens=tokens,
            ms=ms,
            loopCount=loop_count,
            pending=pending,
            traceCount=len(raw_trace),
            compaction=comp,
            context=ctx,
        )

        turn = {
            "input": text, "answer": answer, "seq": seq,
            "ms": ms, "pending": pending, "loopCount": loop_count,
            "tokens": tokens, "compaction": comp, "context": ctx,
        }
        self.turns.append(turn)
        return turn

    def _compaction_state(self, raw_trace: list, seq: list) -> dict:
        """读出本场景真实的压缩状态。

        ToyAgent 里只有三个场景碰上下文窗口：
          step05 历史超 8 条 → 摘掉最旧 2 条（MAX_ROUNDS=4）
          step17 预估超 100 token → 丢弃最早若干条（BUDGET_TOKENS=100）
          step18 历史超 10 条 → 只留最近 6 条（COMPRESS_THRESHOLD=10）
        其余 23 个场景不涉及压缩。如实说明比统一写「不适用」有用得多。
        """
        a = self._agent
        hist = None
        for attr in ("_history", "_messages", "_msgs"):
            v = getattr(a, attr, None)
            if isinstance(v, list):
                hist = v
                break
        summary = None
        for attr in ("_summary", "_digest"):
            v = getattr(a, attr, None)
            if isinstance(v, str):
                summary = v
                break

        # 本轮是否真的触发了压缩（trace 里有 compress 事件）
        fired = [t for t in (raw_trace or []) if (t.get("type") or "") == "compress"]

        n = len(hist) if hist is not None else 0
        base = compaction_meta(self.step_id)
        if not base.get("applies"):
            return {**base, "watermark": n}

        return {
            **base,
            "watermark": n,
            "fired": bool(fired),
            "detail": (fired[-1].get("detail") or "") if fired else "",
            "summaryLen": len(summary or ""),
        }

    def reset(self):
        """重建实例 —— 清空记忆、挂起态、定时任务。"""
        self._close_jobs()
        self.turns = []
        self._create()

    def _close_jobs(self):
        """step26 的定时任务必须显式取消，否则进程退出时线程挂住。"""
        a = self._agent
        if a is None:
            return
        for attr in ("_jobs", "_tasks"):
            jobs = getattr(a, attr, None)
            if isinstance(jobs, dict):
                for h in list(jobs.values()):
                    try:
                        h.cancel()
                    except Exception:
                        pass

    def state(self) -> dict:
        return {
            "stepId": self.step_id,
            "name": self.name(),
            "ok": self.ok,
            "error": self.error,
            "turns": self.turns,
        }


def _estimate_tokens(q: str, a: str) -> int:
    from ..tokens import estimate

    return estimate(q) + estimate(a)
