"""兼容层 —— 旧导入路径 ``loopharness.learning.bridge`` 仍然可用。

新代码建议直接从 ``paths`` / ``mapping`` / ``context`` / ``session`` 导入。
"""
from .context import CONTEXT_GROUPS, context_breakdown
from .mapping import (COMPACTION_CAPS, PENDING_ASK_PATTERN, PENDING_MARKERS,
                      PENDING_OPTIONS, PRODUCES_OBSERVATION, TRACE_MAP,
                      attach_compaction_meta, compaction_meta, count_loops,
                      tool_name_from, trace_to_seq)
from .paths import available, toyagent_path
from .session import LearnSession

__all__ = [
    "LearnSession",
    "available",
    "toyagent_path",
    "trace_to_seq",
    "tool_name_from",
    "count_loops",
    "compaction_meta",
    "attach_compaction_meta",
    "context_breakdown",
    "TRACE_MAP",
    "PRODUCES_OBSERVATION",
    "PENDING_MARKERS",
    "PENDING_ASK_PATTERN",
    "PENDING_OPTIONS",
    "COMPACTION_CAPS",
    "CONTEXT_GROUPS",
]