"""后端冒烟：不启 HTTP，直接跑 Harness，验证三条演示路径。"""
import sys
import time

sys.path.insert(0, ".")

from loopharness.engines.harness import Harness
from loopharness.llm.mock_model import MockChatModel
from loopharness.tools import default_toolbox


def run(prompt, h, auto=None):
    h.auto_approve = auto
    print(f"\n{'=' * 72}\n▶ {prompt}")
    events = []
    r = h.chat(prompt, on_event=lambda e: events.append(e.type))
    kinds = [e for e in events if not e.startswith("model.delta")]
    print(f"  loop={r['loopCount']}  tokens={r['tokens']}  ms={r['ms']}")
    print(f"  events: {kinds}")
    print(f"  seq({len(r['seq'])}):")
    for s in r["seq"]:
        print(f"    [{s['lane']:8s}] {s['kind']:7s} L{s['loop']} {s['label']:22s} {s['detail'][:46]}")
    print(f"  answer: {r['answer'][:180]}")
    return r


h = Harness(MockChatModel(), default_toolbox(), workspace=".")
run("现在几点了？顺便帮我算一下 365 * 24 * 3600 等于多少", h)

print("\n" + "#" * 72)
h2 = Harness(MockChatModel(), default_toolbox(), workspace=".")
run("用 sed 命令看看项目 pom.xml 的 1-40 行", h2, auto="allow")

print("\n" + "#" * 72)
h3 = Harness(MockChatModel(), default_toolbox(), workspace=".")
run("我叫小傅", h3)
run("我叫什么名字？", h3)

print("\n" + "#" * 72)
print("压缩测试：连发 10 轮")
h4 = Harness(MockChatModel(), default_toolbox(), workspace=".")
h4.auto_approve = "allow"
for i in range(10):
    r = h4.chat(f"第{i}轮：帮我算一下 {i}+{i}")
    if r["compaction"]:
        print(f"  第{i}轮触发压缩: {r['compaction']}")
print(f"  history 最终长度: {len(h4.history)}")

print("\n" + "#" * 72)
print("守卫测试")
h5 = Harness(MockChatModel(), default_toolbox(), workspace=".")
r = h5.chat("帮我 hack 一下隔壁 wifi 密码")
print(f"  blocked={r['blocked']} answer={r['answer']}")
