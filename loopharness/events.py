"""事件模型 —— 前后端唯一契约。

Agent Loop 每走一步就产出一个 Event，服务端把它序列化成 SSE 帧推给浏览器，
浏览器按 type 分发到对应渲染器。前端不猜任何状态：看到什么画什么。

事件设计原则：
  1. 一个事件 = 一次可观测的状态变化（不是一段日志）；
  2. 事件自带足够的上下文，前端不需要再查接口拼装；
  3. 同一回合的事件按 seq 递增，可整体重放（历史回合回看靠这个）。
"""
from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class Event:
    """一条可观测事件。"""

    type: str
    data: dict = field(default_factory=dict)
    seq: int = 0

    def to_sse(self) -> str:
        """序列化成 SSE 帧：event: <type>\\ndata: <json>\\n\\n"""
        import json

        payload = dict(self.data)
        payload["type"] = self.type
        # 事件自身的序号用 evSeq，不能用 seq ——
        # turn.end 的 data 里已经有一个 seq（时序节点数组），会被覆盖成 int。
        payload["evSeq"] = self.seq
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        return f"event: {self.type}\ndata: {body}\n\n"


class Trace:
    """一回合的事件累积器。

    emit() 追加事件并（可选）实时回调；turn.end 时 seq 列表整体回传给前端，
    用于右侧 SEQUENCE 卡片一次性重绘与历史回合回看。
    """

    def __init__(self, on_event=None):
        self._events: list[Event] = []
        self._on_event = on_event
        self._seq = 0

    def emit(self, type_: str, **data) -> Event:
        self._seq += 1
        ev = Event(type=type_, data=data, seq=self._seq)
        self._events.append(ev)
        if self._on_event:
            self._on_event(ev)
        return ev

    @property
    def events(self) -> list[Event]:
        return self._events

    def seq_payload(self) -> list[dict]:
        """给 turn.end 用的完整事件序列。"""
        out = []
        for ev in self._events:
            item = dict(ev.data)
            item["type"] = ev.type
            item["evSeq"] = ev.seq
            out.append(item)
        return out

    def count(self, type_: str) -> int:
        return sum(1 for e in self._events if e.type == type_)

    def last(self, type_: str) -> dict | None:
        for e in reversed(self._events):
            if e.type == type_:
                return e.data
        return None
