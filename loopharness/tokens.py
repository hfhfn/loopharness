"""Token 估算与上下文拆账。

不引入 tokenizer —— 原版 LoopHarness 自己也是粗估，并且在 UI 上明说
「粗估口径：CJK ≈ 1 字 1 token，其余 ≈ 4 字符 1 token」。
诚实标注比假装精确更有教学价值。

拆账口径的关键约定（对齐截图）：
  工具清单常驻系统提示词，但在拆账里单独归入「工具定义」一类。
  因为工具定义往往占掉上下文的一半以上，混进 system 就看不见了。
"""
import re

# 五类上下文构成，顺序即堆叠条从左到右的绘制顺序
KINDS = [
    ("system", "系统提示词"),
    ("tools", "工具定义"),
    ("assistant", "助手消息"),
    ("tool_result", "工具结果"),
    ("user", "用户消息"),
]

KIND_LABEL = dict(KINDS)

_CJK = re.compile(r"[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uff00-\uffef]")


def estimate(text: str) -> int:
    """CJK ≈ 1 字 1 token，其余 ≈ 4 字符 1 token。"""
    if not text:
        return 0
    text = str(text)
    cjk = len(_CJK.findall(text))
    rest = len(text) - cjk
    return cjk + (rest + 3) // 4


def fmt_tokens(n: int) -> str:
    """2603 -> '2.6K'；254 -> '254'。"""
    if n >= 1000:
        return f"{n / 1000:.1f}K".replace(".0K", "K")
    return str(n)


def breakdown(messages, tool_schemas=None, system: str = "") -> dict:
    """把一次请求的上下文拆成五类。

    messages: 待发给模型的消息列表（每项需有 .role 和 .content）
    tool_schemas: 工具 schema 列表（计入「工具定义」）
    system: 系统提示词正文（不含工具清单）

    返回 {items: [{kind,label,count,tokens,pct}], total, msgCount, toolCount}
    """
    buckets = {k: {"kind": k, "label": label, "count": 0, "tokens": 0} for k, label in KINDS}

    # 系统提示词：只算 prompt 正文，工具清单单独算
    if system:
        buckets["system"]["count"] = 1
        buckets["system"]["tokens"] = estimate(system)

    # 工具定义：所有 schema 的 JSON 序列化长度
    if tool_schemas:
        import json

        buckets["tools"]["count"] = len(tool_schemas)
        buckets["tools"]["tokens"] = estimate(json.dumps(tool_schemas, ensure_ascii=False))

    for m in messages:
        role = getattr(m, "role", "user")
        content = getattr(m, "content", "") or ""
        if role == "system":
            # 额外的 system 消息（如技能注入）并入系统提示词
            buckets["system"]["count"] += 1
            buckets["system"]["tokens"] += estimate(content)
        elif role == "assistant":
            buckets["assistant"]["count"] += 1
            buckets["assistant"]["tokens"] += estimate(content)
        elif role == "tool":
            buckets["tool_result"]["count"] += 1
            buckets["tool_result"]["tokens"] += estimate(content)
        else:
            buckets["user"]["count"] += 1
            buckets["user"]["tokens"] += estimate(content)

    items = [buckets[k] for k, _ in KINDS]
    total = sum(i["tokens"] for i in items) or 1
    for i in items:
        i["pct"] = round(i["tokens"] * 100 / total)

    return {
        "items": items,
        "total": sum(i["tokens"] for i in items),
        "msgCount": len(messages),
        "toolCount": len(tool_schemas) if tool_schemas else 0,
    }
