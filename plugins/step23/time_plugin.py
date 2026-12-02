"""Step23 演示插件 TimePlugin —— 由宿主释放到 plugins/ 目录动态加载。

如果它有 main 函数的人生，这就是「插件作者」写的全部代码：
实现 AgentPlugin 契约，onStart 打个招呼，tools() 返回带来的工具。
"""
import time

import random

from toyagent.agents.step11_registry_agent import ToolDefinition


class TimePlugin:
    """插件契约实现（对应 Java 版 PluginAgent.TimePlugin）。"""

    def __init__(self):
        self.started = False

    def id(self):
        return "time-plugin"

    def version(self):
        return "1.0.0"

    def onStart(self):
        self.started = True

    def onStop(self):
        self.started = False

    def tools(self):
        return [UptimeTool(time.time()), CoinTool()]


class UptimeTool(ToolDefinition):
    """工具 1：宿主进程运行时长 —— 插件工具也能反查宿主状态。"""

    def __init__(self, started_at):
        self._started_at = started_at

    def name(self):
        return "uptime"

    def description(self):
        return "查询宿主进程已运行时长"

    def parameters(self):
        return {}

    def execute(self, args):
        sec = int(time.time() - self._started_at)
        h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
        return f"宿主已运行 {h} 小时 {m} 分 {s} 秒"


class CoinTool(ToolDefinition):
    """工具 2：掷硬币 —— 一个纯粹由插件带来的趣味能力。"""

    def name(self):
        return "coin_flip"

    def description(self):
        return "掷一次硬币，返回正面或反面"

    def parameters(self):
        return {}

    def execute(self, args):
        return "正面" if random.random() < 0.5 else "反面"
