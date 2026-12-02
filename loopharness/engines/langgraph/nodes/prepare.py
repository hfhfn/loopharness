"""上下文组装节点 —— system + 记忆 + 待办 + 历史 + 本轮输入。"""
from langgraph.runtime import Runtime

from ....prompting import build_system_prompt
from ..context import RunContext
from ..messages import breakdown_lc


def prepare(state: dict, runtime: Runtime[RunContext]) -> dict:
    ctx = runtime.context

    system = build_system_prompt(ctx.memory, ctx.todos)
    messages = list(state.get("history") or []) + list(state.get("working") or [])
    data = breakdown_lc(messages, ctx.tool_schemas(), system)
    ctx.emit("context.build", **data)
    ctx.note(
        "harness", "note", "组装上下文",
        f"{data['msgCount']} msgs · {data['total']} tok",
    )

    facts = ctx.memory.all()
    if facts:
        ctx.note(
            "harness", "note", "跨轮记忆",
            " · ".join(f"{k}={v}" for k, v in facts.items()),
        )
    else:
        ctx.note("harness", "note", "跨轮记忆", "空")

    return {"context": data}