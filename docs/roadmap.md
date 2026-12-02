# Roadmap / 后续优化

> 这里记录尚未实现、但已经想清楚的工程改进。当前版本的边界写在这里，避免只留在聊天记录或外部笔记中。

---

## 完整流式恢复（Full streaming recovery）

**状态：待实现（2026-12-02 记录）**

### 现状

断线/刷新后，项目只能靠会话历史恢复**已经完成的回合**：

- `web/js/app.js` 的 `loadSession()` 渲染已落盘的 `answer` / `seq` / `context` / `compaction`。
- `server/routes.py` 的 `_chat_stream` worker 在 `harness.chat()` 结束后才 `append_turn()`。

因此以下场景没有恢复能力：

- 进行中的回合（刷新后看不到，直到完成）
- 断线期间错过的实时事件
- 等待审批时刷新/断线（审批卡丢失，120s 后自动拒绝）
- 服务进程崩溃时的进行中回合

当前 `Event.to_sse()` 只输出 `event` / `data`，没有 SSE `id:`；`web/js/api.js` 用 `fetch + ReadableStream`，不是 `EventSource`，不会自动重连，也不会自动带 `Last-Event-ID`；`ApprovalGate.pending()` 存在，但没有通过 HTTP 暴露。

### 目标

让 SSE 流在断线后可以**从最后一条事件续传**，并让刷新后的页面恢复进行中回合和待审批状态。

### 需要一起做的改动（缺一不可）

1. **事件 id**
   - `loopharness/events.py` 的 `Event.to_sse()` 输出 `id: <evSeq>`。
   - 保留 JSON 里的 `type` / `evSeq`，兼容现有前端。

2. **服务端回放**
   - 每个 run 保留事件缓冲（`Trace` 已有内存事件列表），或持久化事件日志。
   - 提供 `after=<evSeq>` 或 `Last-Event-ID` 的回放入口。
   - 需要限制缓冲的保留时间/大小，避免长会话无限增长。

3. **客户端续传**
   - `web/js/api.js` 的 `streamPost` 增加指数退避 + 续传。
   - fetch 版 SSE 不会自动带 `Last-Event-ID`，需要显式传 `after` 或 header。
   - 恢复后只渲染 missed events，避免重复。

4. **幂等**
   - 前端每次发送生成 `clientTurnId`。
   - 服务端按 `(sessionId, clientTurnId)` 去重：重复请求返回已有 turn/结果，不重复执行工具。
   - 没有幂等就不要对 `POST /api/chat/stream` 做盲目退避重试。

5. **待审批 / running 状态**
   - `Harness.state()` 或新接口暴露 `gate.pending()`。
   - 页面加载时如果发现 pending approval，重新渲染审批卡。
   - 暴露会话 running 状态（或写一条 `status: running` 的占位 turn），避免刷新后误以为空闲而并发发消息。

6. **崩溃级恢复（可选）**
   - 如果要扛服务进程崩溃，需要 run 注册表 + 事件/检查点持久化。
   - 单加 SSE `id` 不够；内存缓冲在进程退出后就没了。

### 优先级

1. 先做 **5**（pending approval + running 状态）：成本低，直接修掉最痛的“刷新后审批卡丢失”。
2. 再做 **1-4**：事件 id、服务端回放、客户端退避、幂等，四件一起上。
3. 最后做 **6**：只有需要生产级/多用户/崩溃恢复时才值得。

### 验收标准（建议）

- 模拟断线：发送一条会调用工具的消息，在 `tool.start` 后断开，重连后能从 `tool.start` 之后继续收到事件，不重复。
- 审批中断：在 `approval.req` 后刷新页面，能重新看到审批卡并提交决策。
- 重试幂等：用同一个 `clientTurnId` 重发两次，只产生一个 turn、工具只执行一次。
- 刷新进行中：页面能显示“本回合仍在执行”，完成后自动/手动恢复。
- 现有回归：`tests/acceptance.py` 25/25、`tests/learn_acceptance.py` 27/27、`tests/langgraph_smoke.py` 全绿。

### 相关文件

- `loopharness/events.py`
- `loopharness/server/sse.py`
- `loopharness/server/routes.py`
- `loopharness/web/js/api.js`
- `loopharness/web/js/app.js`
- `loopharness/approval.py`
- `loopharness/sessions.py`

---

## 其他候选优化

- 给 `tests/` 加 pytest 配置，保留现有零依赖脚本作为 e2e 入口。
- 可选：把 `guardrails` / `approval` 收进 `safety/`，`tokens` / `compaction` 收进 `context/`。
- 可选：把 LangGraph 设为默认引擎（目前默认 `native`，保留零依赖路径）。
- 可选：把学习模式也做成一个 LangGraph 旁路图，彻底统一两套运行方式。