"""OpenAI 兼容协议的模型实现（DeepSeek / 通义 / 智谱 / Ollama 均适用）。

核心就一次 HTTP 调用：POST {base_url}/chat/completions。
流式时逐行解析 `data: {...}`，把 delta.content 通过 on_delta 回调吐出去，
同时按 index 增量拼接 tool_calls 的 arguments 分片。

只用标准库 urllib —— 零第三方依赖是本项目的硬约束。
"""
import json
import os
import re
import urllib.error
import urllib.request

from .chat_model import ChatModel, ChatResponse, ToolCall


def _proxy_opener(url: str):
    """尊重 HTTPS_PROXY / HTTP_PROXY；本机代理走 127.0.0.1:7890 时自动生效。"""
    https_proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    http_proxy = os.environ.get("HTTP_PROXY") or os.environ.get("http_proxy")
    proxy = https_proxy if url.startswith("https") else http_proxy
    if proxy:
        handler = urllib.request.ProxyHandler({"http": http_proxy or proxy, "https": https_proxy or proxy})
        return urllib.request.build_opener(handler)
    return urllib.request.build_opener()


class OpenAiChatModel(ChatModel):
    def __init__(self, base_url: str, api_key: str, model: str, endpoint: str = "/chat/completions"):
        self.base_url = re.sub(r"/+$", "", base_url or "")
        self.api_key = api_key or ""
        self.name = model or "unknown"
        self.endpoint = endpoint or "/chat/completions"

    # ---------------------------------------------------------------- 内部

    def _body(self, messages, tools, stream: bool) -> dict:
        body = {
            "model": self.name,
            "messages": [m.to_dict() if hasattr(m, "to_dict") else m for m in messages],
            "temperature": 0.7,
            "stream": stream,
        }
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        if stream:
            body["stream_options"] = {"include_usage": True}
        return body

    def _request(self, body: dict):
        req = urllib.request.Request(
            self.base_url + self.endpoint,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
                "Accept": "text/event-stream" if body.get("stream") else "application/json",
            },
            method="POST",
        )
        return _proxy_opener(self.base_url).open(req, timeout=120)

    # ---------------------------------------------------------------- 主入口

    def chat(self, messages, tools=None, on_delta=None) -> ChatResponse:
        stream = on_delta is not None
        body = self._body(messages, tools, stream)
        try:
            resp = self._request(body)
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", "replace")[:400]
            except Exception:
                pass
            raise RuntimeError(f"HTTP {e.code} {e.reason} {detail}") from e
        except urllib.error.URLError as e:
            raise RuntimeError(f"网络不可达：{e.reason}") from e

        if not stream:
            return self._parse_full(json.loads(resp.read().decode("utf-8")))
        return self._parse_stream(resp, on_delta)

    # ---------------------------------------------------------------- 解析

    def _parse_full(self, data: dict) -> ChatResponse:
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        calls = []
        for c in msg.get("tool_calls") or []:
            fn = c.get("function") or {}
            calls.append(
                ToolCall(
                    id=c.get("id") or f"call_{len(calls)}",
                    name=fn.get("name", ""),
                    arguments=_safe_json(fn.get("arguments")),
                )
            )
        usage = data.get("usage") or {}
        return ChatResponse(
            content=msg.get("content") or "",
            tool_calls=calls,
            usage={
                "prompt": usage.get("prompt_tokens", 0),
                "completion": usage.get("completion_tokens", 0),
                "total": usage.get("total_tokens", 0),
            },
        )

    def _parse_stream(self, resp, on_delta) -> ChatResponse:
        content_parts: list[str] = []
        # index -> {"id","name","arguments"}
        pending: dict[int, dict] = {}
        usage = {"prompt": 0, "completion": 0, "total": 0}

        for raw in resp:
            line = raw.decode("utf-8", "replace").strip()
            if not line or not line.startswith("data:"):
                continue
            chunk = line[5:].strip()
            if chunk == "[DONE]":
                break
            try:
                obj = json.loads(chunk)
            except Exception:
                continue

            if obj.get("usage"):
                u = obj["usage"]
                usage = {
                    "prompt": u.get("prompt_tokens", 0),
                    "completion": u.get("completion_tokens", 0),
                    "total": u.get("total_tokens", 0),
                }

            for choice in obj.get("choices") or []:
                delta = choice.get("delta") or {}
                text = delta.get("content")
                if text:
                    content_parts.append(text)
                    on_delta(text)
                for tc in delta.get("tool_calls") or []:
                    idx = tc.get("index", 0)
                    slot = pending.setdefault(idx, {"id": "", "name": "", "arguments": ""})
                    if tc.get("id"):
                        slot["id"] = tc["id"]
                    fn = tc.get("function") or {}
                    if fn.get("name"):
                        slot["name"] += fn["name"]
                    if fn.get("arguments"):
                        slot["arguments"] += fn["arguments"]

        calls = [
            ToolCall(
                id=slot["id"] or f"call_{idx}",
                name=slot["name"],
                arguments=_safe_json(slot["arguments"]),
            )
            for idx, slot in sorted(pending.items())
        ]
        return ChatResponse(content="".join(content_parts), tool_calls=calls, usage=usage)

    def test(self) -> tuple[bool, str]:
        """连通性自检：发一句最短的请求。"""
        try:
            r = self.chat([{"role": "user", "content": "hi"}])
            return True, (r.content or "(空回复)")[:80]
        except Exception as e:
            return False, str(e)[:200]


def _safe_json(raw) -> dict:
    """模型给的 arguments 是 JSON 字符串，偶尔会带代码围栏或截断。"""
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    s = str(raw).strip()
    s = re.sub(r"^```\w*\s*", "", s)
    s = re.sub(r"```\s*$", "", s).strip()
    try:
        v = json.loads(s)
        return v if isinstance(v, dict) else {"value": v}
    except Exception:
        return {}
