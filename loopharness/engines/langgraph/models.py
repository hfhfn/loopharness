"""LangChain 模型工厂与教学 Mock 适配器。

真模型直接走 ``langchain-openai`` 的 ChatOpenAI（DeepSeek / 通义 / 智谱 /
Ollama 等 OpenAI 兼容端点都适用）。没有 API Key 时，用一层很薄的
BaseChatModel 适配器包住原有的 MockChatModel —— 26 套剧本、原生
tool_calls 全部复用，不需要重写。
"""
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import PrivateAttr

from ...llm.mock_model import MockChatModel
from .messages import to_toy


class MockChatModelAdapter(BaseChatModel):
    """把 LoopHarness 的 MockChatModel 包装成 LangChain ChatModel。"""

    model_name: str = "mock-loopharness"
    name: str = "mock-loopharness"
    _mock: Any = PrivateAttr(default=None)

    def __init__(self, **data):
        super().__init__(**data)
        if self._mock is None:
            self._mock = MockChatModel()

    @property
    def _llm_type(self) -> str:
        return "loopharness-mock"

    def bind_tools(self, tools, **kwargs):
        # Mock 从用户文本判断该调哪个工具，不需要绑定 schema。
        # 返回 self 让调用方保持 ``model.bind_tools(...).stream(...)`` 的写法。
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        response = self._mock.chat([to_toy(message) for message in messages])
        calls = [
            {
                "name": call.name,
                "args": call.arguments or {},
                "id": call.id,
                "type": "tool_call",
            }
            for call in response.tool_calls
        ]
        message = AIMessage(content=response.content or "", tool_calls=calls)
        return ChatResult(generations=[ChatGeneration(message=message)])


def build_langchain_model(config: dict | None):
    """有完整配置 → ChatOpenAI；否则自动降级 Mock。"""
    cfg = config or {}
    base_url = (cfg.get("baseUrl") or "").strip()
    api_key = (cfg.get("apiKey") or "").strip()
    model = (cfg.get("model") or "").strip()

    if base_url and api_key and model:
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=model,
            base_url=base_url,
            api_key=api_key,
            temperature=0.7,
            timeout=60,
            max_retries=1,
            streaming=True,
        )
    return MockChatModelAdapter()


def model_name(model) -> str:
    for attr in ("name", "model_name", "model"):
        value = getattr(model, attr, None)
        if isinstance(value, str) and value:
            return value
    return "unknown"