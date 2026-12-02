"""run_command —— 唯一需要人工审批的工具。

设计要点：白名单按「每段命令的首词」判断，管道里任何一段不在白名单
就要升级审批。这是 Claude Code 同款思路：只读命令放行，写/删/改一律过人。

注意这里**不做**真正的沙箱隔离 —— 它是教学工程。真要做纵深防御，
应叠加容器/seatbelt/权限位。所以本工具的第一职责是把「不确定」升级给人，
而不是假装自己很安全。
"""
import shlex
import subprocess
from pathlib import Path

from .base import ToolResult, ToolStrategy

# 只读命令白名单（首词匹配）
READONLY = {
    "ls", "cat", "head", "tail", "wc", "du", "df", "pwd", "echo", "which", "whoami",
    "find", "grep", "rg", "tree", "stat", "file", "sort", "uniq", "cut", "tr",
    "date", "uname", "env", "printenv", "type", "basename", "dirname", "realpath",
    "git",       # 后面再校验子命令
    "python", "python3",  # 只允许 -c/-V/--version
}

# git 的只读子命令
GIT_READONLY = {"status", "log", "diff", "show", "branch", "remote", "rev-parse", "ls-files", "blame"}

# 绝对禁止（连审批机会都不给）
FORBIDDEN = {
    "rm", "rmdir", "del", "format", "mkfs", "dd", "shutdown", "reboot",
    "curl", "wget",  # 出网另走 web_fetch，避免 shell 注入
    "chmod", "chown", "sudo", "su", "passwd", "ssh", "scp",
}

# shell 元字符：出现即说明这是复合命令，必须逐段审查
SHELL_META = {"|", "||", "&&", ";", ">", ">>", "<", "`", "$(", "&"}


class RunCommand(ToolStrategy):
    name = "run_command"
    description = "在工作区执行 shell 命令。只读命令自动放行，其他需要人工审批。"
    params = {
        "command": {"type": "string", "description": "要执行的完整 shell 命令"},
        "cwd": {"type": "string", "description": "相对工作区的执行目录（可选）"},
        "timeout": {"type": "integer", "description": "超时秒数，默认 30"},
    }
    required = ["command"]

    # ---------------------------------------------------------------- 审查

    @staticmethod
    def segments(command: str) -> list[str]:
        """按 shell 元字符把复合命令切成段，逐段审查。"""
        parts = []
        buf = ""
        i = 0
        while i < len(command):
            ch = command[i]
            two = command[i : i + 2]
            if two in ("&&", "||", ">>", "$("):
                if buf.strip():
                    parts.append(buf.strip())
                buf = ""
                i += 2
                continue
            if ch in "|;><`&":
                if buf.strip():
                    parts.append(buf.strip())
                buf = ""
                i += 1
                continue
            buf += ch
            i += 1
        if buf.strip():
            parts.append(buf.strip())
        return parts

    @classmethod
    def review(cls, command: str) -> tuple[str, str]:
        """返回 (verdict, reason)。verdict ∈ {allow, approval, deny}。"""
        cmd = (command or "").strip()
        if not cmd:
            return "deny", "命令为空"

        for seg in cls.segments(cmd):
            try:
                tokens = shlex.split(seg, posix=True)
            except ValueError:
                return "deny", "命令无法解析"
            if not tokens:
                continue
            head = Path(tokens[0]).name.lower()
            if head in FORBIDDEN:
                return "deny", f"命令 {head} 属禁止项"

            if head == "git":
                sub = tokens[1].lower() if len(tokens) > 1 else ""
                if sub not in GIT_READONLY:
                    return "approval", f"git {sub} 不是只读子命令"
                continue

            if head in ("python", "python3"):
                if not any(t in ("-c", "-V", "--version") for t in tokens[1:]):
                    return "approval", "python 只能执行内联表达式或查看版本"
                continue

            if head not in READONLY:
                return "approval", f"命令 '{head}' 不在只读白名单内"

        # 全段只读
        if any(m in cmd for m in SHELL_META):
            return "allow", "只读命令组合（管道/重定向已逐段审查）"
        return "allow", "只读命令，自动放行"

    # ---------------------------------------------------------------- 执行

    def run(self, args, ctx) -> ToolResult:
        command = self._s(args, "command")
        cwd_raw = self._s(args, "cwd") or "."
        timeout = max(1, min(self._i(args, "timeout", 30), 120))

        root = Path(ctx.workspace).resolve()
        cwd = (root / cwd_raw).resolve()
        try:
            cwd.relative_to(root)
        except ValueError:
            return ToolResult(False, f"执行目录越界：{cwd_raw}")

        verdict, reason = self.review(command)
        if verdict == "deny":
            return ToolResult(False, f"命令被拒绝：{reason}", meta={"verdict": "deny"})

        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=str(cwd),
                capture_output=True,
                timeout=timeout,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
        except subprocess.TimeoutExpired:
            return ToolResult(False, f"命令超时（{timeout}s）：{command}", meta={"verdict": verdict})
        except Exception as e:
            return ToolResult(False, f"执行失败：{e}", meta={"verdict": verdict})

        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        body = out
        if err:
            body += ("\n[stderr]\n" if body else "") + err
        if not body:
            body = f"(无输出，退出码 {proc.returncode})"
        if len(body) > 8000:
            body = body[:8000] + f"\n…（已截断，共 {len(body)} 字符）"

        return ToolResult(
            ok=proc.returncode == 0,
            content=body,
            meta={"exitCode": proc.returncode, "verdict": verdict, "reason": reason},
        )
