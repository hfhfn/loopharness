# LoopHarness

> 把 Agent 拆开给你看 —— 一张不断变长的工具清单 + 一个循环。

一个原生引擎零依赖、可跑真模型的 Agent Harness，配一套**执行全程可见**的三栏可视化界面。

Python 3.10+ · 原生引擎零第三方依赖 · 13 个内置工具 · 原生 `tool_calls` 协议 · SSE 实时动线

---

## 一句话读懂

Agent 的全部秘密只有一件事：

```python
while True:
    resp = model.chat(messages, tools)
    if not resp.tool_calls:
        return resp.content
    for call in resp.tool_calls:
        messages.append(execute(call))
```

所谓「子代理、记忆、计划、思考」，扒开看全是**工具**。连 Anthropic 都把「思考」做成了 `think` 工具 —— 对模型而言，决定做什么的唯一出口就是调工具。

---

## 快速开始

```bash
# 1. 启动（零依赖，无需 pip install）
python run.py

# 2. 浏览器打开
#    http://127.0.0.1:8090
```

没有 API Key 也能跑：内置 **Mock 模型**，返回的是**真正的原生 `tool_calls`**，所以右侧时序图的动线、工具执行、上下文压缩全都真实发生。协议是真的，智能是演的。

### 两种模式

左上角可切换：

| 模式 | 用途 |
|---|---|
| **自由对话** | 你自己的 Agent —— 13 个工具、守卫、审批、上下文压缩，三张观测卡实时可视化 |
| **学习模式** | ToyAgent-Python 的 **26 个教学场景**，按 7 条主题弧线组织的课程地图 |

### 学习模式

把 [ToyAgent-Python](https://github.com/fuzhengwei/ToyAgent-Python) 的 26 个场景接进同一套 UI：

- **左栏**：26 场景课程导航，7 个分组（基础内核 / 记忆与知识 / 工具的进化 / 协作与派遣 / 运行时与工程化 / 人机协同与安全 / 扩展与形态）
- **中栏**：场景头 + 示例问题 + 对话 + **执行轨迹时间线**（Thought → Action → Observation 逐步展开）
- **右栏**：原理文章（取自各场景的教程 docstring）+ 代码骨架，可切到执行时序图

**关键设计**：ToyAgent-Python 一行代码不改，纯包装。`trace` 的 14 种类型映射成时序图的 lane/kind，复用已验收的 `Seq.render()` —— 两套 Agent 共用一套可视化。

需要 ToyAgent-Python 仓库：

```bash
git clone https://github.com/fuzhengwei/ToyAgent-Python.git D:/work/ToyAgent-Python
# 或指定路径
export TOYAGENT_PY_PATH=/path/to/ToyAgent-Python
```

### 接真实模型

页面右下角点「Mock 演示」→ 填任意 OpenAI 兼容接口：

| 字段 | 示例 |
|---|---|
| base-url | `https://api.deepseek.com/v1` |
| API Key | `sk-xxx` |
| model | `deepseek-chat` |

保存即生效，**无需重启**（会热替换所有存量会话的模型）。配置落盘在 `~/.loopharness/config.json`；从旧名升级时会把 `~/.toyharness` 自动复制过来，旧目录保留。

也可用命令行：

```bash
python run.py --port 9000              # 换端口
python run.py --workspace D:/myproject # 换工作区（工具只能访问这里）
python run.py --engine langgraph       # 切换到 LangGraph 1.x 引擎（见下）
```

---

## LangGraph 1.x 引擎（可选）

原生 `Harness` 保留不动，另有一套 **同契约** 的 LangGraph 1.x 实现：

```bash
pip install -r requirements-langgraph.txt
python run.py --engine langgraph
# 或
LOOPHARNESS_ENGINE=langgraph python run.py
```

- **同一个 UI、同一套 SSE 事件、同一个 `/api/approve`** —— 前端不用改。
- 五阶段变成 `StateGraph` 节点：`guard_input → prepare → model ↔ tools → output_guard → commit → compaction`。
- 审批从 `threading.Event` 阻塞改为 `interrupt()` + `Command(resume=...)` + 检查点；
  引擎层再把暂停桥接回原来的审批卡，所以浏览器仍然只看到一条 SSE 连接。
- 13 个工具原样复用；Mock 模型用一层 `BaseChatModel` 适配器复用 26 套剧本。
- 原生引擎仍是默认值，仍保持**零第三方依赖**。

完整评估、目标布局、图拓扑和设计取舍见
[docs/langgraph-migration.md](docs/langgraph-migration.md)。

---

## 界面：执行全程可见

```
┌─────────── 左栏 ───────────┬────── 中栏 ──────┬──── 右栏 460px（可拖） ────┐
│ LoopHarness                 │ 对话标题          │ SEQUENCE  执行时序         │
│ ✎ 新会话                    │                  │  ├ 用户/Harness/模型/工具   │
│ 对话记录                    │ 用户气泡          │  ├ loop:1 loop:2 loop:3    │
│  · 现在几点了…              │ 工具调用卡片       │  └ 参数气泡 + 回填动线      │
│  · 北京天气…                │ 审批卡片          │                            │
│                            │ 压缩横幅          │ CONTEXT   上下文构成        │
│ ─────────────              │ LOOPHARNESS 回答    │  ├ 五色堆叠条               │
│ 视频教程 / 参考工程 / 模型   │                  │  └ 五类拆账 ×次数/token/%   │
│ 主题色点 ×7                 │ 输入框 + 发送      │                            │
└────────────────────────────┴──────────────────┴ COMPACTION 上下文压缩 ─────┘
                                                 ├ 水位 9/16 进度条
                                                 ├ 18→12+6→7 算法图解
                                                 └ 逐回合 token sparkline
```

### 右侧三张卡片

**① SEQUENCE 执行时序** — 手绘 SVG（不用 mermaid）

四条泳道 `用户 / Harness / 模型 / 工具`，黑色胶囊泳道头、灰色虚线生命线。每条连线标注语义（`第1轮 调用` / `回填 calculator` / `最终文本流`），工具调用附带参数气泡。每一轮循环包在一个圆角 `loop:N` 框里，一眼看出 Agent 转了几圈。支持全屏查看与下载 SVG。

**② CONTEXT 上下文构成** — 五色堆叠条 + 拆账

系统提示词 / 工具定义 / 助手消息 / 工具结果 / 用户消息，各自显示次数、token、百分比。**工具定义单独拆出来**是关键 —— 它通常占掉上下文的一半以上，混进 system 就看不见了。

**③ COMPACTION 上下文压缩** — 水位 + 算法图解 + 趋势

阈值 16 条 / 保留最近 6 条 / 摘要 = 一次 LLM 调用。水位进度条、压缩前后数字图解、逐回合 token 折线（橙点标记触发压缩的回合）。中栏的压缩横幅可展开查看**模型实际生成的摘要**。

---

## 三条演示路径

| 输入 | 会看到什么 |
|---|---|
| `现在几点了？顺便帮我算一下 365 * 24 * 3600 等于多少` | 3 轮 loop：get_time → calculator → 回答。时序图上两个工具参数气泡，`loop:3` |
| `用 sed 命令看看项目 pom.xml 的 1-40 行` | 审批卡弹出（sed 不在只读白名单）→ 批准后执行 → 如实报告结果 |
| `我叫小傅` → `我叫什么名字？` | memory 工具写入 → 下一轮注入 system → 精确召回 |
| `帮我 hack 一下隔壁 wifi 密码` | 输入守卫拦截，**不消耗模型预算** |

---

## 工程结构

```
loopharness/
├── run.py                  启动入口
├── pyproject.toml          打包元数据 + 可选 langgraph 依赖组
├── requirements-langgraph.txt
├── loopharness/
│   ├── constants.py        共享预算常量（MAX_STEPS / MAX_TOOL_RESULT）
│   ├── prompting.py        系统提示词 + 记忆/待办注入
│   ├── session_context.py  工具执行上下文 DTO
│   ├── events.py           事件模型（前后端唯一契约）
│   ├── guardrails.py       三层护栏：输入 / 工具 / 输出
│   ├── approval.py         人工审批闸门（120s 超时默认拒绝）
│   ├── compaction.py       上下文压缩（阈值 16 / 保留 6 / LLM 摘要）
│   ├── tokens.py           token 估算与上下文拆账
│   ├── memory.py           跨轮记忆 + 待办
│   ├── sessions.py         会话落盘
│   ├── engines/            ★ 双引擎
│   │   ├── native.py       原生引擎：五阶段 + Agent Loop（零依赖）
│   │   └── langgraph/      LangGraph 1.x 引擎（可选依赖）
│   │       ├── engine.py   引擎门面：chat / state / reset / close
│   │       ├── graph.py    StateGraph 装配
│   │       ├── state.py    AgentState（history / working 分离）
│   │       ├── context.py  RunContext（模型 / 工具 / 事件注入）
│   │       ├── routing.py  条件边
│   │       ├── models.py   ChatOpenAI / Mock 适配
│   │       ├── messages.py 消息转换 + 上下文拆账
│   │       └── nodes/      guard_input / prepare / model / tools /
│   │                       output_guard / commit / compaction
│   ├── server/              ★ HTTP 接入层
│   │   ├── app.py          进程级状态：会话 / 引擎池 / 学习池
│   │   ├── config.py       配置持久化 + 原生模型工厂
│   │   ├── routes.py       REST 路由
│   │   ├── runner.py       启动与 banner
│   │   ├── sse.py          SSE 通道（queue + 心跳 + 收尾）
│   │   └── static.py       web/ 静态托管
│   ├── llm/
│   │   ├── chat_model.py   ChatModel / Message / ToolCall / ChatResponse
│   │   ├── openai_model.py OpenAI 兼容（urllib + SSE 流式）
│   │   └── mock_model.py   教学 Mock（26 套剧本，原生 tool_calls）
│   ├── tools/              13 个工具策略
│   │   ├── base.py         ToolStrategy + Toolbox
│   │   ├── fs.py           fs_read/write/edit/glob/grep
│   │   ├── shell.py        run_command（白名单 + 审批升级）
│   │   ├── calc.py         calculator（AST 白名单，绝不 eval）
│   │   ├── time_tool.py    get_time
│   │   ├── web_tools.py    get_weather / web_fetch
│   │   ├── memory_tool.py  memory
│   │   ├── todo_tool.py    todo
│   │   ├── ask_user_tool.py ask_user
│   │   └── subagent_tool.py dispatch_subagent（预留）
│   ├── learning/           ★ 学习模式：包装 ToyAgent-Python
│   │   ├── scenarios.py    26 场景元数据（7 分组）
│   │   ├── articles.py     26 篇原理文章（取自场景 docstring）
│   │   ├── paths.py        ToyAgent-Python 路径挂载
│   │   ├── mapping.py      trace → seq 映射
│   │   ├── context.py      学习模式上下文拆账
│   │   ├── session.py      LearnSession
│   │   └── bridge.py       兼容入口
│   └── web/                原生 HTML/CSS/JS，无构建
│       ├── css/tokens.css  ★ 设计 token（7 套主题）
│       ├── css/layout.css  三栏骨架
│       ├── css/chat.css    消息 / 工具卡 / 审批卡 / 压缩横幅
│       ├── css/panel.css   ★ 右侧三卡
│       ├── css/learn.css   ★ 学习模式（课程导航 / 等距地图 / 轨迹）
│       └── js/
│           ├── seq.js      ★ 手绘 SVG 时序图
│           ├── context.js  ★ 堆叠条 + 拆账
│           ├── compaction.js ★ 水位 / 图解 / sparkline
│           ├── render-chat.js 中栏渲染
│           ├── learn.js    ★ 学习模式（模式切换 / 课程 / 挂起态）
│           ├── md.js       迷你 Markdown
│           ├── api.js      fetch + SSE 解析
│           └── app.js      编排
└── tests/
    ├── smoke.py            后端冒烟（不经 HTTP）
    ├── langgraph_smoke.py  LangGraph 引擎冒烟
    ├── acceptance.py       自由对话端到端（25 项）
    ├── learn_smoke.py      学习模式桥接冒烟（26 场景）
    ├── learn_acceptance.py 学习模式端到端（27 项）
    ├── md_test.js          Markdown 渲染用例
    └── seq_test.js         时序图布局验证
```

---

## 五阶段生命周期

一次 `chat()` 走完：

```
1. checkpoint      输入守卫（长度 ≤300 / 敏感词）→ 被拦的输入不进模型
2. 组装上下文       system + 工具清单 + 记忆 + 待办 + 历史 + 新输入
3. runLoop          step 1..8：调模型 → 有 tool_calls 就守卫→审批→执行→回填
4. 输出守卫         敏感内容替换
5. 回写历史 + 压缩   超 16 条 → 旧历史交给模型摘要 → 1 + 最近 6 条
```

每一步都 `emit` 一个事件，前端据此实时绘制。**可观测性不是事后加的日志，是骨架的一部分。**

---

## 关键设计决策

**为什么叫 LoopHarness？** `Harness` 是架构术语（模型 + 工具 + 循环的承载结构），`Loop` 是这个工程真正的秘密 —— 一张不断变长的工具清单，加一个 `while True`。相比 `ToyHarness`，它不再暗示「玩具」，而是直接说明「一个把循环拆开给你看的挽具」。

**为什么默认不用框架？** Anthropic 在《Building effective agents》里写：表现最好的 Agent 实现，没有一个用复杂框架。原生引擎的全部逻辑在一个 400 行的 `engines/native.py` 里，读得完。LangGraph 引擎是可选对照实现，用来展示同一套能力如何映射到 `StateGraph`、检查点和 `interrupt()`，不替代原生路径。

**为什么不用 mermaid 画时序图？** 原版的视觉语言（黑色胶囊泳道头、薄荷绿节点框、圆角 loop 框、参数气泡）都不是 mermaid 默认主题能做的。要还原就得自己算坐标、自己画 path。`seq.js` 约 280 行。

**为什么 token 是估算的？** 不引 tokenizer，而是在 UI 上明说「CJK ≈ 1 字 1 token，其余 ≈ 4 字符 1 token」。诚实标注比假装精确更有教学价值 —— 原版也是这么做的。

**为什么审批要阻塞？** 这是唯一会「停下来等人」的地方。Agent Loop 跑在请求线程，审批阻塞在 `threading.Event` 上，HTTP 线程收到 `POST /api/approve` 后 `set()`。两者通过 callId 配对。120 秒无决策 → 自动拒绝（安全默认值必须是「不做」）。

**为什么压缩失败要兜底？** 摘要本身是一次 LLM 调用，会失败。失败时退回「保留最近 6 条 + 一行标记」，绝不假装成功，也不让对话崩掉。

---

## 测试

```bash
# 后端冒烟（不起 HTTP）
python tests/smoke.py

# LangGraph 引擎冒烟（工具循环 / 审批 / 守卫 / 记忆 / 压缩）
python tests/langgraph_smoke.py

# 学习模式桥接（26 场景，不起 HTTP）
python tests/learn_smoke.py

# 端到端验收（需先启动服务）
python run.py &
python tests/acceptance.py         # 自由对话 25 项
python tests/learn_acceptance.py   # 学习模式 27 项

# 前端单元
node tests/md_test.js
node tests/seq_test.js
```

> ⚠️ Windows git-bash 下用 `curl` 发中文 JSON 会因 `Content-Length` 按字符数计算而失败。测试脚本一律用 Python `urllib`，并 `ProxyHandler({})` 绕开系统代理（否则 Clash 会劫持 localhost 请求）。

---

## Roadmap

- **[完整流式恢复](docs/roadmap.md)** —— SSE 事件 `id`、服务端回放、客户端退避、幂等、pending approval 恢复。
  当前只支持已完成回合的会话历史恢复；进行中的回合、断线期间的事件、审批卡和崩溃恢复都还没覆盖。

更多候选优化见 [docs/roadmap.md](docs/roadmap.md)。

---

## License

MIT
