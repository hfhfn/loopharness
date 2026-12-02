"""StateGraph 装配 —— 把五阶段显式画成节点与边。

    START
      ↓
    guard_input ──(blocked)──→ END
      ↓
    prepare
      ↓
    model ──(tool_calls)──→ tools ──┐
      ↓                             │
    output_guard ←──────────────────┘  (tools 执行完回到 model)
      ↓
    commit (回写 history + 最终拆账)
      ↓
    compaction
      ↓
    END
"""
from langgraph.graph import END, START, StateGraph

from .context import RunContext
from .nodes import (call_model, commit_turn, compact_history, execute_tools,
                    guard_input, output_guard, prepare)
from .routing import after_input_guard, after_model
from .state import AgentState


def build_graph(checkpointer=None):
    builder = StateGraph(AgentState, context_schema=RunContext)

    builder.add_node("guard_input", guard_input)
    builder.add_node("prepare", prepare)
    builder.add_node("model", call_model)
    builder.add_node("tools", execute_tools)
    builder.add_node("output_guard", output_guard)
    builder.add_node("commit", commit_turn)
    builder.add_node("compaction", compact_history)

    builder.add_edge(START, "guard_input")
    builder.add_conditional_edges(
        "guard_input", after_input_guard,
        {"end": END, "prepare": "prepare"},
    )
    builder.add_edge("prepare", "model")
    builder.add_conditional_edges(
        "model", after_model,
        {"tools": "tools", "output_guard": "output_guard"},
    )
    builder.add_edge("tools", "model")
    builder.add_edge("output_guard", "commit")
    builder.add_edge("commit", "compaction")
    builder.add_edge("compaction", END)

    return builder.compile(
        checkpointer=checkpointer,
        name="loopharness-langgraph",
    )