"""子代理工具（默认不注册，作为扩展点保留）。"""
from .base import ToolResult, ToolStrategy


class SubAgent(ToolStrategy):
    name = "dispatch_subagent"
    description = "派生一个子代理处理独立子任务，返回它的结论。"
    params = {
        "task": {"type": "string", "description": "交给子代理的任务描述"},
    }
    required = ["task"]

    def run(self, args, ctx) -> ToolResult:
        task = self._s(args, "task")
        if not task:
            return ToolResult(False, "task 不能为空")
        if not getattr(ctx, "subagent", None):
            return ToolResult(False, "当前环境未启用子代理")
        result = ctx.subagent(task)
        return ToolResult(True, result, meta={"task": task})