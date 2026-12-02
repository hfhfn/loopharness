"""SSE 通道 —— worker 线程 + 队列 + 心跳 + 收尾。

把这段从 Handler 里抽出来，聊天流和学习流共用一个实现：
  - HTTP 线程负责把事件写进 wfile
  - 业务（Agent Loop / ToyAgent 场景）跑在 worker 线程
  - 事件先进 queue，因此审批阻塞时 SSE 通道仍然活着
"""
import json
import queue
import threading
import traceback


class SSEChannel:
    """一条 SSE 响应通道。"""

    HEARTBEAT_SECONDS = 15

    def __init__(self, handler):
        self.handler = handler
        self.queue: queue.Queue = queue.Queue()

    # ---------------------------------------------------------------- 写帧

    def send_headers(self) -> None:
        handler = self.handler
        handler.send_response(200)
        handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
        handler.send_header("Cache-Control", "no-cache, no-transform")
        handler.send_header("Connection", "keep-alive")
        handler.send_header("X-Accel-Buffering", "no")
        handler.end_headers()
        # 注意：这里不能设 close_connection = True。
        # 一旦设了，socketserver 会在 handle_one_request 返回后立刻关 socket，
        # 而 worker 线程还在往 wfile 写 —— 客户端会拿到空响应或断连。

    def send_frame(self, event: str, data: dict) -> bool:
        body = json.dumps(data, ensure_ascii=False)
        try:
            self.handler.wfile.write(
                f"event: {event}\ndata: {body}\n\n".encode("utf-8")
            )
            self.handler.wfile.flush()
            return True
        except (BrokenPipeError, ConnectionResetError):
            return False

    def push_event(self, event) -> None:
        """供 chat(on_event=...) 使用。"""
        self.queue.put(event.to_sse())

    # ---------------------------------------------------------------- 主循环

    def run(self, worker) -> None:
        """启动 worker，并把事件泵到客户端。

        worker(channel) 的返回值会作为 ``event: done`` 的数据；
        抛异常时发送 ``type: error``，行为与旧实现一致。
        """

        def target():
            try:
                result = worker(self)
                if result is not None:
                    self.queue.put(("done", result))
            except Exception as exc:
                traceback.print_exc()
                self.queue.put(("done", {"type": "error", "message": str(exc)}))
            finally:
                self.queue.put(None)

        threading.Thread(target=target, daemon=True).start()

        while True:
            try:
                item = self.queue.get(timeout=self.HEARTBEAT_SECONDS)
            except queue.Empty:
                # 心跳：防止中间层掐断长连接（审批可能等 120s）
                try:
                    self.handler.wfile.write(b": ping\n\n")
                    self.handler.wfile.flush()
                except Exception:
                    break
                continue

            if item is None:
                break

            try:
                if isinstance(item, tuple):
                    event, payload = item
                    body = json.dumps(payload, ensure_ascii=False)
                    self.handler.wfile.write(
                        f"event: {event}\ndata: {body}\n\n".encode("utf-8")
                    )
                elif isinstance(item, bytes):
                    self.handler.wfile.write(item)
                else:
                    self.handler.wfile.write(str(item).encode("utf-8"))
                self.handler.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                break

        try:
            self.handler.wfile.write(b"event: close\ndata: {}\n\n")
            self.handler.wfile.flush()
        except Exception:
            pass

        # 全部事件写完之后才关连接。
        # HTTP/1.1 下没有 Content-Length 的流式响应，客户端只能靠 EOF 判断结束。
        self.handler.close_connection = True