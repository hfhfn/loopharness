"""工具层导出：默认工具箱装配。

13 个工具，覆盖 LoopHarness 截图里「tools 13」的数字。
新增工具只需在这里加一行 —— 这就是「一张不断变长的工具清单」。
"""
from .ask_user_tool import AskUser
from .base import Toolbox, ToolResult, ToolStrategy
from .calc import Calculator
from .fs import FsEdit, FsGlob, FsGrep, FsRead, FsWrite
from .memory_tool import MemoryTool
from .shell import RunCommand
from .subagent_tool import SubAgent
from .time_tool import GetTime
from .todo_tool import TodoTool
from .web_tools import GetWeather, WebFetch

__all__ = [
    "Toolbox", "ToolStrategy", "ToolResult",
    "FsRead", "FsWrite", "FsEdit", "FsGlob", "FsGrep",
    "RunCommand", "Calculator", "GetTime", "GetWeather", "WebFetch",
    "MemoryTool", "TodoTool", "AskUser", "SubAgent",
    "default_toolbox",
]


def default_toolbox() -> Toolbox:
    """13 个内置工具。"""
    return Toolbox(
        [
            FsRead(), FsWrite(), FsEdit(), FsGlob(), FsGrep(),   # 5
            RunCommand(),                                        # 6
            Calculator(), GetTime(), GetWeather(), WebFetch(),    # 10
            MemoryTool(), TodoTool(), AskUser(),                 # 13
        ]
    )
