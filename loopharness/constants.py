"""Runtime limits shared by every engine.

Keeping these here (instead of inside ``engines/harness.py``) lets the native engine and
the LangGraph engine agree on the same budgets without importing each other.
"""

MAX_STEPS = 8          # 单回合工具轮数上限（保险丝）
MAX_TOOL_RESULT = 6000  # 单条工具结果进入上下文前的截断长度