"""LangGraph 的共享状态。

刻意不复用 MessagesState / add_messages，而是把「本轮工作消息」和
「跨轮对话历史」分开：

    history   已完成回合的 user/assistant 消息，压缩只作用于它
    working   本回合的 user / assistant(tool_calls) / ToolMessage

这样上下文压缩的口径与原生引擎一致（只数 user+assistant），工具调用
中间态也不会永久堆积在检查点里。状态是普通的 TypedDict，默认 reducer
为「后写覆盖」，节点返回完整列表即可。
"""
from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    # 输入
    user_input: str

    # 对话
    history: list[Any]       # list[BaseMessage]，跨轮
    working: list[Any]       # list[BaseMessage]，本回合

    # 循环控制
    step: int                # 已调用的模型次数
    draft_answer: str
    final_answer: str
    blocked: bool
    model_error: bool

    # 观测
    context: dict | None
    compaction: dict | None          # 最近一次成功压缩（跨轮保留）
    turn_compaction: dict | None     # 本回合是否触发压缩


def initial_state(user_input: str, seed_history: list[Any] | None = None,
                  last_compaction: dict | None = None) -> AgentState:
    return {
        "user_input": user_input,
        "history": list(seed_history or []),
        "working": [],
        "step": 0,
        "draft_answer": "",
        "final_answer": "",
        "blocked": False,
        "model_error": False,
        "context": None,
        "compaction": last_compaction,
        "turn_compaction": None,
    }