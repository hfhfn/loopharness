"""教学演示用 Mock 模型 —— 无 API Key 也能跑通全链路。

它不是「伪智能」，而是「协议是真的、智能是演的」：
返回的是**真正的原生 tool_calls 结构**，Harness 用完全相同的代码路径
去执行工具、回填观察、再进下一轮循环。所以你在右侧时序图上看到的
动线，和接真模型时一模一样。

三条演示路径必须完整覆盖（这是 UI 验收的基准）：
  1. 多轮工具循环  —— 「现在几点了？顺便帮我算一下 365 * 24 * 3600」
  2. 人工审批      —— 「用 sed 看看 pom.xml 第 1-40 行」
  3. 跨轮记忆      —— 「我叫小傅」→「我叫什么」
"""
import json
import re
import time
from datetime import datetime

from .chat_model import ChatModel, ChatResponse, ToolCall

CITIES = {
    "北京": "晴，26℃，西北风 2 级",
    "上海": "多云，28℃，东南风 3 级",
    "广州": "雷阵雨，31℃，南风 2 级",
    "深圳": "阵雨，30℃，微风",
    "杭州": "晴，27℃，东风 2 级",
    "成都": "阴，22℃，微风",
}

_NAME_SAVE = re.compile(r"我(?:叫|的名字(?:是|叫)?)\s*(?!(?:什么|啥|谁))([\u4e00-\u9fa5A-Za-z0-9]{1,12})")
_LIKE_SAVE = re.compile(r"我(?:喜欢|爱)\s*([\u4e00-\u9fa5A-Za-z0-9·\s]{1,12})")
_EXPR = re.compile(r"(\d+(?:\.\d+)?(?:\s*[+\-*/]\s*\d+(?:\.\d+)?)+)")


class MockChatModel(ChatModel):
    name = "mock-loopharness"

    def __init__(self):
        self._turn_started = 0.0

    # ---------------------------------------------------------------- 入口

    def chat(self, messages, tools=None, on_delta=None) -> ChatResponse:
        # 压缩摘要请求：不是用户对话，单独处理（否则会被当成闲聊套话）
        compact_summary = self._maybe_compact(messages)
        if compact_summary is not None:
            self._stream(compact_summary, on_delta)
            return ChatResponse(content=compact_summary, usage=self._usage(messages, compact_summary))

        last_user = self._last_user_text(messages)
        tool_rounds = self._count_tool_results(messages)
        called = self._called_tools(messages)

        # 已有工具观察回填 → 看还有没有该调的工具，没有就收敛
        if tool_rounds > 0:
            remaining = self._decide(last_user, called)
            if remaining:
                calls = [
                    ToolCall(id=f"call_{int(time.time() * 1000)}_{i}", name=name, arguments=args)
                    for i, (name, args) in enumerate(remaining)
                ]
                return ChatResponse(content="", tool_calls=calls, usage=self._usage(messages, ""))
            answer = self._compose_answer(messages, last_user)
            self._stream(answer, on_delta)
            return ChatResponse(content=answer, usage=self._usage(messages, answer))

        # 第一轮：决定调哪个工具
        decision = self._decide(last_user, called)
        if not decision:
            answer = self._plain_answer(last_user)
            self._stream(answer, on_delta)
            return ChatResponse(content=answer, usage=self._usage(messages, answer))

        # 返回原生 tool_calls
        calls = [
            ToolCall(id=f"call_{int(time.time() * 1000)}_{i}", name=name, arguments=args)
            for i, (name, args) in enumerate(decision)
        ]
        return ChatResponse(
            content="",
            tool_calls=calls,
            usage=self._usage(messages, ""),
        )

    @staticmethod
    def _called_tools(messages) -> set[str]:
        """本回合已调用过的工具名（用于「一轮一个工具」的顺序演示）。"""
        out = set()
        for m in messages:
            role = getattr(m, "role", None) or (m.get("role") if isinstance(m, dict) else None)
            if role == "tool":
                name = getattr(m, "name", "") or (m.get("name", "") if isinstance(m, dict) else "")
                if name:
                    out.add(name)
        return out

    def _maybe_compact(self, messages) -> str | None:
        """识别「压缩摘要」请求，返回确定性摘要。

        判据：第一条 system 里含压缩提示词的关键句。
        这不是作弊 —— 教学 Mock 的职责就是让压缩链路真的跑起来、
        让右侧 COMPACTION 卡片显示真实数字，而不是走 fallback 截断。
        """
        if not messages:
            return None
        first = messages[0]
        role = getattr(first, "role", None) or (first.get("role") if isinstance(first, dict) else None)
        content = getattr(first, "content", "") or (first.get("content", "") if isinstance(first, dict) else "")
        if role != "system" or "压缩以下" not in (content or ""):
            return None

        transcript = ""
        for m in messages[1:]:
            c = getattr(m, "content", "") or (m.get("content", "") if isinstance(m, dict) else "")
            transcript += (c or "") + "\n"

        # 从对话流水里抽出可保留的稳定事实
        facts: list[str] = []
        for m in re.finditer(r"\[用户\] (.{1,120})", transcript):
            line = m.group(1).strip()
            if line and len(facts) < 6:
                facts.append(line)
        calc = re.findall(r"([\d\s+\-*/().]+) = ([\d,\-.]+)", transcript)

        parts = ["目标：用户在连续多轮对话中测试 Agent 的工具调用能力。"]
        if facts:
            parts.append("已发生的用户请求：" + "；".join(facts[:5]) + "。")
        if calc:
            pairs = "，".join(f"{a.strip()}={b}" for a, b in calc[:5])
            parts.append(f"已完成的计算：{pairs}。")
        parts.append("当前状态：会话正常，无失败步骤。下一步：继续按用户新指令执行。")
        return " ".join(parts)

    # ---------------------------------------------------------------- 决策

    def _decide(self, text: str, called: set[str] | None = None) -> list[tuple[str, dict]] | None:
        """返回 [(tool_name, args), ...]，None/空 表示没有该调的工具了。

        called 是本回合已调用过的工具名集合：Mock 故意「一轮只调一个」，
        这样时序图上能清楚看到 loop:2 / loop:3 的循环次数，
        而不是一次并行调完 —— 教学演示需要看得见循环。
        """
        called = called or set()
        t = text or ""
        picked: list[tuple[str, dict]] = []

        wants_time = bool(re.search(r"几点|时间|日期|今天是|现在", t))
        wants_calc = bool(re.search(r"算|计算|等于|多少|乘|\d\s*[+\-*/]\s*\d", t))
        wants_weather = bool(re.search(r"天气|气温|下雨|温度", t))
        wants_files = bool(re.search(r"文件|目录|项目|代码|看看|统计|多少行|pom|README", t))
        wants_sed = bool(re.search(r"sed|awk|管道|\||xargs", t))
        wants_memory_read = bool(re.search(r"我叫什么|我是谁|还记得我", t))
        wants_memory_write = bool(_NAME_SAVE.search(t) or _LIKE_SAVE.search(t))

        # 记忆读取优先（不需要模型猜）
        if wants_memory_read and "memory" not in called:
            return [("memory", {"action": "get", "key": "名字"})]

        # 危险命令 → 走审批（sed/awk 不在只读白名单）
        if wants_sed and "run_command" not in called:
            m = re.search(r"(\S+\.xml|\S+\.py|\S+\.md)", t)
            target = m.group(1) if m else "pom.xml"
            return [("run_command", {"command": f"sed -n '1,40p' {target}", "cwd": "."})]

        # 审批通过后不再重复调 calculator（"1-40" 会被误判成算式）
        after_approval = "run_command" in called

        # 按「时间 → 计算 → 天气 → 目录」的顺序一轮一个，循环次数可见
        if wants_time and "get_time" not in called:
            picked.append(("get_time", {}))
        if wants_weather and "get_weather" not in called:
            city = next((c for c in CITIES if c in t), "北京")
            picked.append(("get_weather", {"city": city}))
        if wants_calc and "calculator" not in called and not after_approval:
            m = _EXPR.search(t)
            expr = m.group(1).replace(" ", "") if m else "1+1"
            picked.append(("calculator", {"expression": expr}))
        if wants_files and not wants_sed and "fs_glob" not in called:
            picked.append(("fs_glob", {"pattern": "**/*", "limit": 20}))

        # 记事实
        if wants_memory_write:
            n = _NAME_SAVE.search(t)
            if n and "memory" not in called:
                picked.append(("memory", {"action": "set", "key": "名字", "value": n.group(1)}))
            lk = _LIKE_SAVE.search(t)
            if lk and "memory" not in called:
                picked.append(("memory", {"action": "set", "key": "喜好", "value": lk.group(1).strip()}))

        # 一轮只调一个工具（教学演示需要看见循环）
        return picked[:1] or None

    # ---------------------------------------------------------------- 收敛

    def _compose_answer(self, messages, last_user: str) -> str:
        results = self._tool_results(messages)
        if not results:
            return self._plain_answer(last_user)

        by_name: dict[str, list[str]] = {}
        for name, content in results:
            by_name.setdefault(name, []).append(content)

        lines: list[str] = []

        if "memory" in by_name:
            val = by_name["memory"][-1].strip()
            if val.startswith("已记住"):
                # set 的回执形如「已记住：名字 = 小傅」，取出值
                got = val.split("=", 1)[-1].strip() if "=" in val else ""
                if got:
                    lines.append(f"好，记住了：**{got}**。后续对话我会一直记着。")
                else:
                    lines.append("好，已存入记忆。")
            elif val and val not in ("(空)", "(记忆为空)"):
                lines.append(f"你叫 **{val}**（来自画像记忆，不依赖模型猜测）。")
            else:
                lines.append("我这边还没有你的画像记录。告诉我「我叫 XX」，我就记住了。")

        if "get_time" in by_name:
            lines.append(f"现在是 **{by_name['get_time'][-1].strip()}**。")

        if "calculator" in by_name:
            raw = by_name["calculator"][-1].strip()
            lines.append(f"计算结果：**{raw}**。")
            if "31536000" in raw.replace(",", ""):
                lines.append("顺带一提，31,536,000 正好是一年（365 天）的秒数。")

        if "get_weather" in by_name:
            lines.append(f"天气查询结果：{by_name['get_weather'][-1].strip()}")

        if "fs_glob" in by_name:
            body = by_name["fs_glob"][-1].strip()
            count = len([x for x in body.splitlines() if x.strip()])
            lines.append(f"当前工作目录下扫到 **{count}** 个条目（前 20 个）：\n")
            lines.append("```\n" + body[:1200] + "\n```")

        if "run_command" in by_name:
            body = by_name["run_command"][-1].strip()
            lines.append("命令已执行，输出如下：\n")
            lines.append("```\n" + body[:1600] + "\n```")

        if not lines:
            return self._plain_answer(last_user)

        lines.append(
            "\n> 这一轮 Agent Loop 里，模型没有硬算，而是先决定调用工具、"
            "拿到观察结果后再组织回答 —— 这就是 Harness 的全部秘密。"
        )
        return "\n\n".join(lines)

    def _plain_answer(self, text: str) -> str:
        t = (text or "").strip()
        if not t:
            return "请输入内容。"
        if re.search(r"你是谁|介绍一下自己|什么模型", t):
            return (
                "我是 **LoopHarness** 里的 Mock 模型 —— 一个教学替身。\n\n"
                "我不联网、不花钱，但返回的是**真的原生 `tool_calls`**，"
                "所以你能在右侧时序图里看到完整的 Agent Loop 动线。"
                "配一个 OpenAI 兼容的 API Key，骨架不变，立刻换上真大脑。"
            )
        if re.search(r"你好|hi|hello|在吗", t, re.I):
            return "你好。试试问我「现在几点了？顺便算一下 365 * 24 * 3600」，看看右侧时序图怎么动。"
        return (
            f"收到：「{t[:80]}」。\n\n"
            "这个问题我没有现成工具可用，所以直接作答。"
            "你可以试试让我查天气、算数、看时间、扫目录 —— 那些会触发工具调用，"
            "右侧的 **执行时序** 会实时画出动线。"
        )

    # ---------------------------------------------------------------- 工具

    @staticmethod
    def _last_user_text(messages) -> str:
        for m in reversed(messages):
            role = getattr(m, "role", None) or (m.get("role") if isinstance(m, dict) else None)
            if role == "user":
                c = getattr(m, "content", None)
                if c is None and isinstance(m, dict):
                    c = m.get("content")
                return (c or "").strip()
        return ""

    @staticmethod
    def _count_tool_results(messages) -> int:
        n = 0
        for m in messages:
            role = getattr(m, "role", None) or (m.get("role") if isinstance(m, dict) else None)
            if role == "tool":
                n += 1
        return n

    @staticmethod
    def _tool_results(messages) -> list[tuple[str, str]]:
        out = []
        for m in messages:
            role = getattr(m, "role", None) or (m.get("role") if isinstance(m, dict) else None)
            if role != "tool":
                continue
            name = getattr(m, "name", "") or (m.get("name", "") if isinstance(m, dict) else "")
            content = getattr(m, "content", "") or (m.get("content", "") if isinstance(m, dict) else "")
            out.append((name, content or ""))
        return out

    @staticmethod
    def _stream(text: str, on_delta):
        """按小块吐字，模拟流式（让前端增量渲染真的动起来）。"""
        if not on_delta:
            return
        step = 6
        for i in range(0, len(text), step):
            on_delta(text[i : i + step])

    @staticmethod
    def _usage(messages, answer: str) -> dict:
        from ..tokens import estimate

        p = sum(estimate(getattr(m, "content", "") or "") for m in messages)
        c = estimate(answer)
        return {"prompt": p, "completion": c, "total": p + c}
