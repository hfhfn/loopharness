"""启动 HTTP 服务并打印运行信息。"""
from http.server import ThreadingHTTPServer

from .. import __version__
from ..sessions import data_dir
from ..tools import default_toolbox
from .app import App
from .routes import Handler


def run(host: str = "127.0.0.1", port: int = 8090, engine: str | None = None):
    app = App()
    if engine:
        app.set_engine(engine)
    Handler.app = app

    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True

    label = app.model_label()
    mode = (
        "Mock 教学模式（未配置 api-key，协议是真的、智能是演的）"
        if label["mode"] == "mock"
        else f"OpenAI 兼容（{label['name']}）"
    )

    print("=" * 66)
    print(f"  LoopHarness v{__version__}  ·  把 Agent 拆开给你看")
    print("=" * 66)
    print(f"  已启动:   http://{host}:{port}")
    print(f"  引擎:     {app.engine}")
    print(f"  模型:     {mode}")
    print(f"  工作区:   {app.workspace}")
    print(f"  数据目录: {data_dir()}")
    print(f"  内置工具: {len(default_toolbox())} 个")
    print("=" * 66)
    print("  Ctrl+C 停止")
    print()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        httpd.server_close()