"""工具节点 —— 守卫 → 审批（LangGraph interrupt）→ 执行 → 回填。

审批用 LangGraph 的 ``interrupt()``，不是线程内阻塞：

1. 节点先对所有 tool_calls 做纯检查，需要审批的逐个 ``interrupt()``；
2. 图暂停，检查点保存状态，引擎把 approval.req 推给前端；
3. 用户决策后，引擎用 ``Command(resume=decision)`` 恢复，节点从头重跑，
   ``interrupt()`` 返回决策值，然后才真正执行工具。

「先收集全部审批，再执行工具」是刻意的：interrupt 恢复时节点会重跑，
把副作用放在所有 interrupt 之后，才不会重复执行已经跑过的工具。
"""
import time

from langchain_core.messages import ToolMessage
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from ....constants import MAX_TOOL_RESULT
from ....tools.base import ToolResult
from ..context import RunContext
from ..messages import brief_args, brief_result


def execute_tools(state: dict, runtime: Runtime[RunContext]) -> dict:
    ctx = runtime.context
    working = list(state.get("working") or [])
    if not working:
        return {"working": working}

    last = working[-1]
    calls = list(getattr(last, "tool_calls", []) or [])
    if not calls:
        return {"working": working}

    loop = int(state.get("step", 0) or 0)

    # ---- 阶段 1：纯检查 + 审批（不产生副作用、不发事件） ----------------
    decisions: dict[str, dict] = {}
    for index, call in enumerate(calls):
        name = call.get("name") or ""
        args = call.get("args") or {}
        call_id = call.get("id") or f"call_{index}"

        verdict = ctx.guardrails.check_tool(name, args)
        if not verdict.ok:
            decisions[call_id] = {"status": "blocked", "reason": verdict.reason}
            continue

        if verdict.needs_approval:
            decision = interrupt({
                "callId": call_id,
                "name": name,
                "command": args.get("command", ""),
                "reason": verdict.reason,
                "timeoutMs": ctx.gate_timeout_ms,
            })
            if isinstance(decision, dict):
                decision = decision.get("decision", "deny")
            decisions[call_id] = {
                "status": "approved" if decision in ("allow", "trust") else "denied",
                "reason": verdict.reason,
            }
        else:
            decisions[call_id] = {"status": "approved", "reason": verdict.reason}

    # ---- 阶段 2：执行 + 事件 + 回填 ------------------------------------
    results: list[ToolMessage] = []
    for index, call in enumerate(calls):
        name = call.get("name") or ""
        args = call.get("args") or {}
        call_id = call.get("id") or f"call_{index}"
        decision = decisions.get(call_id, {"status": "approved", "reason": ""})

        ctx.emit("tool.start", callId=call_id, name=name, args=args, step=loop)

        if decision["status"] == "blocked":
            text = f"工具 {name} 被守卫拦截：{decision['reason']}"
            ctx.emit("guard.tool", ok=False, name=name,
                     detail=decision["reason"], callId=call_id)
            ctx.note("harness", "guard", f"守卫拦截 · {name}",
                     decision["reason"], loop=loop)
            ctx.emit("tool.end", callId=call_id, name=name, ok=False,
                     ms=0, result=text)

        elif decision["status"] == "denied":
            text = (
                f"用户拒绝了这次执行（{decision['reason']}）。"
                "请换一种不需要该命令的方式，或向用户说明为什么需要它。"
            )
            ctx.note("harness", "guard", "审批拒绝", f"{name} 未获批准", loop=loop)
            ctx.emit("tool.end", callId=call_id, name=name, ok=False,
                     ms=0, result=text)

        else:
            tool = ctx.toolbox.get(name)
            if tool is None:
                text = f"未知工具：{name}"
                ctx.emit("tool.end", callId=call_id, name=name, ok=False,
                         ms=0, result=text)
            else:
                started = time.time()
                try:
                    result = tool.run(args, ctx.tool_context())
                except Exception as exc:  # 工具异常不应中断整张图
                    result = ToolResult(False, f"工具异常：{exc}")
                elapsed = int((time.time() - started) * 1000)

                text = result.as_text()
                truncated = len(text) > MAX_TOOL_RESULT
                if truncated:
                    text = (
                        text[:MAX_TOOL_RESULT]
                        + f"\n…（已截断，原长 {len(text)} 字符）"
                    )

                ctx.emit(
                    "tool.end", callId=call_id, name=name, ok=result.ok,
                    ms=elapsed, result=text[:2000],
                    fullLength=len(result.content or ""),
                    truncated=truncated,
                )
                ctx.note("tool", "return", f"回填 {name}",
                         brief_result(text), loop=loop)

        results.append(ToolMessage(content=text, tool_call_id=call_id, name=name))

    return {"working": working + results}