"""上下文压缩 —— 超阈值时把旧历史压成一条摘要。

策略（与截图上的数字完全对应）：
    阈值 16 条 · 保留最近 6 条 · 摘要 = 一次 LLM 调用

    压缩前 18 条
      → 旧历史 12 条 交给模型压成 1 条摘要
      → 最近 6 条原样保留
      → 压缩后 7 条（1 + 6）

为什么不能简单截断？因为截断会丢掉任务目标、已做的决定、失败原因 ——
模型下一轮就「失忆」了，开始重复劳动。摘要是有损但有方向的压缩：
保留状态，丢弃寒暄和可重取细节。

摘要本身也是一次 LLM 调用，会失败。失败必须兜底：
退回「保留最近 KEEP_RECENT 条 + 一行标记」，绝不能让对话崩掉。
"""
COMPACT_THRESHOLD = 16
KEEP_RECENT = 6

COMPACT_PROMPT = """压缩以下 Agent 会话历史。

保留：目标、已做的决定、稳定事实、已完成步骤、失败原因、当前状态、下一步。
丢弃：寒暄、重复表述、可重新获取的细节。
不确定的信息标为 UNVERIFIED。直接输出简洁摘要，不要解释你在做什么。"""


def should_compact(history_len: int, threshold: int = COMPACT_THRESHOLD) -> bool:
    return history_len > threshold


def plan(history_len: int, keep: int = KEEP_RECENT) -> dict:
    """预演压缩数字（前端在触发前就能显示「数字为预演」）。"""
    old = max(0, history_len - keep)
    return {
        "before": history_len,
        "old": old,
        "keep": min(keep, history_len),
        "after": (1 if old > 0 else 0) + min(keep, history_len),
        "threshold": COMPACT_THRESHOLD,
    }


def summarize(model, old_messages) -> str:
    """把旧历史交给模型压成一条摘要。失败返回空串，由调用方兜底。"""
    if not old_messages:
        return ""

    from .llm import Message

    # 渲染成纯文本喂给模型，比让模型读 JSON 更省 token 也更稳
    lines = []
    for m in old_messages:
        role = getattr(m, "role", "user")
        content = (getattr(m, "content", "") or "").strip()
        if not content:
            continue
        tag = {"user": "用户", "assistant": "助手", "tool": "工具", "system": "系统"}.get(role, role)
        lines.append(f"[{tag}] {content[:600]}")
    transcript = "\n".join(lines)
    if not transcript:
        return ""

    try:
        resp = model.chat(
            [
                Message.system(COMPACT_PROMPT),
                Message.user(transcript),
            ]
        )
        text = (resp.content or "").strip()
        return text
    except Exception:
        return ""


def compact(model, history: list, keep: int = KEEP_RECENT) -> tuple[list, dict]:
    """执行压缩。返回 (新历史, 统计)。

    新历史 = [摘要消息] + 最近 keep 条
    摘要以 assistant 角色注入，并在正文前加标记，让模型知道这是压缩产物。
    """
    from .llm import Message

    before = len(history)
    if before <= keep:
        return history, {**plan(before, keep), "executed": False, "mode": "noop"}

    old = history[: before - keep]
    recent = history[before - keep :]

    summary = summarize(model, old)
    stats = {
        "before": before,
        "old": len(old),
        "keep": len(recent),
        "after": 1 + len(recent),
        "threshold": COMPACT_THRESHOLD,
        "executed": True,
        "mode": "llm" if summary else "fallback",
        # 摘要正文交给前端展示（可展开看模型到底保留了什么）
        "summary": summary[:1200] if summary else "",
    }

    if summary:
        head = Message.assistant(f"[压缩摘要 · 由 {len(old)} 条旧历史生成]\n{summary}")
        return [head] + recent, stats

    # 兜底：摘要失败就只保留最近几条，并明确标记，不假装成功
    head = Message.assistant(
        f"[压缩失败，已截断：{len(old)} 条旧历史被丢弃，仅保留最近 {len(recent)} 条]"
    )
    return [head] + recent, stats
