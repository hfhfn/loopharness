"""条件边：只做纯路由，不产生副作用。

副作用（emit / note）一律留在节点里，路由函数只读状态。这样图在
重放、可视化或单元测试时不会因为「路由顺便发了事件」而难以推理。
"""
from ...constants import MAX_STEPS


def after_input_guard(state: dict) -> str:
    return "end" if state.get("blocked") else "prepare"


def after_model(state: dict) -> str:
    if state.get("model_error"):
        return "output_guard"

    step = int(state.get("step", 0) or 0)
    working = state.get("working") or []
    last = working[-1] if working else None
    has_calls = bool(getattr(last, "tool_calls", None))

    if has_calls and step < MAX_STEPS:
        return "tools"
    return "output_guard"