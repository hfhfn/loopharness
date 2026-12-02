"""模型抽象 —— 智能体的「大脑」。

Harness 只依赖这一个签名：

    chat(messages, tools) -> ChatResponse

至于是 OpenAI、DeepSeek、本地 Ollama，还是一个用于教学演示的 Mock，
Harness 并不关心。这条边界就是「骨架与大脑分离」。
"""
from dataclasses import dataclass, field


@dataclass
class Message:
    role: str          # system | user | assistant | tool
    content: str = ""
    tool_calls: list = field(default_factory=list)   # assistant 发起时填
    tool_call_id: str = ""                          # tool 回填时填
    name: str = ""

    def to_dict(self) -> dict:
        d = {"role": self.role}
        # assistant 带 tool_calls 时 content 允许为空
        d["content"] = self.content or (None if self.tool_calls else "")
        if self.tool_calls:
            d["tool_calls"] = self.tool_calls
        if self.tool_call_id:
            d["tool_call_id"] = self.tool_call_id
        if self.name:
            d["name"] = self.name
        return d

    @staticmethod
    def system(text: str) -> "Message":
        return Message("system", text)

    @staticmethod
    def user(text: str) -> "Message":
        return Message("user", text)

    @staticmethod
    def assistant(text: str = "", tool_calls: list | None = None) -> "Message":
        return Message("assistant", text, tool_calls=tool_calls or [])

    @staticmethod
    def tool_result(call_id: str, name: str, text: str) -> "Message":
        return Message("tool", text, tool_call_id=call_id, name=name)


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict

    def to_openai(self) -> dict:
        import json

        return {
            "id": self.id,
            "type": "function",
            "function": {
                "name": self.name,
                "arguments": json.dumps(self.arguments, ensure_ascii=False),
            },
        }


@dataclass
class ChatResponse:
    content: str = ""
    tool_calls: list = field(default_factory=list)   # list[ToolCall]
    usage: dict = field(default_factory=dict)        # {prompt, completion, total}


class ChatModel:
    """所有模型实现的基类。"""

    name: str = "model"

    def chat(self, messages, tools=None, on_delta=None) -> ChatResponse:
        """发一次请求。

        messages: list[Message]
        tools: OpenAI 风格 schema 列表
        on_delta: 流式文本增量回调（可选）
        """
        raise NotImplementedError
