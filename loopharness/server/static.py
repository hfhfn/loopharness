"""静态文件托管 —— web/ 原样服务，带目录穿越防护。"""
import mimetypes
from pathlib import Path

WEB_ROOT = Path(__file__).parent.parent / "web"


def serve_static(handler, path: str):
    if path in ("", "/"):
        path = "/index.html"

    rel = path.lstrip("/").replace("\\", "/")
    if ".." in rel.split("/"):
        return handler._err("非法路径", 403)

    target = (WEB_ROOT / rel).resolve()
    try:
        target.relative_to(WEB_ROOT.resolve())
    except ValueError:
        return handler._err("非法路径", 403)

    if not target.is_file():
        return handler._err("未找到", 404)

    content_type, _ = mimetypes.guess_type(str(target))
    content_type = content_type or "application/octet-stream"
    if content_type.startswith("text/") or content_type in (
        "application/javascript", "application/json",
    ):
        content_type += "; charset=utf-8"

    data = target.read_bytes()
    handler.send_response(200)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(data)))
    # 开发期不缓存，避免改了 CSS 看不到效果
    handler.send_header("Cache-Control", "no-cache")
    handler.end_headers()
    try:
        handler.wfile.write(data)
    except (BrokenPipeError, ConnectionResetError):
        pass