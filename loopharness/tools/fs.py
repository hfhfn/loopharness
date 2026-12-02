"""文件系统工具 —— 全部限制在 workspace 根内。

边界检查放在一个地方（_resolve），所有 fs 工具共用。
这样新增工具不会忘记做路径逃逸检查。
"""
import fnmatch
import os
import re
from pathlib import Path

from .base import ToolResult, ToolStrategy

MAX_READ = 200_000  # 单次读取上限，防止把大文件灌进上下文


def _resolve(ctx, raw: str) -> Path:
    """把用户/模型给的路径解析成绝对路径，并确保不逃出 workspace。"""
    root = Path(ctx.workspace).resolve()
    p = Path(raw or ".")
    if not p.is_absolute():
        p = root / p
    p = p.resolve()
    # 逃逸检查：必须是 root 本身或 root 的子路径
    try:
        p.relative_to(root)
    except ValueError:
        raise PermissionError(f"路径越界：{raw} 不在工作区 {root} 内")
    return p


class FsRead(ToolStrategy):
    name = "fs_read"
    description = "读取工作区内某个文本文件的内容，可指定起止行。"
    params = {
        "path": {"type": "string", "description": "相对工作区的文件路径"},
        "start": {"type": "integer", "description": "起始行（1 起，可选）"},
        "limit": {"type": "integer", "description": "最多读取行数（可选，默认 200）"},
    }
    required = ["path"]

    def run(self, args, ctx) -> ToolResult:
        try:
            p = _resolve(ctx, self._s(args, "path"))
        except PermissionError as e:
            return ToolResult(False, str(e))
        if not p.exists():
            return ToolResult(False, f"文件不存在：{args.get('path')}")
        if p.is_dir():
            return ToolResult(False, f"{args.get('path')} 是目录，请用 fs_glob")
        try:
            text = p.read_text(encoding="utf-8", errors="replace")[:MAX_READ]
        except Exception as e:
            return ToolResult(False, f"读取失败：{e}")

        lines = text.splitlines()
        start = max(1, self._i(args, "start", 1))
        limit = max(1, self._i(args, "limit", 200))
        chunk = lines[start - 1 : start - 1 + limit]
        head = f"# {p.name} · 第 {start}-{start + len(chunk) - 1} 行 / 共 {len(lines)} 行\n"
        return ToolResult(True, head + "\n".join(chunk), meta={"lines": len(lines)})


class FsWrite(ToolStrategy):
    name = "fs_write"
    description = "把内容整体写入工作区内的文件（覆盖）。父目录会自动创建。"
    params = {
        "path": {"type": "string", "description": "相对工作区的文件路径"},
        "content": {"type": "string", "description": "完整文件内容"},
    }
    required = ["path", "content"]

    def run(self, args, ctx) -> ToolResult:
        try:
            p = _resolve(ctx, self._s(args, "path"))
        except PermissionError as e:
            return ToolResult(False, str(e))
        content = self._s(args, "content")
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
        except Exception as e:
            return ToolResult(False, f"写入失败：{e}")
        return ToolResult(True, f"已写入 {p.name}（{len(content)} 字符）", meta={"bytes": len(content)})


class FsEdit(ToolStrategy):
    name = "fs_edit"
    description = "在文件里做一次精确字符串替换（old 必须在文件中唯一出现）。"
    params = {
        "path": {"type": "string", "description": "相对工作区的文件路径"},
        "old": {"type": "string", "description": "要被替换的原文本"},
        "new": {"type": "string", "description": "替换后的文本"},
    }
    required = ["path", "old", "new"]

    def run(self, args, ctx) -> ToolResult:
        try:
            p = _resolve(ctx, self._s(args, "path"))
        except PermissionError as e:
            return ToolResult(False, str(e))
        if not p.exists():
            return ToolResult(False, f"文件不存在：{args.get('path')}")
        old = self._s(args, "old")
        new = self._s(args, "new")
        text = p.read_text(encoding="utf-8", errors="replace")
        n = text.count(old)
        if n == 0:
            return ToolResult(False, "未找到要替换的文本")
        if n > 1:
            return ToolResult(False, f"原文本出现 {n} 次，不唯一，请提供更多上下文")
        p.write_text(text.replace(old, new, 1), encoding="utf-8")
        return ToolResult(True, f"已在 {p.name} 中替换 1 处")


class FsGlob(ToolStrategy):
    name = "fs_glob"
    description = "按 glob 模式查找工作区内的文件路径（如 **/*.py）。"
    params = {
        "pattern": {"type": "string", "description": "glob 模式，默认 **/*"},
        "limit": {"type": "integer", "description": "最多返回条数，默认 50"},
    }
    required = []

    def run(self, args, ctx) -> ToolResult:
        root = Path(ctx.workspace).resolve()
        pattern = self._s(args, "pattern") or "**/*"
        limit = max(1, min(self._i(args, "limit", 50), 500))
        skip = {".git", "node_modules", "__pycache__", ".venv", "dist", "build"}
        hits: list[str] = []
        try:
            for p in root.rglob("*"):
                if any(part in skip for part in p.parts):
                    continue
                rel = p.relative_to(root).as_posix()
                if fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(p.name, pattern):
                    hits.append(rel + ("/" if p.is_dir() else ""))
                    if len(hits) >= limit:
                        break
        except Exception as e:
            return ToolResult(False, f"遍历失败：{e}")
        if not hits:
            return ToolResult(True, f"没有匹配 {pattern} 的条目")
        return ToolResult(True, "\n".join(sorted(hits)), meta={"count": len(hits)})


class FsGrep(ToolStrategy):
    name = "fs_grep"
    description = "在工作区文件内容里做正则搜索，返回命中行（含行号）。"
    params = {
        "pattern": {"type": "string", "description": "正则表达式"},
        "glob": {"type": "string", "description": "限定文件类型，如 *.py（可选）"},
        "limit": {"type": "integer", "description": "最多返回命中行数，默认 40"},
    }
    required = ["pattern"]

    def run(self, args, ctx) -> ToolResult:
        root = Path(ctx.workspace).resolve()
        try:
            rx = re.compile(self._s(args, "pattern"))
        except re.error as e:
            return ToolResult(False, f"正则不合法：{e}")
        globpat = self._s(args, "glob") or "*"
        limit = max(1, min(self._i(args, "limit", 40), 200))
        skip = {".git", "node_modules", "__pycache__", ".venv", "dist", "build"}
        out: list[str] = []
        for p in root.rglob(globpat):
            if not p.is_file() or any(part in skip for part in p.parts):
                continue
            try:
                if p.stat().st_size > 2_000_000:
                    continue
                for i, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if rx.search(line):
                        rel = p.relative_to(root).as_posix()
                        out.append(f"{rel}:{i}: {line.strip()[:200]}")
                        if len(out) >= limit:
                            return ToolResult(True, "\n".join(out), meta={"count": len(out)})
            except Exception:
                continue
        return ToolResult(True, "\n".join(out) if out else "没有命中", meta={"count": len(out)})
