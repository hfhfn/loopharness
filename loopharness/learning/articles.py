"""学习模式的原理文章 —— 26 篇。

内容取自 ToyAgent-Python 各场景文件顶部的 docstring（作者写的教程原文），
补充「一句话读懂」与代码骨架。这些就是课程的正文。
"""

ARTICLES = {
    "step01": {
        "headline": "Step01 · 对话智能体 —— 智能体的最小 MVP。",
        "oneLiner": "整个项目的起点：把用户的话交给模型，把模型的话还给用户。",
        "body": "一个接口，一个方法，没有策略、没有工具、没有记忆。\n它证明了一件事：所谓智能体，起点只是「把用户的话交给模型，把模型的话还给用户」。\n后续场景，都是往这个最小骨架里加入一种能力。",
        "code": "class ChatAgent(Agent):\n    def chat(self, input):\n        return self._model.chat([Message.user(input)])",
    },
    "step02": {
        "headline": "Step02 · 提示词工程 —— 给模型一份\"角色说明书\"。",
        "oneLiner": "同一个模型，换一份 system 提示词就换了一种人格。",
        "body": "与 Step01 唯一的区别：调用模型前，先塞入一条 system 消息。\n系统提示词采用经典三层结构：角色（你是谁）→ 背景（约束与风格）→ 任务（怎么干）。\n同一个模型，换一份提示词就换了一种\"人格\"与输出格式 —— 这就是提示词工程的杠杆。",
        "code": "SYSTEM = \"角色：技术助理\n背景：面向开发者\n任务：一句话说清\"",
    },
    "step03": {
        "headline": "Step03 · ReAct 智能体 —— 让模型学会\"边想边做\"。",
        "oneLiner": "模型不再一次作答，而是 Thought → Action → Observation 循环。",
        "body": "ReAct = Reasoning + Acting。模型不再一次作答，而是输出结构化的\nThought（思考）→ Action（行动）→ 等待 Observation（观察结果），\n智能体执行工具后把结果喂回模型，循环直到模型给出 Final Answer。\n这是几乎所有智能体框架（LangChain、Agent Loop）的内核。",
        'code': '''for step in range(1, MAX_STEPS + 1):
    raw = model.chat(messages)          # 模型输出
    parsed = parse(raw)                 # 解析出 thought / action / final
    if parsed.final:
        return parsed.final             # 收敛，退出循环
    obs = execute(parsed.action)        # Action → 执行工具
    messages.append(Message.tool_result(obs))   # Observation → 回填
# 走完 MAX_STEPS 仍未收敛 → 保险丝熔断''',
    },
    "step04": {
        "headline": "Step04 · 工具调用（Function Calling）—— 给模型装上\"手脚\"。",
        "oneLiner": "工具清单写进提示词，模型返回结构化调用请求。",
        "body": "与 Step03 手写 ReAct 循环不同，本场景展示标准的工具调用交互：\n1. 在提示词中声明工具清单（名称、参数、用途）—— 即最简 Tool Schema；\n2. 模型判断需要工具时，返回结构化调用请求 {\"tool\": \"...\", \"arguments\": {...}}；\n3. 智能体执行工具，把结果作为新消息回填，再次请求模型生成最终回答。\n\n生产中 OpenAI 的 tools/tool_calls 协议、MCP 协议，本质都是这三步。",
        "code": "tools = [{\"name\": \"get_weather\", \"params\": {...}}]\n# 模型 → {\"tool\": \"get_weather\", \"arguments\": {...}}\n# 执行 → 回填 observation → 再请求模型",
    },
    "step05": {
        "headline": "Step05 · 记忆智能体 —— 让对话\"有来有回\"。",
        "oneLiner": "记忆的本质不是数据库，而是每次请求都带上该带的历史。",
        "body": "Step01 每轮都是失忆的。本场景引入短期记忆：把历史消息一并放进\n上下文窗口发给模型。当历史超过阈值时，用\"摘要压缩\"保护窗口 ——\n滑动窗口 + 摘要，就是上下文工程（Context Engineering）的基础盘。\n\n记忆的本质不是数据库，而是：每一次请求，都带上该带的历史。",
        "code": "history.append(Message.user(input))\nif len(history) > THRESHOLD:\n    history = [summarize(history[:-KEEP])] + history[-KEEP:]",
    },
    "step06": {
        "headline": "Step06 · 意图路由智能体 —— Agent 的大脑：先识别意图，再决策走向。",
        "oneLiner": "先让模型做一次意图分类，再由决策中枢路由到不同处理器。",
        "body": "复杂系统不会把所有问题都丢给一个循环：先让模型做一次\"意图识别\"\n（输出 JSON 分类），再由决策中枢把请求路由到不同处理器 ——\n天气走工具、算式走计算器、闲聊走对话。这正是 Agent Loop 中\nRouter/Dispatcher 的原型，也是多智能体系统编排的前置能力。",
        "code": "intent = classify(input)   # weather / calc / chat\nhandler = ROUTES[intent]\nreturn handler(input)",
    },
    "step07": {
        "headline": "Step07 · RAG 智能体 —— 检索增强生成。",
        "oneLiner": "先把相关片段检索出来，再让模型「戴着资料说话」。",
        "body": "模型的知识是静态的，私有知识它根本没见过。RAG 的思路：\n先把问题在知识库里检索出最相关的片段，再把片段作为\"参考资料\"\n塞进提示词，让模型\"戴着资料说话\"。回答有出处、知识可热更。\n\n完整 RAG = 切分 → 向量化 → 相似检索 → 增强生成。本场景用\n关键词重合度模拟向量相似度（教学简化），骨架完全一致 ——\n换成 Embedding 检索即生产级实现。",
        "code": "hits = retrieve(question, top_k=2)\nprompt = f\"参考资料：{hits}\n问题：{question}\"",
    },
    "step08": {
        "headline": "Step08 · LLM-Wiki 智能体 —— 知识编译与持久化。",
        "oneLiner": "知识编译一次、持久维护，而不是每次提问都从头检索。",
        "body": "RAG 解决「检索」：每次提问都从头翻文档。LLM-Wiki 解决「沉淀」：\n项目知识（架构约定、代码规范、部署流程）被编译成结构化条目，\n持久保存、随启动加载、增量维护 —— 知识编译一次、持续复用，而非每次从头检索。\n思路源自 Andrej Karpathy 的 LLM-Wiki 提法（AGENTS.md / CLAUDE.md 即其工程形态）。\n\n本场景：内置基础 Wiki（编译一次）；用户说「编译：主题：内容」即可新增条目，\n持久化到 wiki/user-wiki.md，重启不丢；提问时按相关度取条目注入提示词作答。\n教学版检索用字符 bigram 重合度模拟，换成 Embedding 即生产级实现。",
        "code": "wiki.load()                    # 启动时加载已编译条目\nif input.startswith('编译：'):\n    wiki.add(topic, content)    # 增量沉淀，落盘",
    },
    "step09": {
        "headline": "Step09 · MCP 智能体 —— 工具的标准化接口。",
        "oneLiner": "把工具侧拆成独立服务，用 tools/list 与 tools/call 两个标准方法。",
        "body": "Step04 的工具是\"写死在智能体里\"的。MCP（Model Context Protocol）\n把工具侧拆成一个独立服务：工具在 Server 中统一注册，Client 通过\n两个标准方法使用它们 —— tools/list（发现）与 tools/call（调用）。\n从此工具与智能体解耦：换智能体不用重写工具，接新工具不用改智能体。\n\n本场景用几个小类模拟这一协议（真实 MCP 是 JSON-RPC over stdio/HTTP）。",
        "code": "tools = client.list_tools()          # 发现\nresult = client.call_tool(name, args) # 调用",
    },
    "step10": {
        "headline": "Step10 · Skills 技能智能体 —— 工具的组合与复用。",
        "oneLiner": "Skill 是可沉淀、可复用的能力包，按抽象层级分 L0/L1/L2。",
        "body": "单个工具解决单步问题，真实任务往往是多步组合。\nSkill 是\"可沉淀、可复用的能力包\"，按抽象层级分三层：\n- L0 提示词技能 —— 纯 Prompt 模板，零工具；\n- L1 工具组合 —— 固定调用一组工具并拼装结果；\n- L2 子流程 —— 一个完整的 ReAct 循环被封成一项技能。\n\n模型按语义选择技能，智能体负责执行 —— 这就是 Claude Skills /\n插件体系的编排思想。",
        "code": "skill = match(input)   # 按语义匹配\nif skill.level == 'L1':\n    return run_tool_chain(skill.tools)",
    },
    "step11": {
        "headline": "Step11 · 工具注册表 —— 用「协议 + 注册表」取代写死的分支。",
        "oneLiner": "用「协议 + 注册表」取代写死的 if-else 分支。",
        "body": "与 Step04 的三点不同：\n1. 工具实现 ToolDefinition 协议，注册进 ToolRegistry；\n2. 系统提示词里的工具清单由注册表自动生成 —— 注册即生效、注销即消失；\n3. 执行器只做 lookup + execute，不再认识任何具体工具。\n\n本模块同时定义 ToolDefinition / ToolRegistry 两个基础设施，\n后续 Step17（运行时）与 Step23（插件机制）跨模块复用。",
        "code": "registry.register(ToolDefinition(...))  # 注册即生效\nschemas = registry.schemas()            # 提示词自动生成\nregistry.unregister('get_time')         # 注销即消失",
    },
    "step12": {
        "headline": "Step12 · 多智能体协作 —— 从一个大脑到一支团队。",
        "oneLiner": "协作的本质是：结构化的消息在角色之间流动。",
        "body": "单个智能体上下文有限、职责混杂。多智能体模式按角色拆分：\n规划者（Planner）拆解任务 → 专家（Worker）各司其职 →\n审查员（Reviewer）质量把关 → 主持者（Orchestrator）汇总交付。\n\n每个角色都是一个独立的模型调用（不同的系统提示词），\n协作的本质是：结构化的消息在角色之间流动。",
        "code": "plan  = planner(input)\ndraft = worker(plan)\nreview = reviewer(draft)\nreturn orchestrator(review)",
    },
    "step13": {
        "headline": "Step13 · 子代理 —— 主智能体的「可派遣分身」。",
        "oneLiner": "主代理不必亲自做所有事：spawn 全新上下文，fork 继承父会话。",
        "body": "主代理不必亲自做所有事：把子任务委托给带独立上下文的子代理，结果回填主会话。\n两种派遣方式：\n- spawn：全新实例，只有职责提示词，看不到父会话 —— 适合无状态专项任务；\n- fork：复制父会话上下文再出发 —— 适合「接着当前话题继续做」。\n\n与 Step12 多智能体的区别：Step12 是固定流水线（规划→研究→写作→审查），\n角色间结构化协作；本步是主代理动态派遣—— 模型自己决定派谁、派几个、\n带不带上下文，即 Claude Code 的 Task 工具。",
        "code": "spawn:  new SubAgent(task)           # 看不到父会话\nfork:   SubAgent(parent.context + task) # 接着聊",
    },
    "step14": {
        "headline": "Step14 · A2A 协作 —— 代理之间的「标准化网络协议」。",
        "oneLiner": "跨进程协作靠名片发现 + task_id 信封 + 异步回执。",
        "body": "Step12/23 的多代理都活在同一个进程里，主代理直接 new 出子代理。\nA2A（Agent-to-Agent）解决的是跨进程、跨主人的协作：\n- 名片发现（Agent Card）：每个代理对外公布一份 JSON 名片 —— 我是谁、住在哪个 URL、会什么技能；\n- 标准化请求：协作不靠猜接口，靠统一信封 —— 任务描述 + task_id + 状态机\n  （submitted → working → completed/failed）；\n- 异步回执：发起方拿到 task_id 即可离开，结果异步取回。\n\n与 Step13 子代理的区别：子代理是自家分身（进程内、共享宿主模型）；\nA2A 是外部同行（网络调用、对方有自己的模型与工具），\n类比：请同事帮忙 vs 外包给合作公司。",
        "code": "cards = discover()                  # Agent Card 名片\ntask = post(url, {task_id, desc})   # 统一信封\nresult = await_receipt(task_id)     # 异步回执",
    },
    "step15": {
        "headline": "Step15 · Loop 运行时智能体 —— 生产级 Agent Loop 的骨架。",
        "oneLiner": "模型负责聪明，运行时负责可靠。",
        "body": "Step03 的 ReAct 循环是\"裸奔\"的：没有保险丝、没有安全检查。\n真实的智能体运行时（Runtime）在循环外面包了一层工程化外壳：\n- 输入守卫 —— 拦截敏感/恶意请求（Prompt 注入防护）；\n- 最大步数 —— 防止模型陷入死循环烧钱；\n- 输出守卫 —— 对最终回答做合规过滤；\n- 异常兜底 —— 工具失败不拖垮整个循环。\n\n模型负责聪明，运行时负责可靠。",
        "code": "if guard.check_input(input): return '拦截'\nfor step in range(MAX_STEPS):\n    ...\nelse:\n    return '保险丝熔断'",
    },
    "step16": {
        "headline": "Step16 · 工作流智能体 —— LangGraph 式的状态机编排。",
        "oneLiner": "流程说了算：节点 + 条件边 + 状态在节点间传递。",
        "body": "ReAct 是\"模型说了算\"的自由循环，但很多业务需要\"流程说了算\"的\n确定性编排。把智能体拆成节点（Node）与边（Edge）：\n每个节点是一段能力（分类/工具/问答/润色），条件边决定流转，\n状态（State）在节点间传递 —— 这就是 LangGraph 的核心思想，\n也是生产系统中\"可控性\"与\"灵活性\"的平衡点。",
        "code": "state = {}\nwhile node:\n    state = NODES[node](state)\n    node = EDGES[node](state)   # 条件边决定下一跳",
    },
    "step17": {
        "headline": "Step17 · ReAct 运行时 —— turn/step 两级循环 + 上下文裁剪 + TurnEndReason。",
        "oneLiner": "一次 chat() = 一个 turn；turn 内的循环是 step 循环。",
        "body": "三个核心机制：\n1. turn/step 两级循环：一次 chat() = 一个 turn；turn 内的循环是 step 循环。\n   与 Step03 的区别：工具执行完不结束回合，而是续步（mid-turn continuation）——\n   循环只能以 TurnEndReason 收场；\n2. 上下文裁剪 truncate_to_budget：每次调模型前估算 token（≈字符数/4），\n   超预算就从最老的非系统消息开始丢弃（保底留最近 4 条）。多轮对话后\n   在轨迹里能亲眼看到「上下文裁剪」事件；\n3. 步数保险丝：单回合最多 MAX_STEPS_PER_TURN 步，超限以\n   TurnEndReason.MaxSteps 收场（发「死循环测试」可亲眼看到保险丝起跳）。\n\n工具直接复用 Step11 的 ToolRegistry —— 运行时与工具协议天然解耦。",
        'code': '''for turn in turns:
    step = 0
    while step < MAX_STEPS:             # turn 内的 step 循环
        step += 1
        ctx = truncate_to_budget(history)   # 超预算丢最老的非系统消息
        resp = model.chat(ctx)
        if not resp.tool_calls:
            break                       # 收敛
    # 只有 TurnEndReason 才能结束 turn（max_steps / final / guard）''',
    },
    "step18": {
        "headline": "Step18 · 全流程智能体 —— 把前面的场景的能力串成一条完整链路。",
        "oneLiner": "守卫 → 记忆 → 循环 → 保险丝 → 输出校验 → 回写，一条链路。",
        "body": "前面的场景每次只演示一种能力，这一个类把它们全部组装到一起，\n一次 chat() 完整走完生产级智能体的标准生命周期：\n\n    输入守卫 → 读取记忆(画像+历史) → 组装上下文 → ReAct 循环(思考→工具→观察)\n           → 保险丝 → 输出校验 → 回写记忆\n\n注意：它依然只是一个类 + 一个 chat(input) 方法 ——\n智能体再复杂，骨架不变；变厚的只是「策略层」。\n这也是理解生产框架（LangGraph / Dify / 工业级 Harness）的钥匙：\n框架只是把这些环节做成了可配置、可观测、可容错的工程件。",
        "code": "guard(input) → recall() → react_loop()\n           → fuse → output_guard() → write_back()",
    },
    "step19": {
        "headline": "Step19 · 人工介入 —— ask_user_question：把「异步的人」翻译成「可等待的答复」。",
        "oneLiner": "把「异步的人」翻译成「可等待的答复」：会话挂起 + 续答。",
        "body": "ToyAgent 是同步架构，教学版用「会话挂起 + 续答」实现人机协同：\n1. 模型发现关键信息缺失时，调用 ask_user_question「工具」，turn 挂起，\n   问题持久化在会话状态里返回给用户；\n2. 用户的下一条消息不再进模型，而是作为人工答复回填挂起的工具位，\n   turn 恢复继续执行。\n\n生产版的差别只在「等待」的实现：用 Future 阻塞执行线程等人，\n教学版把等待摊开成两次请求 —— 人机协同的语义完全一致。",
        "code": "if info_missing:\n    self._pending = question\n    return question          # turn 挂起\n# 下一条输入不进模型，直接作为答复回填",
    },
    "step20": {
        "headline": "Step20 · 审批门禁 —— 高危操作先过人，批准才放行。",
        "oneLiner": "高危操作先过人：批准 / 拒绝 / 批准并记住。",
        "body": "四个教学点：\n1. 风险分级：每个工具声明风险等级，安全工具（只读）自动放行，\n   高危工具（写文件/发邮件/执行命令）必须过门禁；\n2. 三档模式：AUTO_MANUAL_SAFE（本场景默认）/ ALWAYS_ASK / FULL_AUTO，决定门禁松紧；\n3. 会话级免审记忆：「批准并记住」后，同工具本会话内自动放行 ——\n   信任一次，不再重复打扰；\n4. 超时默认 DENY：生产里审批有超时，超时即拒绝（宁可不执行，不可乱执行）。",
        "code": "if tool.dangerous and not trusted:\n    return PENDING          # 等人工决策\n# 超时默认 DENY —— 宁可不执行，不可乱执行",
    },
    "step21": {
        "headline": "Step21 · 沙箱纵深防御 —— 命令执行前的四道关卡。",
        "oneLiner": "不信任模型的输出 —— 模型生成的命令照样要过四道关卡。",
        "body": "拆出教学版四层校验管线，任何一层拦截即 DENY：\n1. 策略层：当前策略档位是否允许 shell（READ_ONLY 直接全拒）；\n2. 内容黑名单：rm -rf /、sudo、mkfs、fork 炸弹等破坏性命令特征；\n3. 空间边界：命令中出现的路径必须落在工作区 sandbox/ 内，绝对路径越界即拒；\n4. 路径规范化：先 canonicalize 再校验，workspace/../../etc/passwd\n   这种「看似在内、实际在外」的逃逸无所遁形。\n\n关键设计思想：不信任模型的输出 —— 模型生成的命令照样要过全部四层。\n本模块的四层校验（内容黑名单/路径边界）同时被 Step25 的 shell 执行器复用。",
        "code": "1. 策略档位   2. 内容黑名单\n3. 空间边界   4. 路径规范化（先 canonicalize 再校验）",
    },
    "step22": {
        "headline": "Step22 · 事件溯源 —— 会话即日志，日志即状态。",
        "oneLiner": "Agent 的记忆不是内存里的列表，而是从日志投影出来的视图。",
        "body": "三件套：\n1. 事件追加：会话中发生的每件事（用户发言/Agent 回答/回合完成）\n   都是一条不可变事件，append 到 JSONL 文件，永不改写历史；\n2. 回放投影：每次对话前从日志重放全部事件，重建出会话上下文 ——\n   Agent 的「记忆」不是内存里的列表，而是从日志投影出来的视图；\n   服务重启后状态从日志完整恢复；\n3. 审计能力：因为历史=事件流，天然获得审计、时间旅行、fork 会话等\n   衍生能力（子代理 fork 就是复制事件前缀）。\n\n事件日志在 events/step22-events.jsonl，可直接打开查看每一条。",
        "code": "events.append({'type': 'user_spoke', ...})   # append-only\nstate = project(events)                       # 回放投影",
    },
    "step23": {
        "headline": "Step23 · 插件机制 —— 把「一批工具」打包成可安装、可卸载的插件。",
        "oneLiner": "插件是工具的动态载体：安装 = 批量注册，卸载 = 批量调用 disposer。",
        "body": "与 Step11 的关系：Step11 解决「工具怎么注册」，本步解决「工具从哪来」——\n插件是工具的动态载体：安装插件 = 批量注册，卸载插件 = 批量调用 disposer。\n\n四个关键设计（与 Java 版一一对应）：\n1. 契约 SPI：AgentPlugin 接口（id/onStart/onStop/tools）；\n2. 隔离加载：Java 用独立 URLClassLoader；Python 语言适配为 importlib\n   动态加载 plugins/ 目录下的插件模块文件（模块独立命名空间，卸载时从\n   sys.modules 摘除）—— 装载语义等价，特此注释说明语言差异；\n3. 生命周期：install → onStart → 收集工具 → 批量注册 →（卸载）批量注销 → onStop；\n4. 工具桥接：插件的 ToolDefinition 注册进 ToolRegistry，模型立即「看见」——\n   注册项的 disposer 按 pluginId 归档。",
        "code": "plugin = load('time-plugin')\nplugin.on_start()          # 注册它的 tools\nplugin.on_stop()           # 卸载干净",
    },
    "step24": {
        "headline": "Step24 · Hooks 钩子体系 —— 挂在工具调用生命周期上的「插件化拦截点」。",
        "oneLiner": "横切逻辑与工具解耦：审计、脱敏、风控都不写进工具代码。",
        "body": "工具执行前后并不是「裸奔」的：宿主在两个生命周期点暴露钩子位，\n任何符合签名的钩子都能挂上去：\n1. before：工具执行前 —— 可拦截（DENY）或改写参数；\n2. after：工具执行后 —— 可改写输出（脱敏、过滤、追加告警）。\n\n三个要素：Hook（钩子本体）+ 匹配规则（挂在哪类工具上，即 HookMatcher）+\n输出合并（多个 after 钩子按注册顺序依次加工，即 HookOutputMerger）。\n\n关键设计思想：横切逻辑与工具解耦 —— 审计、脱敏、风控都不写进工具代码，\n挂钩即生效，摘钩即消失；工具作者对此无感知。",
        "code": "before(tool, args) → 拦截 / 改写参数\nafter(tool, result) → 脱敏 / 过滤 / 告警",
    },
    "step25": {
        "headline": "Step25 · CLI 智能体 —— 把智能体装进终端。",
        "oneLiner": "形态变了，骨架不变：仍然是 Agent.chat(input)，外面套一层终端。",
        "body": "形态变了，骨架不变：仍然是 Agent.chat(input)，只是外面套一层终端 REPL。\n1. 工具侧换执行器：run_command 直接执行 shell 命令，复用 Step21 的沙箱四层防御\n   （跨场景导入 step21 的内容黑名单与路径边界校验，教学版再加命令白名单与受限工作区）；\n2. 工作目录即上下文：受限工作区 sandbox/step25/ 进入系统提示词，像终端会话一样有 cwd；\n3. 两种交互模式：主 CLI 的交互式 REPL 与 run 单命令。",
        "code": "$ python main.py repl\n> 运行：ls\nhello.txt",
    },
    "step26": {
        "headline": "Step26 · 定时工具 —— 给智能体装上「时间维度」的行动能力。",
        "oneLiner": "把「什么时候做」也变成模型的决策对象。",
        "body": "之前的工具都是即时的：调用 → 执行 → 返回。定时工具把「什么时候做」\n也变成模型的决策对象：\n- 一次性调度：n 秒后执行（threading.Timer，对应 Java schedule + delay）；\n- 循环调度：每 n 秒执行一次（对应 scheduleAtFixedRate）；\n- 任务管理：列出 / 取消，每个任务有 job_id。\n\n关键工程点：HTTP 请求已经返回，任务却在未来执行 —— 所以触发结果不能塞进\n本次响应，要落盘（events/step26-tasks.jsonl，append-only 事件溯源，呼应\nStep22）并在后续对话中汇报。这也是生产提醒/巡检类 Agent 的最小雏形。",
        "code": "定时：5秒 提醒我喝水    → threading.Timer\n循环：每10秒 报一次时   → 定时循环\n任务列表 / 取消：job-1",
    },
}


def get(step_id: str) -> dict:
    return ARTICLES.get(step_id) or {
        "headline": "", "oneLiner": "", "body": "", "code": ""}
