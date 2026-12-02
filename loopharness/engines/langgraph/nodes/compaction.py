"""压缩节点 —— 超阈值时把旧历史交给模型摘要。

策略与原版完全一致：阈值 16 条 / 保留最近 6 条 / 摘要失败有兜底。
区别只在于摘要调用走 LangChain 的 ``model.invoke``。
"""
from langchain_core.messages import (AIMessage, BaseMessage, HumanMessage,
                                     SystemMessage, ToolMessage)
from langgraph.runtime import Runtime

from ....compaction import (COMPACT_PROMPT, COMPACT_THRESHOLD, KEEP_RECENT,
                           plan, should_compact)
from ..context import RunContext
from ..messages import content_text


def _role(message: BaseMessage) -> str:
    if isinstance(message, SystemMessage):
        return "系统"
    if isinstance(message, ToolMessage):
        return "工具"
    if isinstance(message, AIMessage):
        return "助手"
    return "用户"


def _summarize(model, messages: list[BaseMessage]) -> str:
    lines = []
    for message in messages:
        text = content_text(getattr(message, "content", "")).strip()
        if text:
            lines.append(f"[{_role(message)}] {text[:600]}")
    transcript = "\n".join(lines)
    if not transcript:
        return ""

    try:
        response = model.invoke([
            SystemMessage(content=COMPACT_PROMPT),
            HumanMessage(content=transcript),
        ])
        return content_text(getattr(response, "content", "")).strip()
    except Exception:
        return ""


def _compact(model, history: list[BaseMessage], keep: int = KEEP_RECENT):
    before = len(history)
    if before <= keep:
        return history, {
            **plan(before, keep), "executed": False, "mode": "noop",
        }

    old = history[: before - keep]
    recent = history[before - keep:]
    summary = _summarize(model, old)

    stats = {
        "before": before,
        "old": len(old),
        "keep": len(recent),
        "after": 1 + len(recent),
        "threshold": COMPACT_THRESHOLD,
        "executed": True,
        "mode": "llm" if summary else "fallback",
        "summary": summary[:1200] if summary else "",
    }

    if summary:
        head = AIMessage(
            content=f"[压缩摘要 · 由 {len(old)} 条旧历史生成]\n{summary}"
        )
        return [head] + recent, stats

    head = AIMessage(
        content=(
            f"[压缩失败，已截断：{len(old)} 条旧历史被丢弃，"
            f"仅保留最近 {len(recent)} 条]"
        )
    )
    return [head] + recent, stats


def compact_history(state: dict, runtime: Runtime[RunContext]) -> dict:
    ctx = runtime.context
    history = list(state.get("history") or [])

    if should_compact(len(history)):
        preview = plan(len(history))
        ctx.emit("compaction.plan", **preview)

        new_history, stats = _compact(ctx.model, history)
        ctx.emit("compaction", **stats)
        ctx.note(
            "harness", "note", "上下文压缩",
            f"{stats['before']} → {stats['after']} 条"
            f"（摘要 {stats['old']} 条 + 保留 {stats['keep']} 条）",
        )
        return {
            "history": new_history,
            "compaction": stats,
            "turn_compaction": stats,
        }

    # 未触发也要把水位告诉前端，右侧卡片才能画进度条
    ctx.emit("compaction.watermark", **plan(len(history)))
    return {
        "compaction": state.get("compaction"),
        "turn_compaction": None,
    }