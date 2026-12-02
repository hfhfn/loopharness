"""一次图运行的依赖容器。

不属于图状态、但节点需要的东西都放在这里，通过 LangGraph 的
``context_schema`` 传进来：模型、工具表、记忆、事件发射器、时序图缓冲。

这样做的两个好处：
1. 检查点里只存可序列化的对话状态，不存模型/工具/锁；
2. 模型热替换只需要换 GraphSession.model，下一轮 context 自然用新模型。
"""
from dataclasses import dataclass, field
from typing import Any, Callable

from ...constants import MAX_STEPS
from ...events import Trace
from ...session_context import SessionContext


@dataclass
class RunContext:
    session_id: str
    workspace: str
    model: Any
    toolbox: Any
    guardrails: Any
    memory: Any
    todos: Any
    trace: Trace
    seq: list[dict] = field(default_factory=list)
    max_steps: int = MAX_STEPS
    gate_timeout_ms: int = 120_000

    # ---------------------------------------------------------------- 事件

    def emit(self, type_: str, **data) -> None:
        self.trace.emit(type_, **data)

    def note(self, lane: str, kind: str, label: str, detail: str = "", loop: int = 0) -> None:
        """追加一个时序图节点（与原生 Harness 的 note 完全同构）。"""
        self.seq.append({
            "lane": lane,
            "kind": kind,
            "label": label,
            "detail": detail or "",
            "loop": loop,
        })

    # ---------------------------------------------------------------- 工具

    def tool_schemas(self) -> list[dict]:
        return self.toolbox.schemas()

    def tool_context(self) -> SessionContext:
        return SessionContext(self.workspace, self.memory, self.todos)