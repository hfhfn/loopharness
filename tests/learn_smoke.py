"""桥接层冒烟：26 场景全跑一遍，验证 trace → seq 转换。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from loopharness.learning import scenarios
from loopharness.learning.bridge import LearnSession, available, toyagent_path

print(f"ToyAgent-Python 路径: {toyagent_path()}")
print(f"可用: {available()}")
print(f"场景数: {len(scenarios.SCENARIOS)}")
print()

ok, fail = 0, []
for sc in scenarios.SCENARIOS:
    sid = sc["id"]
    s = LearnSession(sid)
    if not s.ok:
        fail.append((sid, "加载失败", s.error))
        continue
    probe = sc["samples"][0] if sc["samples"] else "你好"
    try:
        r = s.chat(probe)
        ans = (r["answer"] or "").strip()
        if not ans:
            fail.append((sid, "空回答", ""))
            continue
        ok += 1
        seq_n = len(r["seq"])
        loops = r["loopCount"]
        pend = " [挂起]" if r["pending"] else ""
        print(f"  {sc['num']} {sid:7s} seq={seq_n:2d} loop={loops} "
              f"{sc['title']:12s}{pend}  {ans[:34]}")
    except Exception as e:
        fail.append((sid, type(e).__name__, str(e)[:60]))

print()
print(f"通过 {ok}/{len(scenarios.SCENARIOS)}")
if fail:
    print("失败:")
    for f in fail:
        print("  ", f)

# ---- 验证分组结构 ----
print()
groups = scenarios.by_group()
print(f"分组数: {len(groups)}")
for g in groups:
    print(f"  {g['name']:14s} {len(g['items'])} 个场景")
