"""会话存储。

默认落盘到 ~/.loopharness/data/sessions.json，进程重启后历史仍在。
从旧名 ToyHarness 升级时，如果 ~/.loopharness 还不存在，会把
~/.toyharness 复制过来，避免历史会话丢失。
结构故意保持扁平：{id, title, createdAt, turns[]}，
一个 turn 就是一次完整的 chat() 往返，含 input / events / answer / 统计。
"""
import json
import os
import shutil
import threading
import time
import uuid
from pathlib import Path


def data_dir() -> Path:
    """数据目录：LOOPHARNESS_HOME > TOYHARNESS_HOME（兼容）> ~/.loopharness。"""
    env = os.environ.get("LOOPHARNESS_HOME") or os.environ.get("TOYHARNESS_HOME")
    if env:
        directory = Path(env)
    else:
        new_dir = Path.home() / ".loopharness"
        old_dir = Path.home() / ".toyharness"
        # 一次性迁移：复制而不是移动，旧目录保留，出问题可回退
        if not new_dir.exists() and old_dir.exists():
            try:
                shutil.copytree(old_dir, new_dir)
            except Exception:
                pass
        directory = new_dir if (new_dir.exists() or not old_dir.exists()) else old_dir

    directory.mkdir(parents=True, exist_ok=True)
    return directory


class SessionStore:
    def __init__(self, path: Path | None = None):
        self.path = path or (data_dir() / "sessions.json")
        self._lock = threading.RLock()
        self._sessions: dict[str, dict] = {}
        self._load()

    # ---------------------------------------------------------------- 持久化

    def _load(self):
        try:
            raw = self.path.read_text(encoding="utf-8")
            data = json.loads(raw)
            if isinstance(data, list):
                for s in data:
                    if isinstance(s, dict) and s.get("id"):
                        self._sessions[s["id"]] = s
        except FileNotFoundError:
            pass
        except Exception:
            # 文件损坏不阻塞启动：备份后从空开始
            try:
                self.path.rename(self.path.with_suffix(".corrupt"))
            except Exception:
                pass

    def _flush(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(list(self._sessions.values()), ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
        tmp.replace(self.path)

    # ---------------------------------------------------------------- CRUD

    def create(self, title: str = "新对话") -> dict:
        with self._lock:
            sid = uuid.uuid4().hex[:12]
            s = {
                "id": sid,
                "title": title[:40] or "新对话",
                "createdAt": int(time.time() * 1000),
                "turns": [],
            }
            self._sessions[sid] = s
            self._flush()
            return s

    def get(self, sid: str) -> dict | None:
        with self._lock:
            return self._sessions.get(sid)

    def list(self, limit: int = 30) -> list[dict]:
        """按创建时间倒序，只回摘要（不含 turns 明细）。"""
        with self._lock:
            rows = sorted(
                self._sessions.values(), key=lambda s: s.get("createdAt", 0), reverse=True
            )
        return [
            {
                "id": s["id"],
                "title": s.get("title", ""),
                "createdAt": s.get("createdAt", 0),
                "turnCount": len(s.get("turns", [])),
            }
            for s in rows[:limit]
        ]

    def count(self) -> int:
        with self._lock:
            return len(self._sessions)

    def append_turn(self, sid: str, turn: dict) -> dict | None:
        with self._lock:
            s = self._sessions.get(sid)
            if not s:
                return None
            s.setdefault("turns", []).append(turn)
            # 首条用户输入自动成为标题
            if s.get("title") in ("", "新对话") and turn.get("input"):
                s["title"] = turn["input"].strip()[:40]
            self._flush()
            return s

    def delete(self, sid: str) -> bool:
        with self._lock:
            if sid in self._sessions:
                del self._sessions[sid]
                self._flush()
                return True
            return False

    def ensure(self, sid: str) -> dict:
        """取会话，不存在则建一个带指定 id 的（前端刷新后接着用）。"""
        with self._lock:
            s = self._sessions.get(sid)
            if s:
                return s
            s = {"id": sid, "title": "新对话", "createdAt": int(time.time() * 1000), "turns": []}
            self._sessions[sid] = s
            self._flush()
            return s
