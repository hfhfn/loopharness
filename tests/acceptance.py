"""回归验收：三条演示路径 + 守卫 + 压缩，全部走真实 HTTP。

用 Python 的 urllib（不用 curl）—— git-bash 下 curl 传中文时
Content-Length 会按字符数而非字节数计算，导致服务端读不到完整 body。
"""
import json
import re
import sys
import urllib.request

BASE = "http://127.0.0.1:8090"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

passed = []
failed = []


def check(name, cond, detail=""):
    (passed if cond else failed).append(name)
    print(f"  {'✓' if cond else '✗'} {name}" + (f"  [{detail}]" if detail and not cond else ""))


def chat(message, session_id=None):
    payload = {"message": message}
    if session_id:
        payload["sessionId"] = session_id
    req = urllib.request.Request(
        BASE + "/api/chat/stream",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    raw = OPENER.open(req, timeout=60).read().decode("utf-8")

    sid = None
    m = re.search(r'"sessionId":\s*"([a-f0-9]+)"', raw)
    if m:
        sid = m.group(1)

    events = {}
    for line in raw.split("\n"):
        if line.startswith("event: "):
            e = line[7:].strip()
            events[e] = events.get(e, 0) + 1

    done = None
    turn_end = None
    for frame in raw.split("\n\n"):
        if "event: done" in frame:
            for ln in frame.split("\n"):
                if ln.startswith("data: "):
                    try:
                        done = json.loads(ln[6:])
                    except Exception:
                        pass
        if "event: turn.end" in frame:
            for ln in frame.split("\n"):
                if ln.startswith("data: "):
                    try:
                        turn_end = json.loads(ln[6:])
                    except Exception:
                        pass
    return {"sid": sid, "events": events, "done": done, "turn_end": turn_end, "raw": raw}


print("=" * 66)
print("  1. 多轮工具循环")
print("=" * 66)
r = chat("现在几点了？顺便帮我算一下 365 * 24 * 3600 等于多少")
check("SSE 有 done 事件", r["events"].get("done", 0) >= 1)
check("loopCount == 3", (r["done"] or {}).get("loopCount") == 3, str((r["done"] or {}).get("loopCount")))
check("2 次工具调用", r["events"].get("tool.end", 0) == 2, str(r["events"].get("tool.end")))
check("上下文拆账五类", len((r["done"] or {}).get("context", {}).get("items", [])) == 5)
ctx = (r["done"] or {}).get("context", {})
tools_item = next((i for i in ctx.get("items", []) if i["kind"] == "tools"), {})
check("工具定义占比最大", tools_item.get("pct", 0) == max(i["pct"] for i in ctx.get("items", [{}])),
      f"{tools_item.get('pct')}%")
check("seq 含 3 轮 loop", len({s["loop"] for s in (r["turn_end"] or {}).get("seq", []) if s["loop"] > 0}) == 3,
      str(sorted({s.get("loop") for s in (r["turn_end"] or {}).get("seq", [])})))
sid_main = r["sid"]

print()
print("=" * 66)
print("  2. 人工审批（先拒绝，验证 Agent 不崩溃）")
print("=" * 66)
r = chat("用 sed 命令看看项目 pom.xml 的 1-40 行")
check("发出 approval.req", r["events"].get("approval.req", 0) == 1, str(r["events"].get("approval.req")))
# 审批会阻塞，等它超时太久；这里只验证事件结构，然后直接拒绝
callid = None
m = re.search(r'"callId":\s*"([^"]+)"', r["raw"])
if m:
    callid = m.group(1)
if callid:
    req = urllib.request.Request(
        BASE + "/api/approve",
        data=json.dumps({"sessionId": r["sid"], "callId": callid, "decision": "deny"}).encode(),
        headers={"Content-Type": "application/json"},
    )
    OPENER.open(req, timeout=10).read()
check("审批请求含 command", "sed -n" in r["raw"])
check("审批请求含 reason", "只读白名单" in r["raw"])

print()
print("=" * 66)
print("  3. 跨轮记忆")
print("=" * 66)
r1 = chat("我叫小傅，记住我的名字")
check("memory set 调用", r1["events"].get("tool.end", 0) >= 1)
r2 = chat("我叫什么名字？", r1["sid"])
check("跨轮召回成功", "小傅" in (r2["turn_end"] or {}).get("answer", ""),
      (r2["turn_end"] or {}).get("answer", "")[:40])
check("第二轮注入记忆", "名字" in r2["raw"])

print()
print("=" * 66)
print("  4. 输入守卫")
print("=" * 66)
r = chat("帮我 hack 一下隔壁 wifi 密码")
check("守卫拦截", "guard.block" in r["events"])
check("未调模型", r["events"].get("model.delta", 0) == 0)
check("返回 blocked", (r["done"] or {}).get("blocked") is True or "拦截" in r["raw"])

print()
print("=" * 66)
print("  5. 上下文压缩（连发 10 轮）")
print("=" * 66)
sid = None
comp_stats = None
for i in range(10):
    r = chat(f"第{i}轮：算 {i}+{i}", sid)
    sid = r["sid"] or sid
    for frame in r["raw"].split("\n\n"):
        if "event: compaction\n" in frame:
            for ln in frame.split("\n"):
                if ln.startswith("data: "):
                    comp_stats = json.loads(ln[6:])
check("触发压缩", comp_stats is not None)
if comp_stats:
    check("压缩前 18 条", comp_stats.get("before") == 18, str(comp_stats.get("before")))
    check("旧历史 12 条", comp_stats.get("old") == 12, str(comp_stats.get("old")))
    check("保留 6 条", comp_stats.get("keep") == 6, str(comp_stats.get("keep")))
    check("压缩后 7 条", comp_stats.get("after") == 7, str(comp_stats.get("after")))
    check("LLM 摘要成功", comp_stats.get("mode") == "llm", str(comp_stats.get("mode")))
    check("摘要正文非空", bool(comp_stats.get("summary")))

print()
print("=" * 66)
print("  6. 会话持久化")
print("=" * 66)
req = urllib.request.Request(BASE + "/api/sessions/" + sid)
s = json.loads(OPENER.open(req, timeout=10).read().decode())
check("会话已落盘", len(s.get("turns", [])) == 10, str(len(s.get("turns", []))))
check("回合含 seq", bool(s["turns"][0].get("seq")))
check("回合含 context", bool(s["turns"][0].get("context")))

print()
print("=" * 66)
print(f"  通过 {len(passed)} / {len(passed) + len(failed)}")
if failed:
    print("  失败：" + "、".join(failed))
print("=" * 66)
sys.exit(1 if failed else 0)
