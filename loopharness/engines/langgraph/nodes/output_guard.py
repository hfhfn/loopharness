"""输出守卫节点 —— 敏感内容替换。"""
from langgraph.runtime import Runtime

from ..context import RunContext


def output_guard(state: dict, runtime: Runtime[RunContext]) -> dict:
    ctx = runtime.context
    draft = state.get("draft_answer") or ""

    answer, rewritten = ctx.guardrails.check_output(draft)
    ctx.emit(
        "guard.output", ok=not rewritten,
        detail="输出守卫放行" if not rewritten else "敏感内容已替换",
    )
    ctx.note("harness", "guard", "输出守卫" + (" ✓" if not rewritten else " ✗"))

    return {"final_answer": answer}