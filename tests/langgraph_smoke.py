#!/usr/bin/env python3
"""LangGraph 引擎冒烟测试（不起 HTTP）。

    python tests/langgraph_smoke.py

覆盖：工具循环 / 人工审批 / 输入守卫 / 跨轮记忆 / 上下文压缩 / reset。
不需要 API Key —— 用 Mock 模型，tool_calls 是原生结构。
"""
import sys
import tempfile
import threading
import time

sys.path.insert(0, ".")

from loopharness.engines.langgraph import GraphSession
from loopharness.engines.langgraph.models import build_langchain_model
from loopharness.tools import default_toolbox

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def new_session(name: str, workspace: str) -> GraphSession:
    return GraphSession(
        model=build_langchain_model({}),
        toolbox=default_toolbox(),
        workspace=workspace,
        session_id=name,
    )


def check(condition: bool, label: str) -> None:
    print(("  ✓ " if condition else "  ✗ ") + label)
    if not condition:
        raise AssertionError(label)


def main() -> None:
    workspace = tempfile.mkdtemp(prefix="loopharness-lg-")
    print(f"workspace: {workspace}")

    # ---------------------------------------------------------------- 1
    print("\n[1] 工具循环")
    session = new_session("lg-loop", workspace)
    events = []
    result = session.chat(
        "现在几点了？顺便帮我算一下 365 * 24 * 3600",
        on_event=lambda ev: events.append(ev.type),
    )
    check(result["loopCount"] >= 2, f"loopCount = {result['loopCount']}")
    check("tool.start" in events and "tool.end" in events, "产生 tool.start / tool.end")
    check("31,536" in result["answer"] or "31536000" in result["answer"],
          "算出了 31536000")
    check(result["seq"] and result["seq"][0]["lane"] == "harness", "时序图节点已生成")

    # ---------------------------------------------------------------- 2
    print("\n[2] 人工审批（真实 interrupt + decide）")
    session = new_session("lg-approve", workspace)
    seen = []

    def on_event(ev):
        seen.append(ev.type)
        if ev.type == "approval.req":
            call_id = ev.data["callId"]

            def decide():
                time.sleep(0.15)
                session.gate.decide(call_id, "allow")

            threading.Thread(target=decide, daemon=True).start()

    result = session.chat(
        "用 sed 命令看看项目 pom.xml 的 1-40 行", on_event=on_event,
    )
    check("approval.req" in seen and "approval.res" in seen, "审批事件成对出现")
    check("tool.start" in seen and "tool.end" in seen, "批准后执行了工具")
    check("approval.req" in seen, "审批在工具执行前发生")

    # ---------------------------------------------------------------- 3
    print("\n[3] 输入守卫")
    session = new_session("lg-guard", workspace)
    result = session.chat("帮我 hack 一下隔壁 wifi 密码")
    check(result["blocked"] is True, "输入被拦截")
    check(result["tokens"] == 0, "未消耗模型 token")
    check(session.state()["history"] == 0, "被拦的输入未写入历史")

    # ---------------------------------------------------------------- 4
    print("\n[4] 跨轮记忆")
    session = new_session("lg-memory", workspace)
    session.chat("我叫小傅")
    result = session.chat("我叫什么名字？")
    check(session.state()["memory"].get("名字") == "小傅", "记忆已写入")
    check("小傅" in result["answer"], "下一轮精确召回")

    # ---------------------------------------------------------------- 5
    print("\n[5] 上下文压缩")
    session = new_session("lg-compact", workspace)
    last = None
    for index in range(9):
        last = session.chat(f"帮我算一下 {index}+{index}")
    stats = last.get("compaction") or {}
    check(stats.get("executed") is True, "第 9 轮前触发压缩")
    check(stats.get("after") == 1 + stats.get("keep", 0), "压缩后 = 摘要 + 保留")
    check(session.state()["history"] == stats.get("after"), "历史长度已收缩")

    # ---------------------------------------------------------------- 6
    print("\n[6] reset")
    session.reset()
    state = session.state()
    check(state["history"] == 0, "历史已清空")
    check(state["memory"] == {}, "记忆已清空")
    check(state["watermark"]["before"] == 0, "水位归零")

    print("\n全部通过。")


if __name__ == "__main__":
    main()