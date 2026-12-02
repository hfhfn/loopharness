"""ToyAgent trace → LoopHarness 时序图节点的映射。

只做纯数据转换：trace 类型映射、轮次推断、缺失动线补全、压缩元数据。
"""
import re

# ---------------------------------------------------------------- trace 映射

#: ToyAgent 的 trace.type → (lane, kind)
#: lane ∈ user/harness/model/tool；kind ∈ call/return/note/guard
#:
#: 映射目标：让时序图「看起来像真的发生了什么」。
#: 所以 model 发起的工具调用必须是 model→call（而不是 tool→return），
#: 否则图上会看到工具自己凭空产生结果，没有谁在调它。
TRACE_MAP = {
    "prompt":      ("harness", "note"),    # 组装系统提示词
    "intent":      ("model",   "note"),    # 意图识别（模型的内部判断，不是回传）
    "thought":     ("model",   "note"),    # 思考（模型内部）
    "action":      ("model",   "call"),    # 模型决定调工具 → 发出调用
    "tool":        ("harness", "call"),    # 宿主执行工具 → 发出调用（指向工具泳道）
    "observation": ("tool",    "return"),  # 工具返回结果 → 回传
    "retrieve":    ("tool",    "return"),  # RAG 检索返回
    "mcp":         ("tool",    "return"),  # MCP 调用返回
    "memory":      ("harness", "note"),    # 记忆读写
    "skill":       ("harness", "note"),    # 技能选择
    "agent":       ("harness", "note"),    # 多智能体角色
    "node":        ("harness", "note"),    # 工作流节点
    "edge":        ("harness", "note"),    # 条件边
    "load":        ("harness", "note"),    # 知识加载
    "compile":     ("harness", "note"),    # 知识编译（LLM-Wiki）
    "next":        ("harness", "note"),    # 流程推进
    "guard":       ("harness", "guard"),   # 守卫 / 审批（红色）
    "warn":        ("harness", "guard"),   # 保险丝告警（红色）
    "compress":    ("harness", "guard"),   # 触发上下文压缩（红，最值得注意）
    "final":       ("model",   "return"),  # 最终答案
}

#: ToyAgent 里「工具执行」这一类，需要额外补一条 tool→return 的观察回传，
#: 否则图上只有调出没有回填。这里列出需要补的类型。
PRODUCES_OBSERVATION = {"tool"}

#: 挂起态的文本特征（ToyAgent-Python 是文本对话式审批/提问，不是 UI 卡片）
#: step20 审批：明确要求回复「批准」
#: step19 提问：以问句结尾并说明「直接回复即可」/「请问…出发」
PENDING_MARKERS = (
    "请回复：「批准」",
    "请回复：批准",
    "审批仍挂起",
    "没看懂你的决定",
    "直接回复即可",
    "我会带着你的答复继续",
)

#: step19 这类追问：文本里出现「请问」+ 问号，且提到继续任务
PENDING_ASK_PATTERN = re.compile(r"请问.{0,40}？|需要确认.{0,30}？|请提供.{0,30}？")

#: 各场景的挂起态快捷选项（供前端渲染按钮）
PENDING_OPTIONS = {
    "approval": ["批准", "批准并记住", "拒绝"],
    "ask": [],          # step19 是自由文本回答，不给固定选项
}


def trace_to_seq(trace: list, loop_hint: int = 1) -> list[dict]:
    """把 ToyAgent 的 trace 转成时序图节点。

    ToyAgent 的 trace 是扁平的 [{type,label,detail}]，没有 loop 概念。
    这里做两件事：

    1. **补全动线**：`tool` 类 trace 只描述了「执行了工具」，但时序图需要
       一条 model→tool 的调用和一条 tool→harness 的回填。缺任何一半，
       图上就会出现「工具凭空产生结果」。所以为每条工具执行补一对箭头。

    2. **推断轮次**：每出现一次 action（模型决定调工具）轮次 +1；
       没有 action 的场景（多智能体、工作流）按存在工具执行也算一轮。
    """
    seq = []
    loop = 0
    pending_obs = None      # 待补的观察回填（等 tool 的 detail）

    def push(lane, kind, label, detail, lp):
        seq.append({
            "lane": lane, "kind": kind, "label": label,
            "detail": (detail or "")[:160], "loop": lp,
        })

    for t in trace or []:
        typ = (t.get("type") or "").strip()
        label = (t.get("label") or "").strip()
        detail = (t.get("detail") or "").strip()
        lane, kind = TRACE_MAP.get(typ, ("harness", "note"))

        # action：模型发起调用 → 新一轮
        if typ == "action":
            loop += 1
        # 没有 action 的场景：工具执行本身也算一轮，否则 loop 永远是 0
        elif typ == "tool" and loop == 0:
            loop = 1

        this_loop = loop

        # ---- observation：补到挂起的回填上 ----
        if typ == "observation" and pending_obs is not None:
            push("tool", "return", pending_obs["label"], detail, pending_obs["loop"])
            pending_obs = None
            continue

        # ---- tool：宿主执行工具 ----
        if typ == "tool":
            # 「终端会话就绪 / 工作区已进入提示词」是宿主状态说明，不是调工具。
            # 只认这一种：明确提到"就绪"且没有执行动作。
            if "就绪" in label and "执行" not in label:
                push("harness", "note", label, detail, this_loop)
                continue
            push("model", "call", label, detail, this_loop)
            pending_obs = {"label": tool_name_from(label, detail), "loop": this_loop}
            continue

        push(lane, kind, label, detail, this_loop)

    # 有工具执行但整个 trace 里没有 observation 的场景：
    #   - step19/20：挂起在等人，本来就没有即时回传
    #   - step26：任务是异步的，结果在未来产生
    # 补一条"未回传"的占位，让画面明确表达「箭头悬空是因为真的还没回来」，
    # 而不是看起来像画错了。
    if pending_obs is not None:
        push("tool", "return", pending_obs["label"] + "（未回传）",
             "等待人工决策 / 异步执行中", pending_obs["loop"])

    return seq


def tool_name_from(label: str, detail: str) -> str:
    """从 trace 文本里抠出工具名，用于「回传 xxx」的标签。

    ToyAgent 的 tool trace 形如 label="模型发起工具调用" detail="get_weather {...}"
    或 label="schedule_task · 一次性注册"。优先取 detail 首词，其次取 label 首词。
    """
    head = (detail or "").strip().split()
    if head and ("_" in head[0] or head[0].isascii()):
        return "回传 " + head[0].strip("：:(")
    head2 = (label or "").split("·")[0].strip()
    if head2 and head2.isascii():
        return "回传 " + head2
    return "回传 " + (label or "工具").strip()


def count_loops(seq: list) -> int:
    """seq 里的最大轮次，用作 loop:N 徽标。"""
    return max([s.get("loop", 0) for s in seq] or [0])


# ---------------------------------------------------------------- 纯 note 场景

#: 有些场景（提示词工程、工具注册表、工作流状态机、多智能体）的 trace 全是
#: 语义节点，没有 call/return 配对。全画成 note 会在图上变成一串没有方向的
#: 方框，看不出"谁在做什么"。
#:
#: 这里给这些节点补一层方向：把「模型动作」类节点改成 model→harness 的调用，
#: 把「产出结论」类节点改成 harness→model 的回传。判据是标签里的动词。
_MODEL_ACT_VERBS = ("注入", "按人设", "节点", "规划者", "写手", "研究员",
                    "注册表", "编译", "加载", "选择", "判定")
_PROD_VERBS = ("作答", "汇总", "输出", "生成", "清单", "结果", "通过", "完成", "END")


def _orient_notes(seq: list) -> list:
    """把纯 note 的 seq 补上方向感（不改动已有 call/return 的场景）。"""
    if any(s["kind"] in ("call", "return") for s in seq):
        return seq

    out = []
    for s in seq:
        label = s.get("label") or ""
        if any(v in label for v in _PROD_VERBS):
            # 产出类 → 从宿主回传到模型（模型据此输出）
            out.append({**s, "lane": "model", "kind": "return"})
        else:
            # 动作类 → 模型发出调用，宿主执行
            out.append({**s, "lane": "model", "kind": "call"})
    return out


#: 各场景的上下文窗口参数。没列出的场景不涉及压缩。
#: 数值取自 ToyAgent-Python 源码常量，改那边要同步改这里。
COMPACTION_CAPS = {
    "step05": {"kind": "history", "threshold": 8, "keep": 6,
               "note": "历史超过 8 条即触发压缩，保留最近 6 条（MAX_ROUNDS=4）"},
    "step17": {"kind": "budget", "threshold": 100, "keep": 3,
               "note": "每次调模型前按 token 预算裁剪（BUDGET_TOKENS=100）"},
    "step18": {"kind": "history", "threshold": 10, "keep": 6,
               "note": "历史超过 10 条即触发压缩，保留最近 6 条（COMPRESS_THRESHOLD=10）"},
}


def compaction_meta(step_id: str) -> dict:
    """该场景的压缩能力（静态，不看运行时状态）。"""
    cap = COMPACTION_CAPS.get(step_id)
    if not cap:
        return {"applies": False, "note": "本场景不涉及上下文压缩"}
    return {"applies": True, "watermark": 0, "fired": False, **cap}


def attach_compaction_meta(scenarios: list) -> list:
    """把压缩能力挂到场景元数据上。

    前端在「还没发消息」时也要能显示正确的初始水位，
    否则只能等第一条 turn.end 才知道这个场景支不支持压缩。
    """
    out = []
    for sc in scenarios:
        item = dict(sc)
        item["compaction"] = compaction_meta(sc.get("id", ""))
        out.append(item)
    return out

