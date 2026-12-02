#!/usr/bin/env python3
"""LoopHarness 启动入口。

    python run.py                    # 默认 127.0.0.1:8090
    python run.py --port 9000        # 换端口
    python run.py --workspace D:/x   # 换工作区（工具只能访问这里）
    python run.py --engine langgraph # 切换 LangGraph 1.x 引擎
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from loopharness.server import run  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="LoopHarness —— 把 Agent 拆开给你看")
    ap.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1）")
    ap.add_argument("--port", type=int, default=8090, help="监听端口（默认 8090）")
    ap.add_argument("--workspace", default=None, help="工具可访问的工作区目录")
    ap.add_argument(
        "--engine", choices=("native", "langgraph"), default=None,
        help="Agent 引擎：native 原生零依赖（默认）/ langgraph LangGraph 1.x",
    )
    args = ap.parse_args()

    if args.engine == "langgraph":
        from importlib.util import find_spec

        if find_spec("langgraph") is None:
            raise SystemExit(
                "engine=langgraph 需要可选依赖，请先执行：\n"
                "  pip install -r requirements-langgraph.txt"
            )

    if args.workspace or args.engine:
        from loopharness.server import load_config, save_config

        cfg = load_config()
        if args.workspace:
            cfg["workspace"] = str(Path(args.workspace).resolve())
        if args.engine:
            cfg["engine"] = args.engine
        save_config(cfg)

    run(host=args.host, port=args.port, engine=args.engine)


if __name__ == "__main__":
    main()
