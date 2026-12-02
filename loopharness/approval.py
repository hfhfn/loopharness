"""人工审批闸门 —— human-in-the-loop。

这是 Harness 里唯一会「停下来等人」的地方。三个设计要点：

1. **阻塞但不死锁**：Agent Loop 跑在请求线程里，approve() 阻塞在
   一个 threading.Event 上；HTTP 线程收到 POST /api/approve 后 set()。
   两者通过 callId 配对，不共享锁。

2. **超时默认拒绝**：120 秒无决策 → 自动 deny。安全默认值必须是
   「不做」，而不是「做」。前端有倒计时环，用户看得见。

3. **trust 语义**：用户点「运行本次对话所有执行」后，本会话同类工具
   后续免审。这是体验与安全的折中 —— 用户在明确知情后授权。

实现为每个 callId 一个 slot，支持同一回合多个工具并行等待审批。
"""
import threading
import time


class ApprovalRequest:
    __slots__ = ("call_id", "name", "command", "reason", "timeout_ms",
                 "created_at", "event", "decision")

    def __init__(self, call_id: str, name: str, command: str, reason: str, timeout_ms: int):
        self.call_id = call_id
        self.name = name
        self.command = command
        self.reason = reason
        self.timeout_ms = timeout_ms
        self.created_at = time.time()
        self.event = threading.Event()
        self.decision: str | None = None   # allow | trust | deny

    def to_dict(self) -> dict:
        return {
            "callId": self.call_id,
            "name": self.name,
            "command": self.command,
            "reason": self.reason,
            "timeoutMs": self.timeout_ms,
            "elapsedMs": int((time.time() - self.created_at) * 1000),
        }


class ApprovalGate:
    """审批闸门。一个会话一个实例。"""

    DEFAULT_TIMEOUT_MS = 120_000

    def __init__(self):
        self._pending: dict[str, ApprovalRequest] = {}
        self._lock = threading.RLock()
        #: trust 后的免审范围：{"run_command"} 表示本会话该类工具直接放行
        self._trusted: set[str] = set()

    # ---------------------------------------------------------------- 请求

    def request(self, call_id: str, name: str, command: str, reason: str,
                timeout_ms: int | None = None) -> str:
        """发起审批并阻塞等待。返回 allow / trust / deny。"""
        # 已 trust 的工具直接放行
        with self._lock:
            if name in self._trusted:
                return "trust"

        req = ApprovalRequest(
            call_id, name, command, reason, timeout_ms or self.DEFAULT_TIMEOUT_MS
        )
        with self._lock:
            self._pending[call_id] = req

        try:
            got = req.event.wait(req.timeout_ms / 1000.0)
        finally:
            with self._lock:
                self._pending.pop(call_id, None)

        if not got:
            return "deny"      # 超时 → 安全默认值
        return req.decision or "deny"

    # ---------------------------------------------------------------- 决策

    def decide(self, call_id: str, decision: str) -> bool:
        """HTTP 侧调用：提交审批决策。"""
        with self._lock:
            req = self._pending.get(call_id)
            if not req:
                return False
            if decision == "trust":
                self._trusted.add(req.name)
            req.decision = "allow" if decision == "trust" else decision
            req.event.set()
            return True

    def cancel_all(self) -> None:
        """会话终止时，把所有等待中的审批置为拒绝，避免线程挂死。"""
        with self._lock:
            for req in self._pending.values():
                req.decision = "deny"
                req.event.set()
            self._pending.clear()

    def pending(self) -> list[dict]:
        with self._lock:
            return [r.to_dict() for r in self._pending.values()]

    def is_trusted(self, name: str) -> bool:
        with self._lock:
            return name in self._trusted

    def reset_trust(self) -> None:
        with self._lock:
            self._trusted.clear()
