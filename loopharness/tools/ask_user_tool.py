"""向用户提问工具 —— human-in-the-loop 的文本入口。"""
from .base import ToolResult, ToolStrategy


class AskUser(ToolStrategy):
    name = "ask_user"
    description = "向用户提出一个澄清问题，等待答复后继续（human-in-the-loop）。"
    params = {
        "question": {"type": "string", "description": "要问用户的问题"},
        "options": {"type": "string", "description": "可选项，用 | 分隔（可选）"},
    }
    required = ["question"]

    def run(self, args, ctx) -> ToolResult:
        question = self._s(args, "question")
        if not question:
            return ToolResult(False, "question 不能为空")
        options = [item.strip() for item in self._s(args, "options").split("|") if item.strip()]

        # ctx 提供 ask 回调：阻塞等待前端回答（与审批闸门同一套机制）
        if not getattr(ctx, "ask", None):
            return ToolResult(True, f"（当前环境无法向用户提问）问题：{question}")
        answer = ctx.ask(question, options)
        return ToolResult(True, answer or "(用户未回答)", meta={"question": question})