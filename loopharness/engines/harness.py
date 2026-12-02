"""LoopHarness 核心 —— 五阶段 + Agent Loop。

整个 Agent 的秘密就在这里，而且只有一件事：

    模型在循环里根据环境反馈调用工具。

没有流程编排、没有 DAG、没有节点连线。所谓「26 个内置工具、子代理、
记忆、计划」，扒开看全是一张不断变长的工具清单 + 一个 while 循环。

一次 chat() 走完五阶段（与 LoopHarness 原版一致）：

    1. checkpoint      输入守卫（被拦的输入不进模型，省 token）
    2. 组装上下文       system + 工具清单 + 记忆 + 历史 + 新输入
    3. runLoop         step 1..MAX_STEPS：调模型 → 有 tool_calls 就执行 → 回填观察
    4. 输出守卫        敏感内容替换
    5. 回写历史 + 压缩  超阈值则把旧历史交给模型摘要

可观测性不是事后加的日志，而是骨架的一部分：每一步都 emit 一个事件，
前端据此实时画出时序图、上下文拆账、压缩水位。
"""
import json
import time
import uuid

from .. import compaction
from ..approval import ApprovalGate
from ..constants import MAX_STEPS, MAX_TOOL_RESULT
from ..events import Trace
from ..guardrails import Guardrails
from ..llm import Message
from ..memory import Memory, Todos
from ..prompting import SYSTEM_PROMPT, build_system_prompt
from ..session_context import SessionContext
from ..tokens import breakdown, estimate


class Harness:
    """一个会话一个 Harness 实例：独立的工具箱、记忆、历史、审批闸门。"""

    engine_name = "native"

    def __init__(self, model, toolbox, workspace=".", guardrails=None,
                 session_id: str | None = None):
        self.model = model
        self.toolbox = toolbox
        self.workspace = workspace
        self.guardrails = guardrails or Guardrails()
        self.session_id = session_id or uuid.uuid4().hex[:12]

        self.history: list[Message] = []
        self.memory = Memory()
        self.todos = Todos()
        self.gate = ApprovalGate()

        #: 无前端时的审批策略：None = 真等人（HTTP 场景）；
        #: "allow"/"deny" = 自动决策（冒烟测试、CI 场景）
        self.auto_approve: str | None = None

        # 上一回合的观测快照，供前端首屏渲染
        self.last_context: dict | None = None
        self.last_seq: list[dict] = []
        self.last_compaction: dict | None = None

    # ================================================================ 主入口

    def chat(self, user_input: str, on_event=None) -> dict:
        """跑完一个完整回合。on_event(Event) 用于 SSE 实时推送。"""
        trace = Trace(on_event=on_event)
        started = time.time()
        seq: list[dict] = []

        def note(lane, kind, label, detail="", loop=0):
            seq.append(
                {"lane": lane, "kind": kind, "label": label, "detail": detail, "loop": loop}
            )

        trace.emit("turn.start", input=user_input, sessionId=self.session_id)

        # ---------------------------------------------- 阶段 1：输入守卫
        verdict = self.guardrails.checkpoint(user_input)
        trace.emit(
            "guard.input",
            ok=verdict.ok,
            detail=verdict.reason,
        )
        note("harness", "guard", "输入守卫" + (" ✓" if verdict.ok else " ✗"), verdict.reason)

        if not verdict.ok:
            answer = f"请求已被输入守卫拦截：{verdict.reason}"
            trace.emit("guard.block", detail=verdict.reason)
            trace.emit(
                "turn.end",
                answer=answer,
                tokens=0,
                ms=int((time.time() - started) * 1000),
                loopCount=0,
                seq=seq,
                blocked=True,
            )
            return self._finish(answer, trace, started, seq, loop_count=0, blocked=True)

        # ---------------------------------------------- 阶段 2：组装上下文
        messages = self._build_messages(user_input)
        ctx = breakdown(
            messages[1:],           # 不含 system
            self.toolbox.schemas(),
            messages[0].content,
        )
        self.last_context = ctx
        trace.emit("context.build", **ctx)
        note("harness", "note", "组装上下文", f"{ctx['msgCount']} msgs · {ctx['total']} tok")

        mem = self.memory.all()
        if mem:
            note("harness", "note", "跨轮记忆", " · ".join(f"{k}={v}" for k, v in mem.items()))
        else:
            note("harness", "note", "跨轮记忆", "空")

        # ---------------------------------------------- 阶段 3：Agent Loop
        answer, loop_count = self._run_loop(messages, trace, note)

        # ---------------------------------------------- 阶段 4：输出守卫
        answer, rewritten = self.guardrails.check_output(answer)
        trace.emit("guard.output", ok=not rewritten, detail="输出守卫放行" if not rewritten else "敏感内容已替换")
        note("harness", "guard", "输出守卫" + (" ✓" if not rewritten else " ✗"))

        # ---------------------------------------------- 阶段 5：回写 + 压缩
        self.history.append(Message.user(user_input))
        self.history.append(Message.assistant(answer))

        compact_stats = None
        if compaction.should_compact(len(self.history)):
            preview = compaction.plan(len(self.history))
            trace.emit("compaction.plan", **preview)
            new_hist, compact_stats = compaction.compact(self.model, self.history)
            self.history = new_hist
            self.last_compaction = compact_stats
            trace.emit("compaction", **compact_stats)
            note(
                "harness", "note", "上下文压缩",
                f"{compact_stats['before']} → {compact_stats['after']} 条"
                f"（摘要 {compact_stats['old']} 条 + 保留 {compact_stats['keep']} 条）",
            )
        else:
            # 未触发也要把水位告诉前端，右侧卡片才能画进度条
            trace.emit("compaction.watermark", **compaction.plan(len(self.history)))

        ms = int((time.time() - started) * 1000)

        # 回合结束时重新拆一次账：此时 messages 里已经有了本轮的助手消息和
        # 工具结果。只在调用模型前统计的话，「工具结果」永远是 0 —— 但那恰恰
        # 是用户最想看的一项（工具输出往往吃掉大量 token）。
        final_ctx = breakdown(
            messages[1:],
            self.toolbox.schemas(),
            messages[0].content,
        )
        self.last_context = final_ctx
        trace.emit("context.build", **final_ctx)
        total_tokens = final_ctx.get("total", 0)

        trace.emit(
            "turn.end",
            answer=answer,
            tokens=total_tokens,
            ms=ms,
            loopCount=loop_count,
            seq=seq,
            compaction=compact_stats,
            context=final_ctx,
        )
        return self._finish(answer, trace, started, seq, loop_count, total_tokens)

    # ================================================================ Loop

    def _run_loop(self, messages: list[Message], trace: Trace, note) -> tuple[str, int]:
        """模型在循环里根据环境反馈调用工具 —— Agent 的全部秘密。"""
        tool_round = 0
        final_text = ""

        for step in range(1, MAX_STEPS + 1):
            trace.emit("loop.step", step=step, phase="model")
            note("harness", "call", f"第{step}轮 调用", "", loop=step)

            try:
                resp = self.model.chat(
                    messages,
                    tools=self.toolbox.schemas(),
                    on_delta=lambda t: trace.emit("model.delta", text=t),
                )
            except Exception as e:
                msg = f"模型调用失败：{e}"
                trace.emit("model.error", detail=msg)
                note("model", "return", "调用失败", str(e)[:80], loop=step)
                return msg, step

            # 无工具调用 → 收敛
            if not resp.tool_calls:
                final_text = resp.content or ""
                trace.emit("model.final", text=final_text[:400])
                note("model", "return", "最终文本流", final_text[:60].replace("\n", " "), loop=step)
                return final_text, step

            # 有工具调用 → 执行并回填
            trace.emit(
                "model.toolcalls",
                calls=[
                    {"id": c.id, "name": c.name, "args": c.arguments} for c in resp.tool_calls
                ],
                step=step,
            )
            for c in resp.tool_calls:
                argtext = _brief_args(c.arguments)
                note("model", "call", c.name, argtext, loop=step)

            messages.append(Message.assistant(resp.content or "", tool_calls=[c.to_openai() for c in resp.tool_calls]))

            for c in resp.tool_calls:
                tool_round += 1
                result_text = self._invoke_tool(c, trace, note, step)
                messages.append(Message.tool_result(c.id, c.name, result_text))

            # 保险丝：工具轮数达到上限
            if tool_round >= MAX_STEPS:
                break

        fuse = (
            f"已达最大步数 {MAX_STEPS}，保险丝熔断，循环终止。"
            "已获得的信息如下，请补充更明确的指令后重试。"
        )
        trace.emit("guard.fuse", detail=fuse)
        note("harness", "guard", "保险丝熔断", f"达到 {MAX_STEPS} 步上限")
        return final_text or fuse, MAX_STEPS

    # ================================================================ 工具

    def _invoke_tool(self, call, trace: Trace, note, step: int) -> str:
        """执行单个工具调用：守卫 → 审批 → 执行 → 观察。"""
        name = call.name
        args = call.arguments or {}

        trace.emit("tool.start", callId=call.id, name=name, args=args, step=step)

        # ---- 工具守卫
        verdict = self.guardrails.check_tool(name, args)
        if not verdict.ok:
            trace.emit("guard.tool", ok=False, name=name, detail=verdict.reason, callId=call.id)
            note("harness", "guard", f"守卫拦截 · {name}", verdict.reason, loop=step)
            out = f"工具 {name} 被守卫拦截：{verdict.reason}"
            trace.emit("tool.end", callId=call.id, name=name, ok=False, ms=0, result=out)
            return out

        # ---- 人工审批
        if verdict.needs_approval:
            command = args.get("command", "")
            trace.emit(
                "approval.req",
                callId=call.id,
                name=name,
                command=command,
                reason=verdict.reason,
                timeoutMs=self.gate.DEFAULT_TIMEOUT_MS,
            )
            note("harness", "guard", "请求批准", command[:50], loop=step)

            if self.auto_approve:
                # 无前端场景（冒烟/CI）：按预设策略直接决策，不阻塞
                decision = self.auto_approve
            else:
                decision = self.gate.request(call.id, name, command, verdict.reason)
            trace.emit("approval.res", callId=call.id, decision=decision, name=name)

            if decision == "deny":
                note("harness", "guard", "审批拒绝", f"{name} 未获批准", loop=step)
                out = (
                    f"用户拒绝了这次执行（{verdict.reason}）。"
                    "请换一种不需要该命令的方式，或向用户说明为什么需要它。"
                )
                trace.emit("tool.end", callId=call.id, name=name, ok=False, ms=0, result=out)
                return out
            note("harness", "note", "审批通过", decision, loop=step)

        # ---- 执行
        tool = self.toolbox.get(name)
        if tool is None:
            out = f"未知工具：{name}"
            trace.emit("tool.end", callId=call.id, name=name, ok=False, ms=0, result=out)
            return out

        t0 = time.time()
        ctx = SessionContext(self.workspace, self.memory, self.todos)
        try:
            result = tool.run(args, ctx)
        except Exception as e:
            result = type("R", (), {"ok": False, "content": f"工具异常：{e}", "meta": {}})()
        ms = int((time.time() - t0) * 1000)

        text = result.as_text()
        truncated = len(text) > MAX_TOOL_RESULT
        if truncated:
            text = text[:MAX_TOOL_RESULT] + f"\n…（已截断，原长 {len(text)} 字符）"

        trace.emit(
            "tool.end",
            callId=call.id,
            name=name,
            ok=result.ok,
            ms=ms,
            result=text[:2000],
            fullLength=len(result.content or ""),
            truncated=truncated,
        )
        note(
            "tool", "return", f"回填 {name}",
            _brief_result(text), loop=step,
        )
        return text

    # ================================================================ 组装

    def _build_messages(self, user_input: str) -> list[Message]:
        """system + 记忆注入 + 历史 + 新输入。

        记忆不走历史：历史会被压缩掉，记忆不会。这是两者必须分开的原因。
        """
        system = build_system_prompt(self.memory, self.todos)
        msgs = [Message.system(system)]
        msgs.extend(self.history)
        msgs.append(Message.user(user_input))
        return msgs

    # ================================================================ 收尾

    def _finish(self, answer, trace, started, seq, loop_count, tokens=None, blocked=False) -> dict:
        self.last_seq = seq
        if tokens is None:
            tokens = (self.last_context or {}).get("total", 0) + estimate(answer)
        return {
            "answer": answer,
            "tokens": tokens,
            "ms": int((time.time() - started) * 1000),
            "loopCount": loop_count,
            "seq": seq,
            "context": self.last_context,
            "compaction": self.last_compaction,
            "blocked": blocked,
        }

    # ================================================================ 状态

    def reset(self) -> None:
        self.history.clear()
        self.memory.clear()
        self.todos.clear()
        self.gate.reset_trust()
        self.gate.cancel_all()
        self.last_context = None
        self.last_seq = []
        self.last_compaction = None

    # ================================================================ 生命周期

    def restore(self, turns: list[dict] | None, memory: dict | None = None) -> None:
        """从持久化的回合恢复历史与记忆（只恢复对话文本，不恢复工具中间态）。"""
        for t in turns or []:
            if t.get("input"):
                self.history.append(Message.user(t["input"]))
            if t.get("answer"):
                self.history.append(Message.assistant(t["answer"]))
        if memory:
            self.memory.load(memory)

    def close(self) -> None:
        """会话被删除时释放等待中的审批，避免线程挂死。"""
        self.gate.cancel_all()

    def state(self) -> dict:
        return {
            "sessionId": self.session_id,
            "history": len(self.history),
            "memory": self.memory.all(),
            "todos": self.todos.all(),
            "tools": self.toolbox.describe(),
            "toolCount": len(self.toolbox),
            "context": self.last_context,
            "compaction": self.last_compaction,
            "watermark": compaction.plan(len(self.history)),
            "seq": self.last_seq,
            "model": getattr(self.model, "name", "unknown"),
        }


# ==================================================================== 工具函数

def _brief_args(args: dict) -> str:
    """把工具参数压成一行短标签，供时序图连线标注。"""
    if not args:
        return ""
    parts = []
    for k, v in args.items():
        s = str(v).replace("\n", " ")
        if len(s) > 28:
            s = s[:28] + "…"
        parts.append(s if len(args) == 1 else f"{k}={s}")
    return " · ".join(parts)


def _brief_result(text: str) -> str:
    one = " ".join((text or "").split())
    return one[:48] + "…" if len(one) > 48 else one
