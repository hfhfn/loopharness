"""ToyAgent-Python 路径挂载。

默认找同级目录，可用 LOOPHARNESS_TOYAGENT_PATH / TOYAGENT_PY_PATH 覆盖。
导入本模块即完成 sys.path 挂载，后面才能 import toyagent。
"""
import importlib
import os
import sys

# ---------------------------------------------------------------- 路径挂载

#: ToyAgent-Python 仓库位置。默认找同级目录，可用环境变量覆盖。
DEFAULT_PATHS = [
    os.environ.get("TOYAGENT_PY_PATH", ""),
    r"D:\work\ToyAgent-Python",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "..", "ToyAgent-Python"),
]


def _ensure_importable() -> str | None:
    """把 ToyAgent-Python 挂到 sys.path。返回实际路径，失败返回 None。"""
    for p in DEFAULT_PATHS:
        if not p:
            continue
        p = os.path.abspath(p)
        if os.path.isdir(os.path.join(p, "toyagent")) and p not in sys.path:
            sys.path.insert(0, p)
            return p
    return None


_TOYAGENT_PATH = _ensure_importable()


def available() -> bool:
    """ToyAgent-Python 是否可用。"""
    if not _TOYAGENT_PATH:
        return False
    try:
        importlib.import_module("toyagent.agents")
        return True
    except Exception:
        return False


def toyagent_path() -> str:
    return _TOYAGENT_PATH or ""

