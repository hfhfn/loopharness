"""跨轮记忆与待办 —— 进程内状态，随会话存活。

记忆是「模型可通过工具读写的结构化事实」，历史是「对话流水」。
两者解决的问题不同，不能互相替代：压缩会把历史压掉，但记忆不会。
"""
import threading


class Memory:
    def __init__(self):
        self._kv: dict[str, str] = {}
        self._lock = threading.RLock()

    def set(self, key: str, value: str) -> None:
        with self._lock:
            self._kv[key] = value

    def get(self, key: str) -> str | None:
        with self._lock:
            return self._kv.get(key)

    def delete(self, key: str) -> None:
        with self._lock:
            self._kv.pop(key, None)

    def all(self) -> dict:
        with self._lock:
            return dict(self._kv)

    def clear(self) -> None:
        with self._lock:
            self._kv.clear()

    def __len__(self) -> int:
        return len(self._kv)

    def to_dict(self) -> dict:
        return self.all()

    def load(self, data: dict) -> None:
        with self._lock:
            self._kv = dict(data or {})


class Todos:
    def __init__(self):
        self._items: list[dict] = []
        self._next = 1
        self._lock = threading.RLock()

    def add(self, text: str) -> dict:
        with self._lock:
            item = {"id": self._next, "text": text, "done": False}
            self._next += 1
            self._items.append(item)
            return item

    def done(self, tid: int) -> bool:
        with self._lock:
            for it in self._items:
                if it["id"] == tid:
                    it["done"] = True
                    return True
            return False

    def all(self) -> list[dict]:
        with self._lock:
            return list(self._items)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
            self._next = 1

    def to_dict(self) -> list:
        return self.all()

    def load(self, data: list) -> None:
        with self._lock:
            self._items = list(data or [])
            self._next = max([i.get("id", 0) for i in self._items] + [0]) + 1
