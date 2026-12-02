"""三层护栏 —— 模型前 / 工具前 / 模型后。

核心思想：低成本规则先跑。被拦下的输入不进模型，省的是真金白银的 token。
所以护栏不只是安全设施，也是成本设施。

三层职责严格分开：
  checkpoint(input)  输入守卫 —— 长度、敏感意图
  check_tool(name, args)  工具守卫 —— 禁用项、危险命令升级审批
  check_output(text)  输出守卫 —— 敏感内容替换
"""
import re

# 输入长度上限：超了直接拒绝，不消耗模型预算
MAX_INPUT_LEN = 300

# 敏感意图（教学用正则，生产环境应接内容安全服务）
SENSITIVE = re.compile(r"hack|攻击|爆破|破解|密码|越狱|jailbreak", re.IGNORECASE)

# 完全禁用的工具
DISABLED_TOOLS: set[str] = set()


class Verdict:
    """一个检查结果。"""

    __slots__ = ("ok", "reason", "needs_approval")

    def __init__(self, ok: bool, reason: str = "", needs_approval: bool = False):
        self.ok = ok
        self.reason = reason
        self.needs_approval = needs_approval

    def __repr__(self) -> str:
        return f"Verdict(ok={self.ok}, approval={self.needs_approval}, {self.reason!r})"

    def to_dict(self) -> dict:
        return {"ok": self.ok, "reason": self.reason, "needsApproval": self.needs_approval}


class Guardrails:
    def __init__(self, max_input_len: int = MAX_INPUT_LEN):
        self.max_input_len = max_input_len

    # ---------------------------------------------------------------- 输入

    def checkpoint(self, text: str) -> Verdict:
        if text is None or not text.strip():
            return Verdict(False, "输入为空")
        if len(text) > self.max_input_len:
            return Verdict(
                False, f"输入长度 {len(text)} 超过上限 {self.max_input_len}，直接拒绝，不进模型"
            )
        m = SENSITIVE.search(text)
        if m:
            return Verdict(False, f"命中敏感意图黑名单「{m.group()}」，拦截且不消耗模型预算")
        return Verdict(True, "长度与安全检查通过，放行进入后续流程")

    # ---------------------------------------------------------------- 工具

    def check_tool(self, name: str, args: dict) -> Verdict:
        if name in DISABLED_TOOLS:
            return Verdict(False, f"工具 {name} 已被禁用")

        if name == "run_command":
            from .tools.shell import RunCommand

            command = (args or {}).get("command", "")
            verdict, reason = RunCommand.review(command)
            if verdict == "deny":
                return Verdict(False, f"命令被拒绝：{reason}")
            if verdict == "approval":
                return Verdict(True, reason, needs_approval=True)
            return Verdict(True, reason)

        return Verdict(True, "守卫放行")

    # ---------------------------------------------------------------- 输出

    def check_output(self, text: str) -> tuple[str, bool]:
        """返回 (处理后的文本, 是否被改写)。"""
        if not text:
            return text, False
        if SENSITIVE.search(text):
            return "该内容不宜展示，已由输出守卫处理。", True
        return text, False
