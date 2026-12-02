"""待办工具 —— 本会话的任务清单由模型自己维护。"""
from .base import ToolResult, ToolStrategy


class TodoTool(ToolStrategy):
    name = "todo"
    description = "维护本会话的任务清单（add / done / list / clear）。"
    params = {
        "action": {"type": "string", "enum": ["add", "done", "list", "clear"]},
        "text": {"type": "string", "description": "任务描述（action=add 时必填）"},
        "id": {"type": "integer", "description": "任务编号（action=done 时必填）"},
    }
    required = ["action"]

    def run(self, args, ctx) -> ToolResult:
        action = self._s(args, "action") or "list"
        todos = ctx.todos

        if action == "add":
            text = self._s(args, "text")
            if not text:
                return ToolResult(False, "text 不能为空")
            item = todos.add(text)
            return ToolResult(True, f"已加入待办 #{item['id']}：{text}")

        if action == "done":
            todo_id = self._i(args, "id", 0)
            ok = todos.done(todo_id)
            return ToolResult(
                ok,
                f"待办 #{todo_id} 已完成" if ok else f"没有编号为 {todo_id} 的待办",
            )

        if action == "clear":
            todos.clear()
            return ToolResult(True, "待办已清空")

        rows = todos.all()
        if not rows:
            return ToolResult(True, "(待办为空)")
        body = "\n".join(
            f"{'✓' if row['done'] else '○'} #{row['id']} {row['text']}"
            for row in rows
        )
        return ToolResult(True, body, meta={"count": len(rows)})