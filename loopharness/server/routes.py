"""HTTP 路由 —— REST API、SSE 对话流与静态文件入口。"""
import json
import re
import time
import traceback
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse

from .. import __version__
from ..learning import articles as learn_articles
from ..learning import scenarios as learn_scenarios
from .app import App
from .sse import SSEChannel
from .static import serve_static


class Handler(BaseHTTPRequestHandler):
    server_version = f"LoopHarness/{__version__}"
    app: App = None  # 由 runner.run() 注入
    #: 单连接读超时。SSE 会长时间占着连接，但读请求体本身必须很快。
    timeout = 60
    protocol_version = "HTTP/1.1"

    # ---------------------------------------------------------------- 基础

    def log_message(self, fmt, *args):
        # 静音默认 access log，只在出错时打
        pass

    def _json(self, obj, code: int = 200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _err(self, msg: str, code: int = 400):
        self._json({"error": msg}, code)

    def _body(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            if not raw:
                return {}
            return json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            return {}

    # ---------------------------------------------------------------- 路由

    def do_GET(self):
        path = urlparse(self.path).path
        try:
            if path == "/api/health":
                return self._json({"ok": True, "version": __version__})
            if path == "/api/model":
                return self._json(self.app.model_label())
            if path == "/api/sessions":
                return self._json({
                    "sessions": self.app.store.list(),
                    "total": self.app.store.count(),
                })
            match = re.fullmatch(r"/api/sessions/([0-9a-zA-Z_]+)", path)
            if match:
                session = self.app.store.get(match.group(1))
                if not session:
                    return self._err("会话不存在", 404)
                return self._json(session)
            if path == "/api/state":
                sid = urlparse(self.path).query.split("sid=")[-1] if "sid=" in self.path else None
                return self._json(self.app.harness(sid).state())

            # ---- 学习模式 ----
            if path == "/api/learn/scenarios":
                return self._json(self.app.learn_state())
            match = re.fullmatch(r"/api/learn/article/([0-9a-zA-Z_]+)", path)
            if match:
                step_id = match.group(1)
                article = learn_articles.get(step_id)
                meta = learn_scenarios.BY_ID.get(step_id, {})
                return self._json({"stepId": step_id, "meta": meta, "article": article})
            match = re.fullmatch(r"/api/learn/state/([0-9a-zA-Z_]+)", path)
            if match:
                return self._json(self.app.learn_session(match.group(1)).state())

            return serve_static(self, path)
        except Exception:
            traceback.print_exc()
            return self._err("服务内部错误", 500)

    def do_DELETE(self):
        path = urlparse(self.path).path
        match = re.fullmatch(r"/api/sessions/([0-9a-zA-Z_]+)", path)
        if match:
            self.app.drop(match.group(1))
            return self._json({"ok": True})
        return self._err("未知接口", 404)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            if path == "/api/chat/stream":
                return self._chat_stream()
            if path == "/api/approve":
                return self._approve()
            if path == "/api/sessions":
                return self._json(self.app.store.create())
            if path == "/api/model":
                return self._json({"model": self.app.set_config(self._body())})
            if path == "/api/model/test":
                body = self._body()
                cfg = dict(self.app.config)
                cfg.update({key: value for key, value in body.items() if value})
                from ..llm.openai_model import OpenAiChatModel

                model = OpenAiChatModel(
                    cfg.get("baseUrl", ""), cfg.get("apiKey", ""),
                    cfg.get("model", ""),
                    cfg.get("endpoint") or "/chat/completions",
                )
                ok, message = model.test()
                return self._json({"ok": ok, "message": message})
            if path == "/api/reset":
                body = self._body()
                harness = self.app.harness(body.get("sessionId"))
                harness.reset()
                return self._json({"ok": True, "state": harness.state()})

            # ---- 学习模式 ----
            if path == "/api/learn/chat/stream":
                return self._learn_stream()
            match = re.fullmatch(r"/api/learn/reset/([0-9a-zA-Z_]+)", path)
            if match:
                return self._json({
                    "ok": True,
                    "state": self.app.learn_reset(match.group(1)),
                })
            return self._err("未知接口", 404)
        except Exception:
            traceback.print_exc()
            return self._err("服务内部错误", 500)

    # ---------------------------------------------------------------- 核心

    def _chat_stream(self):
        """SSE 流式对话。

        关键顺序：必须先把请求体读完（_body），再发响应头。
        反过来会让 HTTP/1.1 的请求体残留在连接里，被当成下一个请求的起始行。
        """
        body = self._body()
        session_id = body.get("sessionId")
        message = (body.get("message") or "").strip()
        if not message:
            return self._err("message 不能为空")

        harness = self.app.harness(session_id)
        channel = SSEChannel(self)
        channel.send_headers()

        # 首帧：告诉前端 sessionId（新建会话时前端还不知道）
        if not channel.send_frame("session", {"sessionId": harness.session_id}):
            return

        def worker(channel: SSEChannel):
            result = harness.chat(message, on_event=channel.push_event)

            turn = {
                "input": message,
                "answer": result["answer"],
                "tokens": result["tokens"],
                "ms": result["ms"],
                "loopCount": result["loopCount"],
                "seq": result["seq"],
                "context": result.get("context"),
                "compaction": result.get("compaction"),
                "ts": time.time(),
            }
            self.app.store.append_turn(harness.session_id, turn)

            session = self.app.store.get(harness.session_id) or {}
            if session.get("memory") != harness.memory.all():
                session["memory"] = harness.memory.all()
                self.app.store._flush()

            model_name = (
                getattr(harness.model, "name", None)
                or getattr(harness.model, "model_name", None)
                or "unknown"
            )
            return {
                "type": "done",
                "sessionId": harness.session_id,
                "tokens": result["tokens"],
                "ms": result["ms"],
                "loopCount": result["loopCount"],
                "context": result.get("context"),
                "compaction": result.get("compaction"),
                "model": model_name,
            }

        channel.run(worker)

    def _learn_stream(self):
        """学习模式 SSE —— 跑一个 ToyAgent 场景，事件格式与对话流一致。"""
        body = self._body()
        step_id = (body.get("stepId") or "").strip()
        message = (body.get("message") or "").strip()
        if not step_id:
            return self._err("stepId 不能为空")
        if not message:
            return self._err("message 不能为空")
        if step_id not in learn_scenarios.BY_ID:
            return self._err(f"未知场景：{step_id}", 404)

        session = self.app.learn_session(step_id)
        channel = SSEChannel(self)
        channel.send_headers()

        def worker(channel: SSEChannel):
            result = session.chat(message, on_event=channel.push_event)
            return {
                "type": "done",
                "stepId": step_id,
                "answer": result["answer"],
                "seq": result["seq"],
                "ms": result["ms"],
                "loopCount": result["loopCount"],
                "pending": result.get("pending"),
                "tokens": result.get("tokens"),
                "compaction": result.get("compaction"),
                "context": result.get("context"),
            }

        channel.run(worker)

    def _approve(self):
        body = self._body()
        session_id = body.get("sessionId")
        call_id = body.get("callId")
        decision = (body.get("decision") or "deny").lower()
        if decision not in ("allow", "trust", "deny"):
            return self._err("decision 必须是 allow / trust / deny")
        harness = self.app.harness(session_id)
        ok = harness.gate.decide(call_id, decision)
        return self._json({"ok": ok, "decision": decision})