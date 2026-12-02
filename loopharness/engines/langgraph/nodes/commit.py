"""收尾节点 —— 把本回合写回历史，并重新做一次上下文拆账。

为什么在这里重算拆账：只有跑完工具循环，上下文里才有 tool_calls 和
工具结果；调用模型前统计的话，「工具结果」永远是 0 —— 而那恰恰是
用户最想看的一项。
"""
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.runtime import Runtime

from ....prompting import build_system_prompt
from ..context import RunContext
from ..messages import breakdown_lc


def commit_turn(state: dict, runtime: Runtime[RunContext]) -> dict:
    ctx = runtime.context

    old_history = list(state.get("history") or [])
    working = list(state.get("working") or [])
    user_input = state.get("user_input", "")
    answer = state.get("final_answer", "")

    # 与原生 Harness 同口径：拆账包含本轮 user / tool_calls / tool 结果，
    # 不含最终 assistant 文本（那一条下一轮才进入上下文）。
    system = build_system_prompt(ctx.memory, ctx.todos)
    data = breakdown_lc(old_history + working, ctx.tool_schemas(), system)
    ctx.emit("context.build", **data)

    history = old_history + [
        HumanMessage(content=user_input),
        AIMessage(content=answer),
    ]

    return {"history": history, "working": [], "context": data}