"""工具策略 —— 一个工具 = 一段可被模型调用的能力。

LoopHarness 的核心理念：所谓「26 个内置工具、子代理、记忆、计划」，
扒开看全是一张不断变长的工具清单。所以这里用最朴素的策略模式：
每个工具实现 name / description / schema / run，注册进 Toolbox 即可。

工具只管「怎么执行」，不管「要不要审批」—— 那是 Guardrails 的职责。
职责分开，才能让审批策略独立演进。
"""
import json
from dataclasses import dataclass, field


@dataclass
class ToolResult:
    ok: bool
    content: str
    ms: int = 0
    meta: dict = field(default_factory=dict)

    def as_text(self) -> str:
        return self.content if self.content else "(空)"


class ToolStrategy:
    """工具策略基类。子类至少实现 name / description / schema / run。"""

    name: str = ""
    description: str = ""
    #: JSON Schema properties，形如 {"city": {"type": "string", "description": "城市名"}}
    params: dict = {}
    required: list = []

    #: 是否允许在 workspace 之外操作（默认不允许）
    allow_outside = False

    def schema(self) -> dict:
        """OpenAI function-calling 格式的 schema。"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": self.params,
                    "required": list(self.required),
                },
            },
        }

    def run(self, args: dict, ctx) -> ToolResult:
        """执行工具。ctx 提供 workspace 路径、memory、session 等上下文。"""
        raise NotImplementedError

    # ---------------------------------------------------------------- 辅助

    @staticmethod
    def _s(args: dict, key: str, default: str = "") -> str:
        v = args.get(key, default)
        return "" if v is None else str(v)

    @staticmethod
    def _i(args: dict, key: str, default: int) -> int:
        try:
            return int(args.get(key, default))
        except Exception:
            return default


class Toolbox:
    """工具注册表。"""

    def __init__(self, tools: list[ToolStrategy] | None = None):
        self._tools: dict[str, ToolStrategy] = {}
        for t in tools or []:
            self.register(t)

    def register(self, tool: ToolStrategy) -> None:
        self._tools[tool.name] = tool

    def unregister(self, name: str) -> None:
        self._tools.pop(name, None)

    def get(self, name: str) -> ToolStrategy | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return list(self._tools)

    def all(self) -> list[ToolStrategy]:
        return list(self._tools.values())

    def schemas(self) -> list[dict]:
        return [t.schema() for t in self._tools.values()]

    def describe(self) -> list[dict]:
        """给前端工具清单面板用。"""
        return [
            {"name": t.name, "description": t.description, "params": list(t.params)}
            for t in self._tools.values()
        ]

    def __len__(self) -> int:
        return len(self._tools)
