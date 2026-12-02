"""LangChain message ↔ LoopHarness message 转换，以及上下文拆账。

LangGraph 用 LangChain 的 BaseMessage 家族；原生工具与 Mock 模型用
LoopHarness 自己的 Message DTO。这一层是两者的唯一转换边界，避免把
LangChain 类型泄漏到工具实现里。
"""
import json

from langchain_core.messages import (AIMessage, BaseMessage, HumanMessage,
                                     SystemMessage, ToolMessage)

from ...llm.chat_model import Message as ToyMessage
from ...tokens import KINDS, estimate


# ==================================================================== 文本

def content_text(content) -> str:
    """把 LangChain 的 content（str / list[block]）压成纯文本。"""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                text = block.get("text")
                if text:
                    parts.append(str(text))
        return "".join(parts)
    return str(content)


# ==================================================================== 转换

def to_toy(message: BaseMessage) -> ToyMessage:
    """LangChain message → LoopHarness Message（给 Mock 模型与拆账使用）。"""
    text = content_text(getattr(message, "content", ""))

    if isinstance(message, SystemMessage):
        return ToyMessage.system(text)
    if isinstance(message, HumanMessage):
        return ToyMessage.user(text)
    if isinstance(message, AIMessage):
        calls = [
            {
                "id": call.get("id"),
                "type": "function",
                "function": {
                    "name": call.get("name"),
                    "arguments": json.dumps(call.get("args") or {}, ensure_ascii=False),
                },
            }
            for call in (message.tool_calls or [])
        ]
        return ToyMessage.assistant(text, tool_calls=calls or None)
    if isinstance(message, ToolMessage):
        return ToyMessage.tool_result(
            message.tool_call_id or "",
            getattr(message, "name", "") or "",
            text,
        )
    return ToyMessage.user(text)


def from_turns(turns: list[dict] | None) -> list[BaseMessage]:
    """持久化回合 → LangChain 历史消息（只恢复对话文本）。"""
    out: list[BaseMessage] = []
    for turn in turns or []:
        if turn.get("input"):
            out.append(HumanMessage(content=turn["input"]))
        if turn.get("answer"):
            out.append(AIMessage(content=turn["answer"]))
    return out


def last_ai(messages: list[BaseMessage]) -> AIMessage | None:
    for message in reversed(messages or []):
        if isinstance(message, AIMessage):
            return message
    return None


# ==================================================================== 拆账

def breakdown_lc(messages: list[BaseMessage], tool_schemas=None, system: str = "") -> dict:
    """与 tokens.breakdown 同口径，但输入是 LangChain 消息。"""
    buckets = {
        kind: {"kind": kind, "label": label, "count": 0, "tokens": 0}
        for kind, label in KINDS
    }

    if system:
        buckets["system"]["count"] = 1
        buckets["system"]["tokens"] = estimate(system)

    if tool_schemas:
        buckets["tools"]["count"] = len(tool_schemas)
        buckets["tools"]["tokens"] = estimate(json.dumps(tool_schemas, ensure_ascii=False))

    for message in messages or []:
        text = content_text(getattr(message, "content", ""))
        if isinstance(message, SystemMessage):
            kind = "system"
        elif isinstance(message, AIMessage):
            kind = "assistant"
        elif isinstance(message, ToolMessage):
            kind = "tool_result"
        else:
            kind = "user"
        buckets[kind]["count"] += 1
        buckets[kind]["tokens"] += estimate(text)

    items = [buckets[kind] for kind, _ in KINDS]
    total = sum(item["tokens"] for item in items) or 1
    for item in items:
        item["pct"] = round(item["tokens"] * 100 / total)

    return {
        "items": items,
        "total": sum(item["tokens"] for item in items),
        "msgCount": len(messages or []),
        "toolCount": len(tool_schemas) if tool_schemas else 0,
    }


# ==================================================================== 展示

def brief_args(args: dict) -> str:
    """把工具参数压成一行短标签，供时序图连线标注。"""
    if not args:
        return ""
    parts = []
    for key, value in args.items():
        text = str(value).replace("\n", " ")
        if len(text) > 28:
            text = text[:28] + "…"
        parts.append(text if len(args) == 1 else f"{key}={text}")
    return " · ".join(parts)


def brief_result(text: str) -> str:
    one = " ".join((text or "").split())
    return one[:48] + "…" if len(one) > 48 else one