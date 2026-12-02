"""模型节点 —— 调用绑定了工具 schema 的 ChatModel。"""
from langchain_core.messages import AIMessage, SystemMessage
from langgraph.runtime import Runtime

from ....prompting import build_system_prompt
from ..context import RunContext
from ..messages import brief_args, content_text


def _slices(text: str, size: int = 8) -> list[str]:
    return [text[i:i + size] for i in range(0, len(text), size)]


def call_model(state: dict, runtime: Runtime[RunContext]) -> dict:
    ctx = runtime.context
    step = int(state.get("step", 0) or 0) + 1

    ctx.emit("loop.step", step=step, phase="model")
    ctx.note("harness", "call", f"第{step}轮 调用", "", loop=step)

    system = build_system_prompt(ctx.memory, ctx.todos)
    messages = (
        [SystemMessage(content=system)]
        + list(state.get("history") or [])
        + list(state.get("working") or [])
    )

    try:
        bound = ctx.model.bind_tools(ctx.tool_schemas())
        chunks = []
        for chunk in bound.stream(messages):
            chunks.append(chunk)
            text = content_text(getattr(chunk, "content", ""))
            for piece in _slices(text):
                if piece:
                    ctx.emit("model.delta", text=piece)

        if not chunks:
            raise RuntimeError("模型没有返回任何内容")

        merged = chunks[0]
        for chunk in chunks[1:]:
            merged = merged + chunk

        content = content_text(getattr(merged, "content", ""))
        tool_calls = list(getattr(merged, "tool_calls", []) or [])
        ai_message = AIMessage(content=content, tool_calls=tool_calls)
    except Exception as exc:  # 模型/网络错误不应让整张图崩溃
        message = f"模型调用失败：{exc}"
        ctx.emit("model.error", detail=message)
        ctx.note("model", "return", "调用失败", str(exc)[:80], loop=step)
        return {"draft_answer": message, "step": step, "model_error": True}

    if ai_message.tool_calls:
        ctx.emit(
            "model.toolcalls",
            calls=[
                {"id": call.get("id"), "name": call.get("name"),
                 "args": call.get("args") or {}}
                for call in ai_message.tool_calls
            ],
            step=step,
        )
        for call in ai_message.tool_calls:
            ctx.note(
                "model", "call", call.get("name") or "",
                brief_args(call.get("args") or {}), loop=step,
            )

        if step >= ctx.max_steps:
            fuse = (
                f"已达最大步数 {ctx.max_steps}，保险丝熔断，循环终止。"
                "已获得的信息如下，请补充更明确的指令后重试。"
            )
            ctx.emit("guard.fuse", detail=fuse)
            ctx.note("harness", "guard", "保险丝熔断", f"达到 {ctx.max_steps} 步上限")
            return {"draft_answer": fuse, "step": step}

        return {
            "working": list(state.get("working") or []) + [ai_message],
            "step": step,
        }

    content = content_text(ai_message.content)
    ctx.emit("model.final", text=content[:400])
    ctx.note(
        "model", "return", "最终文本流",
        content[:60].replace("\n", " "), loop=step,
    )
    return {"draft_answer": content, "step": step}