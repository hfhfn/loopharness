# 从 ToyHarness 到 LoopHarness：命名、布局与 LangGraph 1.x 迁移

> 结论先行：**现有布局对教学项目是合格的，但几个模块已经过载；值得优化，且应该增量做。**
> 本次改造分三步：**重命名 → 拆分过载模块 → 新增同契约的 LangGraph 1.x 引擎**。
> 前端、SSE 事件契约、13 个工具、审批接口全部复用。

---

## 1. 命名：ToyHarness → LoopHarness

`ToyHarness` 的 “Toy” 暗示玩具，和这个工程“认真拆解 Agent 运行机制”的定位不匹配。
`Harness` 是准确的架构术语（模型 + 工具 + 循环的承载结构），`Loop` 才是真正的核心机制。
因此改名为 **LoopHarness**（Python 包 `loopharness`）。

- 配置/数据目录：`~/.loopharness`；首次升级会把 `~/.toyharness` 复制过来，旧目录保留。
- 环境变量：`LOOPHARNESS_HOME` / `LOOPHARNESS_ENGINE`；仍兼容旧的 `TOYHARNESS_*`。
- 备选名：AgentLens（更品牌化，但 GitHub/PyPI 重名多）、AgentAnatomy（PyPI 可用，但偏长）。

---

## 2. 改造前：哪些模块需要优化

| 模块 | 行数 | 问题 | 本次处理 |
|---|---:|---|---|
| `server.py` | 586 | 路由、App 状态、配置、SSE、静态托管、学习模式端点混在一个文件 | ✅ 拆成 `server/`：`app` / `routes` / `sse` / `static` / `config` / `runner` |
| `learning/bridge.py` | 558 | 路径挂载、trace 映射、上下文拆账、压缩元数据、`LearnSession` 混在一起 | ✅ 拆成 `paths` / `mapping` / `context` / `session`，`bridge.py` 保留兼容 |
| `harness.py` | 428 | 系统提示词、工具上下文 DTO、编排、循环、工具调用、事件 note 混在一起 | ✅ 抽 `prompting.py` / `session_context.py` / `constants.py`；本体迁到 `engines/native.py` |
| `tools/misc.py` | 158 | `get_time` / `get_weather` / `web_fetch` 混装，名字太泛 | ✅ 拆 `time_tool.py` / `web_tools.py` |
| `tools/agentic.py` | 127 | `memory` / `todo` / `ask_user` / `subagent` 混装，名字太泛 | ✅ 一工具一文件 |
| `tokens.py` + `compaction.py` | 94 + 113 | 都属于上下文管理，却散在根目录 | 暂留根目录：名字已清晰、行数小，分包收益有限 |
| `guardrails.py` + `approval.py` | 85 + 115 | 都属于安全边界 | 暂留根目录：同上 |
| `sessions.py` | 124 | 持久化关注点 | 暂留根目录 |
| `events.py` | 77 | 前后端契约 / 可观测性 | 暂留根目录 |
| `tests/` | — | 平铺、脚本式、无统一 runner | 保留零依赖脚本；✅ 新增 `langgraph_smoke.py` |

命名上，`Harness`、`SessionContext`、`ApprovalGate`、`ToolStrategy` 这些名字是准确的，不建议改。
真正该改的是 `misc` / `agentic` 这类“什么都装”的模块名。

### 改造后的结构

```
loopharness/
├── constants.py              # 共享预算常量
├── prompting.py              # 系统提示词组装
├── session_context.py        # 工具执行上下文 DTO
├── events.py                 # 事件契约
├── guardrails.py             # 三层护栏
├── approval.py               # 审批闸门
├── compaction.py             # 上下文压缩
├── tokens.py                 # token 估算与拆账
├── memory.py                 # 记忆 + 待办
├── sessions.py               # 会话落盘
├── engines/                  # ★ 双引擎
│   ├── native.py             #   原生引擎：五阶段 + Agent Loop（零依赖）
│   └── langgraph/            #   LangGraph 1.x 引擎
│       ├── engine.py         #     引擎门面：chat / state / reset / close
│       ├── graph.py          #     StateGraph 装配
│       ├── state.py          #     AgentState
│       ├── context.py        #     RunContext（依赖注入）
│       ├── routing.py        #     条件边（纯路由）
│       ├── models.py         #     ChatOpenAI / Mock 适配
│       ├── messages.py       #     消息转换 + 拆账
│       └── nodes/            #     一节点一文件
├── server/                   # ★ HTTP 接入层
│   ├── app.py                #   进程级状态
│   ├── config.py             #   配置 + 原生模型工厂
│   ├── routes.py             #   REST 路由
│   ├── runner.py             #   启动与 banner
│   ├── sse.py                #   SSE 通道（queue + 心跳）
│   └── static.py             #   静态托管
├── tools/                    # ★ 一能力一文件
│   ├── base.py / fs.py / shell.py / calc.py
│   ├── time_tool.py / web_tools.py
│   └── memory_tool.py / todo_tool.py / ask_user_tool.py / subagent_tool.py
├── learning/                 # ★ 学习模式
│   ├── scenarios.py / articles.py
│   ├── paths.py / mapping.py / context.py / session.py
│   └── bridge.py             #   兼容入口
└── web/
```

---

## 2. LangGraph 图长什么样

```mermaid
flowchart TD
    S([START]) --> G[guard_input]
    G -- blocked --> E([END])
    G --> P[prepare]
    P --> M[model]
    M -- 有 tool_calls --> T[tools]
    T --> M
    M -- 最终文本 --> O[output_guard]
    O --> C[commit]
    C --> K[compaction]
    K --> E
```

对应原生 `Harness.chat()` 的五阶段：

| 原生 | LangGraph 节点 |
|---|---|
| 1. checkpoint 输入守卫 | `guard_input` |
| 2. 组装上下文 | `prepare` |
| 3. `_run_loop()` + `_invoke_tool()` | `model` ↔ `tools` 回边 |
| 4. 输出守卫 | `output_guard` |
| 5. 回写历史 + 压缩 | `commit` → `compaction` |

`model → tools → model` 这条回边就是 README 里那个 `while True`：
区别只是循环从命令式代码变成了图上的边。

---

## 3. 关键设计决策

### 3.1 外部契约不变，引擎可切换

`GraphSession` 刻意实现了与原生 `Harness` 相同的接口：

```python
chat(message, on_event) -> {answer, tokens, ms, loopCount, seq, context, compaction}
session_id / memory / gate / state() / reset() / close()
```

因此 `server/routes.py` + `server/sse.py` 的 SSE、`/api/approve`、会话落盘、前端三栏渲染都不需要改。
启动时选择引擎：

```bash
python run.py --engine langgraph
# 或
LOOPHARNESS_ENGINE=langgraph python run.py
```

原生引擎仍是默认值，仍保持零第三方依赖。

### 3.2 `history` 与 `working` 分开

没有直接用 `MessagesState` / `add_messages`，而是：

- `history`：已完成回合的 `user` / `assistant`，压缩只作用于它；
- `working`：本回合的 `user` / `assistant(tool_calls)` / `ToolMessage`。

原因有两个：

1. 原生压缩口径是“历史 > 16 条”，只数 user + assistant；如果把工具中间态也塞进
   `history`，压缩会提前触发，语义就变了；
2. 工具调用中间态不需要永久堆积在检查点里，回合结束清空 `working` 即可。

### 3.3 审批：`interrupt()` 而不是线程阻塞

原生用 `threading.Event` 阻塞 Agent Loop；LangGraph 版本用：

```python
decision = interrupt({"callId": ..., "name": ..., "command": ..., "reason": ...})
```

图暂停，`InMemorySaver` 保存检查点，引擎把 `approval.req` 推给前端；
用户决策后，引擎用 `Command(resume=decision)` 恢复图，`interrupt()` 返回决策值。

**为了不重写前端**，`GraphSession` 在引擎层做了一个桥接：
SSE worker 线程看到 `__interrupt__` 后，调用原生 `ApprovalGate.request()` 等待
`/api/approve`，拿到决策再 resume 图。对浏览器来说，仍然是“一条 SSE 连接 +
一个审批卡”，协议完全没变。

### 3.4 先收集审批，再执行工具

`interrupt()` 恢复时，节点会**从头重跑**。如果一边审批一边执行工具，
已经执行过的工具会在恢复后被重复执行。所以 `tools` 节点分两阶段：

1. 对所有 `tool_calls` 做纯检查，需要审批的逐个 `interrupt()`；
2. 所有审批收集完毕后，才真正执行工具、发事件、回填 `ToolMessage`。

### 3.5 工具与 Mock 模型零重写

- 13 个 `ToolStrategy` 原样复用：`toolbox.schemas()` 直接喂给 `ChatOpenAI.bind_tools()`，
  执行仍然走 `tool.run(args, SessionContext(...))`，路径沙箱、白名单、审批升级都不变。
- `MockChatModel` 用一层很薄的 `MockChatModelAdapter(BaseChatModel)` 适配：
  26 套剧本、原生 `tool_calls`、压缩摘要全部复用。

### 3.6 检查点

默认 `InMemorySaver`，每个会话一个 `thread_id`。`SessionStore` 仍然负责把回合
落盘到 `~/.loopharness/data/sessions.json`；进程重启后，`GraphSession.restore()`
会把已落盘的对话重新注入图状态。

需要“进程重启后连图中间态也恢复”时，可换 `SqliteSaver`：

```bash
pip install langgraph-checkpoint-sqlite
```

```python
from langgraph.checkpoint.sqlite import SqliteSaver
GraphSession(..., checkpointer=SqliteSaver.from_conn_string("loopharness.sqlite"))
```

### 3.7 模型热替换

模型放在 `RunContext` 里，而不是编进图：

```python
GraphSession.chat() -> RunContext(model=self.model, ...)
```

所以 `App.set_config()` 里原来的 `h.model = new_model` 对 LangGraph 引擎同样生效，
不需要重建图或重启服务。

---

## 4. 运行与测试

```bash
# 原生引擎（默认，零依赖）
python run.py

# LangGraph 1.x 引擎
pip install -r requirements-langgraph.txt
python run.py --engine langgraph
```

测试：

```bash
# 原生引擎回归
python tests/smoke.py

# LangGraph 引擎：工具循环 / 审批 / 守卫 / 记忆 / 压缩 / reset
python tests/langgraph_smoke.py
```

本次验证环境：

| 包 | 版本 |
|---|---|
| Python | 3.12.12 |
| `langgraph` | 1.0.7 |
| `langchain` | 1.2.7 |
| `langchain-core` | 1.2.14 |
| `langchain-openai` | 1.1.10 |

依赖声明写成 `>=1.0,<2`，兼容 1.x 小版本。

---

## 5. 已知差异与后续步骤

| 项 | 说明 |
|---|---|
| 学习模式 | 仍走原生 `learning/session.py`；若要统一，可把 `LearnSession` 做成一个旁路图 |
| 步数上限 | 原生按“工具轮数”计，LangGraph 版本按“模型调用次数”计（`MAX_STEPS = 8`） |
| 多工具审批 | 顺序逐个中断/恢复；一次 resume 处理一个 `interrupt()`（LangGraph 1.0 语义） |
| 流式 | Mock 是模型返回后按 8 字切块；`ChatOpenAI` 接真模型时是逐 token 流式 |
| 检查点 | 默认内存态；持久化需换 `SqliteSaver` |
| 布局拆分 | ✅ 已完成：`server/`、`tools/`、`learning/`、`engines/` |

### 建议的下一步

1. 给 `tests/` 加 `pytest` 配置，保留现有零依赖脚本作为 e2e 入口；
2. 可选：把 `guardrails` / `approval` 收进 `safety/`，`tokens` / `compaction` 收进 `context/`；
3. 可选：把 LangGraph 设为默认引擎（目前默认 `native`，保留零依赖路径）；
4. 可选：把学习模式也做成一个 LangGraph 旁路图，彻底统一两套运行方式；
5. **完整流式恢复**：SSE `id` / 服务端回放 / 客户端退避 / 幂等 / pending approval 恢复，详见 [roadmap.md](roadmap.md)。