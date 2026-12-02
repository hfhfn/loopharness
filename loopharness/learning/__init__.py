"""学习模式 —— 把 ToyAgent-Python 的 26 个教学场景接进 LoopHarness UI。

ToyAgent-Python 一行代码不改，只把它的 trace 适配成 LoopHarness 的事件流。
"""
from . import scenarios
from .mapping import attach_compaction_meta, compaction_meta, trace_to_seq
from .paths import available, toyagent_path
from .session import LearnSession

__all__ = [
    "scenarios",
    "LearnSession",
    "available",
    "toyagent_path",
    "trace_to_seq",
    "attach_compaction_meta",
    "compaction_meta",
]