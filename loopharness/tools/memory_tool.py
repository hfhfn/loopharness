"""跨轮记忆工具 —— 把「记忆」做成模型可主动读写的工具。"""
from .base import ToolResult, ToolStrategy


class MemoryTool(ToolStrategy):
    name = "memory"
    description = "读写跨轮记忆（键值对）。set 存事实，get 取事实，list 列出全部。"
    params = {
        "action": {"type": "string", "enum": ["set", "get", "list", "delete"]},
        "key": {"type": "string", "description": "记忆键，如 名字"},
        "value": {"type": "string", "description": "记忆值（action=set 时必填）"},
    }
    required = ["action"]

    def run(self, args, ctx) -> ToolResult:
        action = self._s(args, "action") or "list"
        key = self._s(args, "key")
        memory = ctx.memory

        if action == "set":
            value = self._s(args, "value")
            if not key:
                return ToolResult(False, "key 不能为空")
            memory.set(key, value)
            return ToolResult(True, f"已记住：{key} = {value}",
                              meta={"key": key, "value": value})

        if action == "get":
            if not key:
                return ToolResult(False, "key 不能为空")
            value = memory.get(key)
            return ToolResult(
                True,
                value if value is not None else "(空)",
                meta={"key": key, "found": value is not None},
            )

        if action == "delete":
            memory.delete(key)
            return ToolResult(True, f"已删除记忆：{key}")

        items = memory.all()
        if not items:
            return ToolResult(True, "(记忆为空)")
        body = "\n".join(f"{k} = {v}" for k, v in items.items())
        return ToolResult(True, body, meta={"count": len(items)})