"""一次工具执行期间传给工具的上下文。

工具只依赖这个 DTO，不依赖 Harness / GraphSession 的内部结构。
两个引擎都构造同一种 SessionContext，所以 13 个工具无需改动。
"""


class SessionContext:
    """一次 chat() 期间传给工具的上下文。"""

    def __init__(self, workspace, memory, todos, ask=None, subagent=None):
        self.workspace = workspace
        self.memory = memory
        self.todos = todos
        self.ask = ask
        self.subagent = subagent