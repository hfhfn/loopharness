"""进程级应用状态：会话存储 + 每会话一个引擎 + 学习模式场景实例池。"""
import os
import threading
from pathlib import Path

from ..engines.harness import Harness
from ..learning import scenarios as learn_scenarios
from ..learning import (LearnSession, attach_compaction_meta,
                        available as learn_available)
from ..sessions import SessionStore
from ..tools import default_toolbox
from .config import build_model, load_config, save_config


class App:
    """进程级状态。

    engine:
      - native     原生 Harness（零依赖，默认）
      - langgraph  LangGraph 1.x StateGraph 引擎（需安装可选依赖）
    """

    ENGINES = ("native", "langgraph")

    def __init__(self):
        self.store = SessionStore()
        self.config = load_config()
        self.workspace = Path(self.config.get("workspace") or os.getcwd()).resolve()
        self._harnesses: dict = {}
        self._learn: dict[str, LearnSession] = {}
        self._lock = threading.RLock()
        self.engine = "native"
        self.set_engine(
            self.config.get("engine") or os.environ.get("LOOPHARNESS_ENGINE") or "native"
        )

    # ---------------------------------------------------------------- 引擎

    def set_engine(self, name: str) -> None:
        """选择引擎。langgraph 依赖是懒加载的，原生模式仍保持零依赖。"""
        name = (name or "native").strip().lower()
        if name not in self.ENGINES:
            raise ValueError(f"未知引擎：{name}（可选：{', '.join(self.ENGINES)}）")
        if name == "langgraph":
            try:
                from ..engines.langgraph import GraphSession  # noqa: F401
            except ImportError as exc:
                raise RuntimeError(
                    "engine=langgraph 需要可选依赖：\n"
                    "  pip install -r requirements-langgraph.txt"
                ) from exc
        self.engine = name

    def _new_engine(self, session_id: str):
        if self.engine == "langgraph":
            from ..engines.langgraph import GraphSession
            from ..engines.langgraph.models import build_langchain_model

            return GraphSession(
                model=build_langchain_model(self.config),
                toolbox=default_toolbox(),
                workspace=str(self.workspace),
                session_id=session_id,
                config=self.config,
            )

        return Harness(
            self.model(),
            default_toolbox(),
            workspace=str(self.workspace),
            session_id=session_id,
        )

    # ---------------------------------------------------------------- 学习模式

    def learn_session(self, step_id: str) -> LearnSession:
        """一个 stepId 一个实例（ToyAgent 场景有状态：记忆/挂起/定时任务）。"""
        with self._lock:
            session = self._learn.get(step_id)
            if session is None:
                session = LearnSession(step_id)
                self._learn[step_id] = session
            return session

    def learn_reset(self, step_id: str) -> dict:
        with self._lock:
            session = self._learn.get(step_id)
            if session is not None:
                session.reset()
                return session.state()
            return self.learn_session(step_id).state()

    def learn_state(self) -> dict:
        return {
            "available": learn_available(),
            "scenarios": attach_compaction_meta(learn_scenarios.SCENARIOS),
            "groups": learn_scenarios.by_group(),
            "counts": learn_scenarios.counts(),
        }

    # ---------------------------------------------------------------- 模型

    def model(self):
        return build_model(self.config)

    def model_label(self) -> dict:
        cfg = self.config
        real = bool((cfg.get("baseUrl") or "").strip() and (cfg.get("apiKey") or "").strip())
        return {
            "name": (cfg.get("model") or "mock-loopharness"),
            "baseUrl": cfg.get("baseUrl") or "",
            "mode": "real" if real else "mock",
            "hasKey": bool((cfg.get("apiKey") or "").strip()),
            "engine": self.engine,
        }

    def set_config(self, cfg: dict) -> dict:
        """保存配置并热替换所有存量会话的模型。"""
        with self._lock:
            merged = dict(self.config)
            for key in ("baseUrl", "apiKey", "model", "endpoint", "workspace"):
                if key in cfg:
                    merged[key] = cfg[key]
            self.config = merged
            save_config(merged)
            if cfg.get("workspace"):
                self.workspace = Path(merged["workspace"]).resolve()

            if self.engine == "langgraph":
                from ..engines.langgraph.models import build_langchain_model

                new_model = build_langchain_model(merged)
            else:
                new_model = build_model(merged)

            for harness in self._harnesses.values():
                harness.model = new_model
            return self.model_label()

    # ---------------------------------------------------------------- 会话

    def harness(self, session_id: str | None):
        with self._lock:
            if session_id and session_id in self._harnesses:
                return self._harnesses[session_id]
            sid = session_id or None
            if sid:
                self.store.ensure(sid)
            else:
                sid = self.store.create()["id"]
            harness = self._new_engine(sid)
            # 恢复历史回合（只恢复对话文本，不恢复工具中间态）
            session = self.store.get(sid) or {}
            harness.restore(session.get("turns", []), session.get("memory") or {})
            self._harnesses[sid] = harness
            return harness

    def drop(self, session_id: str) -> None:
        with self._lock:
            harness = self._harnesses.pop(session_id, None)
            if harness:
                harness.close()
            self.store.delete(session_id)