"""Prompt assembly —— 原生引擎与 LangGraph 引擎共用。

系统提示词本身是稳定的；「用户画像」和「未完成待办」是每回合动态注入的。
把注入逻辑放在这里，两个引擎就不会各自长出一份略有差异的 prompt。
"""

SYSTEM_PROMPT = """你是 LoopHarness 里的智能体。

工作方式：
- 小事闲聊直接回答，不要为了用工具而用工具。
- 需要外部状态、计算、文件内容或实时信息时，调用工具获取，不要凭记忆猜测。
- 一次可以并行调用多个工具；拿到观察结果后再组织最终回答。
- 用户说出可跨轮使用的稳定事实（名字、偏好、项目约定）时，用 memory 工具保存。
- 回答用户关于自身的事实前，先用 memory 读取，不要靠历史猜测。
- 工具观察只用于支持结论，不要向用户复述原始日志。

边界：
- 你只能访问工作区内的文件。
- 危险命令会触发人工审批，等待即可，不要试图绕过。"""


def build_system_prompt(memory=None, todos=None, base: str = SYSTEM_PROMPT) -> str:
    """拼出本回合的系统提示词。

    memory / todos 既可传 Memory/Todos 实例，也可传 dict/list（便于测试）。
    记忆不走历史：历史会被压缩，记忆不会。
    """
    parts = [base]

    facts = _memory_dict(memory)
    if facts:
        lines = "\n".join(f"- {k}：{v}" for k, v in facts.items())
        parts.append(f"已知用户画像（回答时自然使用，不要逐字复述）：\n{lines}")

    pending = [t for t in _todo_list(todos) if not t.get("done")]
    if pending:
        lines = "\n".join(f"- #{t['id']} {t['text']}" for t in pending)
        parts.append(f"当前未完成待办：\n{lines}")

    return "\n\n".join(parts)


def _memory_dict(memory) -> dict:
    if memory is None:
        return {}
    if hasattr(memory, "all"):
        return memory.all() or {}
    return dict(memory or {})


def _todo_list(todos) -> list:
    if todos is None:
        return []
    if hasattr(todos, "all"):
        return todos.all() or []
    return list(todos or [])