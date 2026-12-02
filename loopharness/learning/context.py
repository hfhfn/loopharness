"""学习模式的上下文拆账。

用 ToyAgent trace 里真实写明的「上下文里装了什么」做聚合，
而不是笼统说「本场景不提供拆账」。
"""

# ---------------------------------------------------------------- 上下文拆账

#: trace 类型 → 归入哪个上下文构成类目。
#: 学习模式不重建模型的真实请求，所以这里的「tokens」是 tok(该条 trace 的
#: 文本) 的估算，用来表达「这一部分占了多少」，而不是精确的 prompt 计量。
CONTEXT_GROUPS = {
    "prompt":   "系统提示词",
    "memory":   "记忆窗口",
    "load":     "知识加载",
    "compile":  "知识编译",
    "skill":    "技能定义",
    "retrieve": "检索结果",
    "mcp":      "MCP 返回",
}

_CONTEXT_LABELS = ["系统提示词", "记忆窗口", "知识加载", "知识编译",
                   "技能定义", "检索结果", "MCP 返回"]


def context_breakdown(raw_trace: list, tokens_est) -> dict:
    """用 ToyAgent 的真实 trace 做上下文拆账。

    ToyAgent 不返回 token 级明细，但它的 trace 里明确写了上下文里装了什么
    （「携带 8 条历史消息 + 1 条压缩摘要」「共 4 个内置条目」……）。
    把这些事实按类目聚起来，比笼统说「不提供拆账」有用得多，
    而且每个数字都能对上 trace 原文。
    """
    buckets = {label: {"kind": label, "label": label, "count": 0,
                       "tokens": 0, "pct": 0} for label in _CONTEXT_LABELS}
    facts = []

    for t in raw_trace or []:
        typ = (t.get("type") or "").strip()
        group = CONTEXT_GROUPS.get(typ)
        if not group:
            continue
        label = (t.get("label") or "").strip()
        detail = (t.get("detail") or "").strip()
        tk = tokens_est(label + " " + detail)
        b = buckets[group]
        b["count"] += 1
        b["tokens"] += tk
        if detail:
            facts.append({"group": group, "label": label, "detail": detail})

    items = [b for b in buckets.values() if b["count"] > 0]
    total = sum(b["tokens"] for b in items)
    for b in items:
        b["pct"] = round(b["tokens"] * 100.0 / total) if total else 0

    return {
        "items": items,
        "total": total,
        "msgCount": sum(b["count"] for b in items),
        "toolCount": 0,
        "facts": facts,
        "isEstimate": True,
    }
