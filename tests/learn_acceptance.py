"""学习模式端到端验收：26 场景走真实 HTTP SSE。"""
import json
import sys
import urllib.request

BASE = "http://127.0.0.1:8090"
OP = urllib.request.build_opener(urllib.request.ProxyHandler({}))

passed, failed = [], []


def ck(name, cond, got=""):
    (passed if cond else failed).append(name)
    print(f"  {'PASS' if cond else 'FAIL'}  {name}" + (f"   got={got!r}" if not cond else ""))


def post(path, payload):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    return OP.open(req, timeout=60).read().decode("utf-8")


def get(path):
    return json.loads(OP.open(BASE + path, timeout=30).read().decode("utf-8"))


def parse_sse(raw):
    events = []
    done = None
    for frame in raw.split("\n\n"):
        if not frame.strip() or frame.startswith(":"):
            continue
        etype = ""
        data = None
        for ln in frame.split("\n"):
            if ln.startswith("event: "):
                etype = ln[7:].strip()
            elif ln.startswith("data: "):
                try:
                    data = json.loads(ln[6:])
                except Exception:
                    pass
        if etype == "done" and data:
            done = data
        elif data:
            events.append((etype or data.get("type", ""), data))
    return events, done


print("=" * 66)
print("  1. 场景清单 API")
print("=" * 66)
d = get("/api/learn/scenarios")
ck("available", d.get("available") is True)
ck("26 个场景", len(d.get("scenarios", [])) == 26, len(d.get("scenarios", [])))
ck("7 个分组", len(d.get("groups", [])) == 7, len(d.get("groups", [])))
ck("统计数字", d.get("counts", {}) == {"scenarios": 26, "methods": 1, "deps": 0, "chapters": 26},
   d.get("counts"))
groups_total = sum(len(g["items"]) for g in d.get("groups", []))
ck("分组内场景合计 26", groups_total == 26, groups_total)

print()
print("=" * 66)
print("  2. 26 场景全部跑通")
print("=" * 66)
ok_count = 0
detail_fail = []
for sc in d["scenarios"]:
    sid = sc["id"]
    probe = (sc.get("samples") or ["你好"])[0]
    try:
        raw = post("/api/learn/chat/stream", {"stepId": sid, "message": probe})
        events, done = parse_sse(raw)
        if not done:
            detail_fail.append((sid, "无 done 事件"))
            continue
        ans = (done.get("answer") or "").strip()
        seq = done.get("seq") or []
        if not ans:
            detail_fail.append((sid, "空回答"))
            continue
        ok_count += 1
        print(f"  PASS  {sc['num']} {sid:7s} seq={len(seq):2d} loop={done.get('loopCount')} "
              f"{sc['title'][:10]:12s} {ans[:26]}")
    except Exception as e:
        detail_fail.append((sid, f"{type(e).__name__}: {e}"))

ck(f"26 场景跑通", ok_count == 26, f"{ok_count}/26")
if detail_fail:
    for sid, why in detail_fail:
        print(f"    ✗ {sid}: {why}")

print()
print("=" * 66)
print("  3. trace → seq 转换正确性")
print("=" * 66)
raw = post("/api/learn/chat/stream", {"stepId": "step03", "message": "北京今天天气怎么样？"})
events, done = parse_sse(raw)
seq = done.get("seq") or []
labels = [s["label"] for s in seq]
ck("step03 有 5 步", len(seq) == 5, len(seq))
ck("含 Thought 1", "Thought 1" in labels, labels)
ck("含 Action 1", "Action 1" in labels, labels)
ck("含 Observation 1", "Observation 1" in labels, labels)
ck("含 Final Answer", "Final Answer" in labels, labels)
ck("loop 计数 1", done.get("loopCount") == 1, done.get("loopCount"))
ck("seq 有 lane 字段", all("lane" in s and "kind" in s for s in seq))
ck("lane 取值合法", all(s["lane"] in ("user", "harness", "model", "tool") for s in seq),
   [s["lane"] for s in seq])

print()
print("=" * 66)
print("  4. 审批挂起态识别（step20）")
print("=" * 66)
post("/api/learn/reset/step20", {})
raw = post("/api/learn/chat/stream", {"stepId": "step20", "message": "给团队发一封周报邮件"})
events, done = parse_sse(raw)
ck("检测到挂起", bool(done.get("pending")), done.get("pending"))
if done.get("pending"):
    ck("挂起类型 approval", done["pending"].get("kind") == "approval", done["pending"].get("kind"))
    ck("有 3 个选项", len(done["pending"].get("options", [])) == 3,
       done["pending"].get("options"))
ck("发出 learn.pending 事件", any(e == "learn.pending" for e, _ in events))

# 提交批准
raw2 = post("/api/learn/chat/stream", {"stepId": "step20", "message": "批准"})
e2, d2 = parse_sse(raw2)
ck("批准后继续执行", "已" in (d2.get("answer") or "") or "执行" in (d2.get("answer") or ""),
   (d2.get("answer") or "")[:40])

print()
print("=" * 66)
print("  5. 场景状态隔离与重置")
print("=" * 66)
post("/api/learn/reset/step05", {})
raw = post("/api/learn/chat/stream", {"stepId": "step05", "message": "我叫小傅哥"})
_, d1 = parse_sse(raw)
raw = post("/api/learn/chat/stream", {"stepId": "step05", "message": "我叫什么名字？"})
_, d2 = parse_sse(raw)
ck("记忆跨轮生效", "小傅" in (d2.get("answer") or ""), (d2.get("answer") or "")[:40])

post("/api/learn/reset/step05", {})
raw = post("/api/learn/chat/stream", {"stepId": "step05", "message": "我叫什么名字？"})
_, d3 = parse_sse(raw)
ck("重置后记忆清空", "小傅" not in (d3.get("answer") or ""), (d3.get("answer") or "")[:40])

print()
print("=" * 66)
print("  6. 文章 API")
print("=" * 66)
a = get("/api/learn/article/step18")
ck("文章有 headline", bool(a["article"]["headline"]))
ck("文章有 oneLiner", bool(a["article"]["oneLiner"]))
ck("文章有 body", len(a["article"]["body"]) > 50, len(a["article"]["body"]))
ck("文章有 code", bool(a["article"]["code"]))
ck("meta 含 cls", a["meta"]["cls"] == "FullAgent", a["meta"].get("cls"))

# 26 篇全检查
bad_art = []
for sc in d["scenarios"]:
    art = get("/api/learn/article/" + sc["id"])
    x = art["article"]
    if not (x.get("headline") and x.get("body") and x.get("code")):
        bad_art.append(sc["id"])
ck("26 篇文章完整", not bad_art, bad_art)

print()
print("=" * 66)
print(f"  通过 {len(passed)} / {len(passed) + len(failed)}")
if failed:
    print("  失败：" + "、".join(failed))
print("=" * 66)
sys.exit(1 if failed else 0)
