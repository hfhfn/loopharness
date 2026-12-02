"""时间工具。"""
from datetime import datetime

from .base import ToolResult, ToolStrategy

_WEEK = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]


class GetTime(ToolStrategy):
    name = "get_time"
    description = "获取当前本地日期与时间。"
    params = {"timezone": {"type": "string", "description": "时区名（可选，暂只用本地时区）"}}
    required = []

    def run(self, args, ctx) -> ToolResult:
        now = datetime.now()
        text = f"{now:%Y-%m-%d %H:%M:%S} {_WEEK[now.weekday()]}"
        return ToolResult(True, text, meta={"iso": now.isoformat()})