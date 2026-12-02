"""输入守卫节点 —— 被拦的输入不进入模型，也不消耗模型预算。"""
from langgraph.runtime import Runtime

from ..context import RunContext


def guard_input(state: dict, runtime: Runtime[RunContext]) -> dict:
    ctx = runtime.context
    text = state.get("user_input", "")

    verdict = ctx.guardrails.checkpoint(text)
    ctx.emit("guard.input", ok=verdict.ok, detail=verdict.reason)
    ctx.note(
        "harness", "guard",
        "输入守卫" + (" ✓" if verdict.ok else " ✗"),
        verdict.reason,
    )

    if not verdict.ok:
        answer = f"请求已被输入守卫拦截：{verdict.reason}"
        ctx.emit("guard.block", detail=verdict.reason)
        return {"blocked": True, "final_answer": answer}

    return {"blocked": False}