"""LangGraph 引擎 —— 与原生 Harness 同一套外部契约。

对 server.py 来说，它只需要一个对象具备：chat(message, on_event) →
{answer, tokens, ms, loopCount, seq, context, compaction}，外加
session_id / memory / gate / state() / reset()。GraphSession 全部满足，
所以 HTTP、SSE、前端三栏和审批接口都不用改。

内部则完全交给 LangGraph：
  - StateGraph 负责节点与条件边
  - InMemorySaver 负责每个 thread_id 的检查点
  - interrupt() / Command(resume=...) 负责人工审批
"""
import time
import uuid
from typing import Any

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from ...approval import ApprovalGate
from ...compaction import plan
from ...events import Trace
from ...guardrails import Guardrails
from ...memory import Memory, Todos
from ...tokens import estimate
from .context import RunContext
from .graph import build_graph
from .messages import from_turns
from .models import model_name
from .state import initial_state


class GraphSession:
    """一个会话一个 GraphSession：独立检查点、记忆、待办、审批闸门。"""

    engine_name = "langgraph"

    def __init__(self, model, toolbox, workspace: str = ".", guardrails=None,
                 session_id: str | None = None, config: dict | None = None,
                 checkpointer=None):
        self.model = model
        self.toolbox = toolbox
        self.workspace = workspace
        self.guardrails = guardrails or Guardrails()
        self.session_id = session_id or uuid.uuid4().hex[:12]
        self.config = config or {}

        self.memory = Memory()
        self.todos = Todos()
        self.gate = ApprovalGate()

        #: 无前端场景（冒烟/CI）的审批策略：None = 真等人
        self.auto_approve: str | None = None

        self.checkpointer = checkpointer or InMemorySaver()
        self.graph = build_graph(self.checkpointer)
        self.thread_id = self.session_id

        self._seed_history: list = []
        self._closed = False

        self.last_seq: list[dict] = []
        self.last_context: dict | None = None
        self.last_compaction: dict | None = None

    # ================================================================ 生命周期

    def restore(self, turns: list[dict] | None, memory: dict | None = None) -> None:
        """从持久化回合恢复历史与记忆。检查点为空时，下一轮把它们注入图状态。"""
        self._seed_history = from_turns(turns)
        if memory:
            self.memory.load(memory)

    def close(self) -> None:
        self.gate.cancel_all()
        try:
            self.checkpointer.delete_thread(self.thread_id)
        except Exception:
            pass
        self._closed = True

    def reset(self) -> None:
        self.memory.clear()
        self.todos.clear()
        self.gate.reset_trust()
        self.gate.cancel_all()

        try:
            self.checkpointer.delete_thread(self.thread_id)
        except Exception:
            # 极端情况下退化为换一个 thread_id，旧检查点不再被引用
            self.thread_id = f"{self.session_id}:{uuid.uuid4().hex[:8]}"

        self._seed_history = []
        self.last_seq = []
        self.last_context = None
        self.last_compaction = None

    # ================================================================ 主入口

    def chat(self, user_input: str, on_event=None) -> dict:
        trace = Trace(on_event=on_event)
        seq: list[dict] = []
        started = time.time()

        run_ctx = RunContext(
            session_id=self.session_id,
            workspace=self.workspace,
            model=self.model,
            toolbox=self.toolbox,
            guardrails=self.guardrails,
            memory=self.memory,
            todos=self.todos,
            trace=trace,
            seq=seq,
            gate_timeout_ms=ApprovalGate.DEFAULT_TIMEOUT_MS,
        )
        config = self._config()

        trace.emit("turn.start", input=user_input, sessionId=self.session_id)

        try:
            payload: dict[str, Any] = initial_state(user_input)
            payload["working"] = [HumanMessage(content=user_input)]

            checkpoint = self.graph.get_state(config).values or {}
            if self._seed_history and not checkpoint.get("history"):
                payload["history"] = self._seed_history
            else:
                # 不把 history 作为输入发回去，否则会覆盖检查点里的跨轮历史
                payload.pop("history", None)
            # compaction 只从检查点读取，不作为每轮输入覆盖
            payload.pop("compaction", None)

            self._drive(payload, config, run_ctx)
            final = self.graph.get_state(config).values or {}
        except Exception as exc:  # 引擎级异常也要让前端拿到一张完整的回合
            message = f"引擎执行失败：{exc}"
            trace.emit("model.error", detail=message)
            trace.emit(
                "turn.end", answer=message, tokens=0,
                ms=int((time.time() - started) * 1000),
                loopCount=0, seq=seq, compaction=None, context=None,
            )
            self.last_seq = list(seq)
            return {
                "answer": message,
                "tokens": 0,
                "ms": int((time.time() - started) * 1000),
                "loopCount": 0,
                "seq": self.last_seq,
                "context": None,
                "compaction": self.last_compaction,
                "blocked": False,
            }

        answer = final.get("final_answer") or final.get("draft_answer") or ""
        context = final.get("context")
        blocked = bool(final.get("blocked"))
        loop_count = int(final.get("step", 0) or 0)
        tokens = 0 if blocked else (context or {}).get("total", 0) or estimate(answer)
        compaction = final.get("turn_compaction")
        ms = int((time.time() - started) * 1000)

        trace.emit(
            "turn.end",
            answer=answer,
            tokens=tokens,
            ms=ms,
            loopCount=loop_count,
            seq=seq,
            compaction=compaction,
            context=context,
            blocked=blocked,
        )

        self.last_seq = list(seq)
        self.last_context = context
        if final.get("compaction"):
            self.last_compaction = final["compaction"]

        return {
            "answer": answer,
            "tokens": tokens,
            "ms": ms,
            "loopCount": loop_count,
            "seq": self.last_seq,
            "context": context,
            "compaction": self.last_compaction,
            "blocked": blocked,
        }

    # ================================================================ 驱动

    def _config(self) -> dict:
        return {"configurable": {"thread_id": self.thread_id}}

    def _drive(self, payload, config: dict, ctx: RunContext) -> None:
        """跑图，遇到 __interrupt__ 就等人，然后 Command(resume) 继续。"""
        pending = payload

        while True:
            paused = False
            for chunk in self.graph.stream(
                pending, config, context=ctx, stream_mode="updates",
            ):
                if "__interrupt__" not in chunk:
                    continue

                interrupt_obj = chunk["__interrupt__"][0]
                data = dict(interrupt_obj.value or {})

                call_id = data.get("callId")
                name = data.get("name", "")
                command = data.get("command", "")
                reason = data.get("reason", "")
                timeout_ms = int(data.get("timeoutMs") or ctx.gate_timeout_ms)

                step = int(
                    (self.graph.get_state(config).values or {}).get("step", 0) or 0
                )

                ctx.emit(
                    "approval.req", callId=call_id, name=name,
                    command=command, reason=reason, timeoutMs=timeout_ms,
                )
                ctx.note("harness", "guard", "请求批准",
                         str(command)[:50], loop=step)

                if self.auto_approve:
                    decision = self.auto_approve
                else:
                    decision = self.gate.request(
                        call_id, name, command, reason, timeout_ms=timeout_ms,
                    )

                ctx.emit("approval.res", callId=call_id,
                         decision=decision, name=name)

                if decision == "deny":
                    ctx.note("harness", "guard", "审批拒绝",
                             f"{name} 未获批准", loop=step)
                else:
                    ctx.note("harness", "note", "审批通过", decision, loop=step)

                pending = Command(resume=decision)
                paused = True
                break

            if not paused:
                return

    # ================================================================ 状态

    def state(self) -> dict:
        try:
            final = self.graph.get_state(self._config()).values or {}
        except Exception:
            final = {}

        history = final.get("history") or []
        return {
            "sessionId": self.session_id,
            "history": len(history),
            "memory": self.memory.all(),
            "todos": self.todos.all(),
            "tools": self.toolbox.describe(),
            "toolCount": len(self.toolbox),
            "context": final.get("context") or self.last_context,
            "compaction": final.get("compaction") or self.last_compaction,
            "watermark": plan(len(history)),
            "seq": self.last_seq,
            "model": model_name(self.model),
        }