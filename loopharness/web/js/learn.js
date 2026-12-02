/* ============================================================
   学习模式 —— 把 ToyAgent-Python 的 26 个场景做成课程地图

   与自由对话共用同一套 DOM 骨架和渲染器：
     - 左栏：课程导航（替代会话列表）
     - 中栏：总览页 / 场景对话（复用 Chat.*）
     - 右栏：原理文章 + 执行时序（复用 Seq.render）

   数据来自后端 /api/learn/*，trace 由桥接层转成与自由对话相同的 seq 格式。
   ============================================================ */
(function (global) {
    'use strict';

    var L = {
        loaded: false,
        available: false,
        scenarios: [],
        groups: [],
        counts: {},
        currentId: null,       // null = 总览页
        turns: {},             // stepId -> [{input, answer, seq, pending}]
        busy: false,
        stream: null,
        panelTab: 'article',   // article | seq
        lastSeq: [],
        active: false          // 是否处于学习模式（mount/unmount 时切换）
    };

    var $ = function (id) { return document.getElementById(id); };

    var dom = {};

    function bind() {
        dom = {
            brandMark: document.querySelector('.brand-mark'),
            brandTitle: document.querySelector('.brand-text h1'),
            brandSub: document.querySelector('.brand-text p'),
            navWrap: null,          // 动态创建
            chatInner: $('chatInner'),
            chatArea: $('chatArea'),
            input: $('input'),
            sendBtn: $('sendBtn'),
            metaCtx: $('metaCtx'),
            metaTools: $('metaTools'),
            panelScroll: document.querySelector('.panel-scroll'),
            headerTitle: document.querySelector('.header-title'),
            resetBtn: $('resetBtn'),
            sessionList: $('sessionList'),
            newSession: $('newSession')
        };
    }

    /* ==================== 数据加载 ==================== */

    function load() {
        return fetch('/api/learn/scenarios')
            .then(function (r) { return r.json(); })
            .then(function (d) {
                L.available = !!d.available;
                L.scenarios = d.scenarios || [];
                L.groups = d.groups || [];
                L.counts = d.counts || {};
                L.loaded = true;
                return d;
            })
            .catch(function (e) {
                L.loaded = true;
                L.available = false;
                console.error('加载课程失败', e);
            });
    }

    /* ==================== 左栏：课程导航 ==================== */

    function renderNav() {
        // 学习模式下隐藏会话相关元素
        if (dom.newSession) dom.newSession.style.display = 'none';
        var sg = document.querySelector('.session-group');
        if (sg) sg.style.display = 'none';
        var lm = document.getElementById('loadMore');
        if (lm) lm.style.display = 'none';

        var list = dom.sessionList;
        if (!list) return;

        if (!L.available) {
            list.innerHTML = '<div class="session-empty">ToyAgent-Python 未就绪</div>';
            return;
        }

        list.innerHTML = '';
        list.className = 'course-nav';

        L.groups.forEach(function (g) {
            var wrap = document.createElement('div');
            wrap.className = 'course-group';

            var head = document.createElement('div');
            head.className = 'course-group-head';
            head.innerHTML = '<span class="name">' + esc(g.name) + '</span>' +
                             '<span class="n">' + g.items.length + '</span>';
            wrap.appendChild(head);

            g.items.forEach(function (sc) {
                var item = document.createElement('div');
                item.className = 'course-item' + (sc.id === L.currentId ? ' active' : '');
                item.innerHTML =
                    '<span class="course-num">' + esc(sc.num) + '</span>' +
                    '<span class="course-title">' + esc(sc.title) + '</span>';
                item.title = sc.subtitle;
                item.addEventListener('click', function () { openScene(sc.id); });
                wrap.appendChild(item);
            });

            list.appendChild(wrap);
        });
    }

    /* ==================== 中栏：总览页 ==================== */

    function renderOverview() {
        L.currentId = null;
        var c = L.counts || {};

        var html =
            '<div class="overview">' +
              '<div class="overview-mark">🧸</div>' +
              '<h1>用 26 个接口类讲清楚智能体</h1>' +
              '<div class="tagline">玩，玩个 Toy Agent。</div>' +
              '<div class="dedication">致敬动画《打，打个大西瓜》</div>' +
              '<div class="desc">26 个场景按七条主题弧线递进：基础内核、记忆与知识、' +
                '工具进化、协作与派遣、运行时与工程化、人机协同与安全、扩展与形态。' +
                '<br>一个接口类，就是一个智能体实现的最小 MVP。</div>' +
              '<div class="formula">Agent.chat(input) — 输入一句话，输出一句话</div>' +
              '<div class="stats">' +
                stat(c.scenarios, '渐进场景') +
                stat(c.methods, '核心方法') +
                stat(c.deps, '第三方依赖') +
                stat(c.chapters, '覆盖章节') +
              '</div>' +
              '<div class="map-head">' +
                '<span class="title">🧸 Toy 桌面 · 场景学习地图</span>' +
                '<span class="hint">点积木进入场景 · 悬停看简介</span>' +
              '</div>' +
              '<div class="map-desktop" id="mapDesktop"></div>' +
            '</div>';

        dom.chatInner.innerHTML = html;
        renderMap($('mapDesktop'));
        renderArticlePane(null);
        L.lastSeq = [];
        renderSeqPane();
        updateHeader('00', 'ToyAgent 总览', '课程地图 · 从最小 MVP 到生产级运行时');
        setMeta('26 场景', 'ToyAgent-Python');
        renderNav();
    }

    function stat(n, label) {
        return '<div class="stat"><span class="n">' + (n == null ? '—' : n) + '</span>' +
               '<span class="l">' + label + '</span></div>';
    }

    function renderMap(container) {
        if (!container) return;
        container.innerHTML = '';

        L.groups.forEach(function (g) {
            var grp = document.createElement('div');
            grp.className = 'map-group';
            grp.dataset.g = g.name;

            var lab = document.createElement('div');
            lab.className = 'map-group-label';
            lab.textContent = g.name;
            grp.appendChild(lab);

            var blocks = document.createElement('div');
            blocks.className = 'map-blocks';

            g.items.forEach(function (sc) {
                var b = document.createElement('div');
                b.className = 'map-block';
                b.title = sc.subtitle + '\n' + (sc.new || '');
                b.innerHTML = '<span class="bnum">' + esc(sc.num) + '</span>' +
                              '<span class="bname">' + esc(sc.title) + '</span>';
                b.addEventListener('click', function () { openScene(sc.id); });
                blocks.appendChild(b);
            });

            grp.appendChild(blocks);
            container.appendChild(grp);
        });
    }

    /* ==================== 中栏：场景页 ==================== */

    function openScene(stepId) {
        if (L.busy) { toast('当前场景还在执行'); return; }
        var sc = L.scenarios.filter(function (s) { return s.id === stepId; })[0];
        if (!sc) return;

        L.currentId = stepId;
        if (!L.turns[stepId]) L.turns[stepId] = [];

        renderSceneHead(sc);
        renderSamples(sc);
        renderTurns(stepId);
        renderArticlePane(stepId);
        L.lastSeq = [];
        renderSeqPane();
        updateHeader(sc.num, sc.title, sc.subtitle);
        setMeta(sc.cls, sc.group);
        renderNav();

        dom.input.focus();
    }

    function renderSceneHead(sc) {
        // 清掉总览，只留场景头 + 对话
        dom.chatInner.innerHTML =
            '<div class="scene-head">' +
              '<div class="crumb">' +
                '<span class="num">' + esc(sc.num) + '</span>' +
                '<span class="grp">' + esc(sc.group) + '</span>' +
              '</div>' +
              '<h2>' + esc(sc.title) + '<span class="cls">' + esc(sc.cls) + '</span></h2>' +
              '<div class="sub">' + esc(sc.subtitle) + '</div>' +
            '</div>' +
            '<div class="samples-bar" id="samplesBar"></div>' +
            '<div id="turnsWrap"></div>';
    }

    function renderSamples(sc) {
        var bar = $('samplesBar');
        if (!bar) return;
        bar.innerHTML = '';
        (sc.samples || []).forEach(function (q) {
            var chip = document.createElement('button');
            chip.className = 'sample-chip';
            chip.textContent = q;
            chip.title = q;
            chip.addEventListener('click', function () {
                dom.input.value = q;
                send();
            });
            bar.appendChild(chip);
        });
    }

    /** 首轮对话后折叠示例 chips —— 它们只是空态引导，留着会被误点重复提问。 */
    function collapseSamples() {
        var bar = $('samplesBar');
        if (!bar || !bar.children.length) return;
        if (bar.dataset.collapsed) return;
        bar.dataset.collapsed = '1';
        var n = bar.children.length;
        bar.innerHTML = '';
        var btn = document.createElement('button');
        btn.className = 'sample-chip';
        btn.textContent = '▸ 再看 ' + n + ' 个示例问题';
        btn.addEventListener('click', function () {
            var sc = L.scenarios.filter(function (s) { return s.id === L.currentId; })[0];
            if (sc) renderSamples(sc);
        });
        bar.appendChild(btn);
    }

    function renderTurns(stepId) {
        var wrap = $('turnsWrap');
        if (!wrap) return;
        wrap.innerHTML = '';

        var turns = L.turns[stepId] || [];
        if (!turns.length) {
            var hint = document.createElement('div');
            hint.className = 'learn-empty';
            hint.innerHTML = '点上方示例问题开始，或直接在下方输入。<br>' +
                             '每一步思考、工具调用都会出现在这里和右侧时序图。';
            wrap.appendChild(hint);
            return;
        }

        // 临时把 root 指向 turnsWrap，复用 Chat.* 渲染器
        var prevRoot = dom.chatInner;
        var realWrap = document.createElement('div');
        wrap.appendChild(realWrap);
        Chat.setRoot(realWrap);

        turns.forEach(function (t) {
            Chat.user(t.input);
            if (t.seq && t.seq.length) renderSteps(realWrap, t.seq);
            Chat.agent(t.answer, t.tokens || 0, t.ms || 0, 'ToyAgent');
            if (t.pending) renderPending(realWrap, t.pending, stepId);
        });

        Chat.setRoot(prevRoot);
        Chat.scroll(true);
    }

    /** 执行步骤时间线 —— 把 trace 的每一步可视化 */
    function renderSteps(parent, seq) {
        var box = document.createElement('div');
        box.className = 'learn-steps';

        var head = document.createElement('div');
        head.className = 'learn-steps-head';
        head.innerHTML = '<span>🔍 执行轨迹 · ' + seq.length + ' 步</span>' +
                         '<span class="chev">▾</span>';
        head.addEventListener('click', function () { box.classList.toggle('collapsed'); });

        var body = document.createElement('div');
        body.className = 'learn-steps-body';

        seq.forEach(function (s) {
            var el = document.createElement('div');
            el.className = 'lstep t-' + traceClass(s);
            var lab = document.createElement('div');
            lab.className = 'lab';
            lab.textContent = s.label || '';
            var det = document.createElement('div');
            det.className = 'det';
            det.textContent = s.detail || '';
            el.appendChild(lab);
            if (s.detail) el.appendChild(det);
            body.appendChild(el);
        });

        box.appendChild(head);
        box.appendChild(body);
        parent.appendChild(box);
    }

    /** 从 lane/kind 反推 trace 类型（决定时间线配色） */
    function traceClass(s) {
        if (s.lane === 'harness' && s.kind === 'guard') return 'guard';
        if (s.lane === 'harness') return 'memory';
        if (s.lane === 'tool') return 'observation';
        if (s.kind === 'call') return 'action';
        return 'final';
    }

    /** 挂起态快捷回复（ToyAgent 是文本审批，这里给按钮省打字） */
    function renderPending(parent, pending, stepId) {
        if (!pending || !pending.options || !pending.options.length) return;

        var box = document.createElement('div');
        box.className = 'pending-box';

        var head = document.createElement('div');
        head.className = 'head';
        head.innerHTML = '<span class="icon">⚠</span>' +
            (pending.kind === 'approval' ? '等待你的审批决策' : '等待你的回答');

        var hint = document.createElement('div');
        hint.className = 'hint';
        hint.textContent = '这个场景把「人」做成了可等待的输入：你的下一条消息不进模型，' +
                           '而是直接作为决策回填挂起的工具位。';

        var actions = document.createElement('div');
        actions.className = 'pending-actions';

        pending.options.forEach(function (opt) {
            var btn = document.createElement('button');
            btn.className = 'pending-btn' + (opt.indexOf('拒绝') === 0 ? ' danger' : '');
            btn.textContent = opt;
            btn.addEventListener('click', function () {
                dom.input.value = opt;
                send();
                box.remove();
            });
            actions.appendChild(btn);
        });

        box.appendChild(head);
        box.appendChild(hint);
        box.appendChild(actions);
        parent.appendChild(box);
    }

    /* ==================== 右栏：文章 + 时序 ==================== */

    function ensurePanelTabs() {
        if (document.getElementById('learnPanelTabs')) return;
        var wrap = document.createElement('div');
        wrap.className = 'panel-tabs';
        wrap.id = 'learnPanelTabs';
        wrap.innerHTML =
            '<button class="panel-tab active" data-pane="article">📖 原理文章</button>' +
            '<button class="panel-tab" data-pane="seq">⏱ 执行时序</button>';
        wrap.addEventListener('click', function (e) {
            var t = e.target.closest('.panel-tab');
            if (!t) return;
            L.panelTab = t.dataset.pane;
            wrap.querySelectorAll('.panel-tab').forEach(function (x) {
                x.classList.toggle('active', x === t);
            });
            switchPane();
        });
        dom.panelScroll.insertBefore(wrap, dom.panelScroll.firstChild);
    }

    function switchPane() {
        var cards = dom.panelScroll.querySelectorAll(':scope > .pcard');
        var artPane = document.getElementById('articlePane');

        // 时序 tab：显示三张观测卡，隐藏文章
        // 文章 tab：显示文章，隐藏三张观测卡
        var isArticle = L.panelTab === 'article';
        cards.forEach(function (c) { c.style.display = isArticle ? 'none' : ''; });
        if (artPane) artPane.style.display = isArticle ? '' : 'none';

        // 无论当前哪个 tab 都要刷新一次数据。
        // 卡片虽然可能被隐藏，但 DOM 里必须已经是学习模式的值 ——
        // 否则用户切到时序 tab 的瞬间会看到自由对话遗留的「0 / 16 条」。
        renderLearnPanels();
    }

    /** 用当前学习场景的数据刷新三张观测卡（上下文 / 压缩 / 时序）。 */
    function renderLearnPanels() {
        var turns = (L.currentId && L.turns[L.currentId]) || [];
        var last = turns.length ? turns[turns.length - 1] : null;

        // --- 上下文：用 ToyAgent trace 里真实的「上下文装了什么」做拆账 ---
        var ctxEls = {
            totalEl: document.getElementById('ctxTotal'),
            barEl: document.getElementById('ctxBar'),
            listEl: document.getElementById('ctxList'),
            noteEl: document.getElementById('ctxNote')
        };
        if (ctxEls.totalEl && ctxEls.barEl && ctxEls.listEl && ctxEls.noteEl) {
            var ctxD = (last && last.context) || null;
            if (ctxD && ctxD.items && ctxD.items.length) {
                ContextView.render(ctxEls, ctxD, {
                    order: ['系统提示词', '记忆窗口', '知识加载', '知识编译',
                            '技能定义', '检索结果', 'MCP 返回'],
                    note: '按 ToyAgent trace 聚合：本场景这一轮上下文里装了 '
                        + ctxD.items.reduce(function (a, i) { return a + i.count; }, 0)
                        + ' 项内容（估算口径同自由对话）。'
                });
            } else if (last) {
                // 该场景的 trace 里没有上下文类事件（如 step01 的最小 MVP）
                ctxEls.totalEl.innerHTML = ContextView.fmt(last.tokens) +
                    ' <span class="unit">tok</span>';
                ctxEls.barEl.innerHTML = '';
                ctxEls.listEl.innerHTML =
                    '<div class="ctx-row" style="display:block;border:none;' +
                    'color:var(--muted);font-size:11.5px;line-height:1.7;padding:6px 1px">' +
                    '这个场景的 trace 没有上下文类事件 —— 它本身就是「只发一条消息」的对照物。</div>';
                ctxEls.noteEl.textContent = '本轮 ' + last.tokens + ' tok（估算）';
            } else {
                ContextView.render(ctxEls, null);
            }
        }

        // --- 压缩：优先用本轮真实状态；还没跑过就用场景的静态能力 ---
        var scMeta = (L.scenarios || []).filter(function (s) {
            return s.id === L.currentId;
        })[0] || {};
        var comp = (last && last.compaction) || scMeta.compaction
            || { applies: false, watermark: 0, note: '本场景不涉及上下文压缩' };
        var w = document.getElementById('compWater');
        var f = document.getElementById('compFill');
        var h = document.getElementById('compHint');

        if (!comp.applies) {
            if (w) w.innerHTML = '— <span class="max">/ 不涉及</span>';
            if (f) f.style.width = '0%';
            if (h) h.textContent = comp.note || '本场景不涉及上下文压缩';
            ['compBefore', 'compOld', 'compKeep', 'compAfter'].forEach(function (id) {
                var e = document.getElementById(id);
                if (e) e.textContent = '—';
            });
        } else {
            var n = comp.watermark || 0;
            var th = comp.threshold || 8;
            var keep = comp.keep || 6;
            if (w) w.innerHTML = n + ' <span class="unit">/ ' + th + '</span>';
            if (f) f.style.width = Math.min(100, (n / th) * 100).toFixed(0) + '%';
            if (h) {
                h.textContent = comp.fired
                    ? '本轮已触发压缩 · ' + (comp.detail || '')
                    : (n >= th ? '已达阈值，下一次将触发压缩'
                               : '还差 ' + (th - n) + ' 条到达阈值');
            }
            var set = function (id, v) { var e = document.getElementById(id); if (e) e.textContent = v; };
            set('compBefore', n);
            set('compOld', Math.max(0, n - keep));
            set('compKeep', Math.min(keep, n));
            set('compAfter', comp.fired ? Math.min(keep, n) : n);
        }
        var cn = document.getElementById('compNote');
        if (cn) cn.textContent = comp.note || '';

        // --- 时序：画当前场景的 seq ---
        renderSeqPane();
    }

    function ensureArticlePane() {
        if (document.getElementById('articlePane')) return;
        var pane = document.createElement('div');
        pane.className = 'pcard';
        pane.id = 'articlePane';
        pane.innerHTML = '<div class="pcard-body" style="padding:12px 13px">' +
                         '<div class="article-body" id="articleBody"></div></div>';
        dom.panelScroll.insertBefore(pane, dom.panelScroll.children[1] || null);
    }

    function renderArticlePane(stepId) {
        ensurePanelTabs();
        ensureArticlePane();
        var body = document.getElementById('articleBody');
        if (!body) return;

        if (!stepId) {
            // 总览页：显示项目级文章
            body.innerHTML =
                '<h1>ToyAgent：用 26 个接口类讲清楚智能体</h1>' +
                '<div class="one-liner">智能体不是玄学，它就是一个会调用大模型的程序。' +
                  '整个项目的灵魂只有一个方法签名。</div>' +
                '<div class="section-label">一句话读懂本项目</div>' +
                '<div class="code-block">public interface Agent {\n' +
                '    // 智能体最小契约：输入一句话，输出一句话\n' +
                '    String chat(String input);\n}</div>' +
                '<div class="section-label">核心公式</div>' +
                '<div class="one-liner">智能体 = 大模型（大脑）+ 工具（手脚）+ ' +
                  '记忆（延续）+ 循环（节拍）+ 工程化（兜底）。' +
                  '26 个场景，就是这个公式逐项展开的过程。</div>' +
                '<div class="section-label">26 个场景的演进地图</div>' +
                '<table style="width:100%;border-collapse:collapse;font-size:11.5px">' +
                  '<thead><tr style="background:var(--bg)">' +
                    '<th style="text-align:left;padding:5px 7px;border-bottom:1px solid var(--line)">场景</th>' +
                    '<th style="text-align:left;padding:5px 7px;border-bottom:1px solid var(--line)">接口类</th>' +
                    '<th style="text-align:left;padding:5px 7px;border-bottom:1px solid var(--line)">新增能力</th>' +
                  '</tr></thead><tbody>' +
                  L.scenarios.map(function (s) {
                      return '<tr>' +
                        '<td style="padding:4px 7px;border-bottom:1px dashed var(--line-soft)">' +
                          esc(s.num) + ' ' + esc(s.title) + '</td>' +
                        '<td style="padding:4px 7px;border-bottom:1px dashed var(--line-soft);' +
                          'font-family:var(--mono);color:var(--accent,#9a4a1e)">' + esc(s.cls) + '</td>' +
                        '<td style="padding:4px 7px;border-bottom:1px dashed var(--line-soft);' +
                          'color:var(--muted)">' + esc(s.new || '') + '</td>' +
                      '</tr>';
                  }).join('') +
                '</tbody></table>';
            switchPane();
            return;
        }

        // 单场景文章
        fetch('/api/learn/article/' + encodeURIComponent(stepId))
            .then(function (r) { return r.json(); })
            .then(function (d) {
                var a = d.article || {};
                var m = d.meta || {};
                var html = '<h1>' + esc(a.headline || m.title || '') + '</h1>';
                if (a.oneLiner) {
                    html += '<div class="one-liner">' + esc(a.oneLiner) + '</div>';
                }
                html += '<div class="section-label">原理</div>';
                html += '<div class="prose">' + esc(a.body || '（暂无内容）') + '</div>';
                if (a.code) {
                    html += '<div class="section-label">代码骨架</div>';
                    html += '<div class="code-block">' + esc(a.code) + '</div>';
                }
                html += '<div class="article-meta">' +
                    '<span class="tag">接口类 <b>' + esc(m.cls || '') + '</b></span>' +
                    '<span class="tag">新增 <b>' + esc(m.new || '') + '</b></span>' +
                    '<span class="tag">分组 <b>' + esc(m.group || '') + '</b></span>' +
                    '</div>';
                body.innerHTML = html;
            })
            .catch(function () {
                body.innerHTML = '<div class="learn-empty">文章加载失败</div>';
            });

        switchPane();
    }

    function renderSeqPane() {
        // 复用现有 Seq.render：把最后一个 turn 的 seq 画出来
        var wrap = document.getElementById('seqWrap');
        if (!wrap) return;
        if (!L.lastSeq || !L.lastSeq.length) {
            wrap.innerHTML = '<div class="seq-empty">发一条消息，这里会画出<br>' +
                             '模型 → 工具 → 观察 的执行动线</div>';
            var lg = document.getElementById('seqLegend');
            if (lg) lg.hidden = true;
            return;
        }
        var width = Math.max(360, wrap.clientWidth || 420);
        Seq.render(wrap, L.lastSeq, { width: width });
        var legend = document.getElementById('seqLegend');
        if (legend) legend.hidden = false;
        var badge = document.getElementById('loopBadge');
        if (badge) {
            var loops = Math.max.apply(null, L.lastSeq.map(function (s) { return s.loop || 0; }));
            badge.textContent = 'loop:' + (loops || 0);
        }
    }

    /* ==================== 发送 ==================== */

    function send() {
        var text = dom.input.value.trim();
        if (!text || L.busy || !L.currentId) {
            if (!L.currentId) toast('先在左侧选择一个场景');
            return;
        }

        var stepId = L.currentId;
        L.busy = true;
        dom.sendBtn.disabled = true;
        dom.input.value = '';
        dom.input.style.height = 'auto';
        // 场景已激活，占位符改成「继续提问」
        dom.input.placeholder = '继续提问 · Enter 发送';

        // 追加用户消息
        var turnsWrap = $('turnsWrap');
        var emptyHint = turnsWrap && turnsWrap.querySelector('.learn-empty');
        if (emptyHint) emptyHint.remove();

        var holder = document.createElement('div');
        if (turnsWrap) turnsWrap.appendChild(holder);
        var prevRoot = dom.chatInner;
        Chat.setRoot(holder);

        Chat.user(text);
        var typingEl = Chat.typing();

        var shell = null;
        var seq = [];

        function ensureAgent() {
            if (!shell) {
                if (typingEl && typingEl.parentNode) typingEl.remove();
                shell = Chat.agentShell();
                // 学习模式的标签用 TOYAGENT
                var tag = shell.wrap.querySelector('.role-tag');
                if (tag) tag.textContent = 'TOYAGENT';
            }
            return shell;
        }

        L.stream = API.learnStream(
            { stepId: stepId, message: text },
            {
                onEvent: function (type, d) {
                    switch (type) {
                        case 'learn.step':
                            seq.push({ lane: d.lane, kind: d.kind, label: d.label,
                                       detail: d.detail, loop: d.loop || 0 });
                            L.lastSeq = seq.slice();
                            break;

                        case 'model.delta':
                            Chat.agentAppend(ensureAgent(), d.text || '');
                            break;

                        case 'learn.pending':
                            // 先记下，turn.end 时统一渲染
                            break;

                        case 'model.error':
                            if (typingEl && typingEl.parentNode) typingEl.remove();
                            Chat.agent('场景出错：' + (d.detail || ''), 0, 0, 'ToyAgent');
                            break;

                        case 'turn.end':
                            if (typingEl && typingEl.parentNode) typingEl.remove();
                            if (shell) {
                                Chat.agentFinalize(shell, d.answer, d.tokens, d.ms, 'ToyAgent');
                            } else {
                                Chat.agent(d.answer, d.tokens, d.ms, 'ToyAgent');
                            }
                            // 执行轨迹时间线
                            if (d.seq && d.seq.length) {
                                renderSteps(holder, d.seq);
                                L.lastSeq = d.seq;
                                renderSeqPane();
                            }
                            // 挂起态
                            if (d.pending) renderPending(holder, d.pending, stepId);

                            // 记录本轮
                            if (!L.turns[stepId]) L.turns[stepId] = [];
                            L.turns[stepId].push({
                                input: text, answer: d.answer, seq: d.seq || [],
                                ms: d.ms, tokens: d.tokens, pending: d.pending,
                                compaction: d.compaction, context: d.context
                            });
                            // 首轮后折叠示例 chips
                            collapseSamples();
                            // 面板随本轮数据刷新（压缩水位 / 上下文 / 时序）
                            renderLearnPanels();
                            break;
                    }
                },

                onDone: function (d) {
                    Chat.setRoot(prevRoot);
                    L.busy = false;
                    dom.sendBtn.disabled = false;
                    dom.input.focus();
                    Chat.scroll(true);
                },

                onError: function (err) {
                    if (typingEl && typingEl.parentNode) typingEl.remove();
                    Chat.agent('网络异常：' + (err.message || ''), 0, 0, 'ToyAgent');
                    Chat.setRoot(prevRoot);
                    L.busy = false;
                    dom.sendBtn.disabled = false;
                },

                onClose: function () {
                    if (L.busy) {
                        Chat.setRoot(prevRoot);
                        L.busy = false;
                        dom.sendBtn.disabled = false;
                    }
                }
            }
        );
    }

    function reset() {
        if (!L.currentId) { toast('总览页无需重置'); return; }
        fetch('/api/learn/reset/' + encodeURIComponent(L.currentId), { method: 'POST' })
            .then(function (r) { return r.json(); })
            .then(function () {
                L.turns[L.currentId] = [];
                L.lastSeq = [];
                openScene(L.currentId);
                toast('场景已重置');
            })
            .catch(function () { toast('重置失败'); });
    }

    /* ==================== 头部 / 状态 ==================== */

    function updateHeader(num, title, sub) {
        var h = document.querySelector('.header-title');
        if (h) h.innerHTML = '<b>' + esc(num) + ' ' + esc(title) + '</b> · ' + esc(sub || '');
    }

    function setMeta(a, b) {
        if (dom.metaCtx) dom.metaCtx.textContent = a || '';
        if (dom.metaTools) dom.metaTools.textContent = b || '';
    }

    /** 学习模式提示条：明确告诉学习者数据来自教学 Mock，不是真实世界。 */
    function ensureMockHint() {
        var bar = document.getElementById('learnMockHint');
        if (bar) return;
        var composer = document.querySelector('.composer-inner');
        if (!composer) return;
        bar = document.createElement('div');
        bar.id = 'learnMockHint';
        bar.className = 'learn-mock-hint';
        bar.innerHTML = '<span class="dot"></span>' +
            '教学 Mock 模式：工具返回的是预设数据，用于观察 Agent 的决策过程，不是真实查询。';
        composer.parentNode.insertBefore(bar, composer);
    }

    function removeMockHint() {
        var bar = document.getElementById('learnMockHint');
        if (bar) bar.remove();
    }

    function esc(s) {
        return String(s == null ? '' : s)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }

    function toast(msg) {
        if (global.App && global.App.toast) global.App.toast(msg);
    }

    /* ==================== 挂载 / 卸载 ==================== */

    function mount() {
        L.active = true;
        bind();
        if (dom.newSession) dom.newSession.style.display = 'none';

        if (!L.loaded) {
            if (dom.sessionList) {
                dom.sessionList.className = 'course-nav';
                dom.sessionList.innerHTML = '<div class="session-empty">加载课程中…</div>';
            }
            load().then(function () {
                if (!L.available) {
                    showUnavailable();
                    return;
                }
                renderOverview();
                // 首次加载完成后立刻用学习模式数据刷新三张观测卡，
                // 否则卡片上还挂着自由对话的「0 / 16 条 · 还差 17 条」。
                ensurePanelTabs();
                switchPane();
            });
        } else if (L.available) {
            if (L.currentId) openScene(L.currentId);
            else renderOverview();
            ensurePanelTabs();
            switchPane();
        } else {
            showUnavailable();
        }

        // 重置按钮改绑
        if (dom.resetBtn) {
            dom.resetBtn.onclick = reset;
            dom.resetBtn.title = '重建该场景实例（清空记忆与挂起态）';
        }
        // 输入框占位
        if (dom.input) dom.input.placeholder = '在左侧选择一个场景后即可对话 · Enter 发送';
        ensureMockHint();
    }

    function showUnavailable() {
        if (dom.chatInner) {
            dom.chatInner.innerHTML =
                '<div class="learn-unavailable">' +
                '<b>ToyAgent-Python 未就绪</b><br>' +
                '学习模式需要 ToyAgent-Python 仓库。请确认它存在于：<br>' +
                '<code>D:\\work\\ToyAgent-Python</code><br>' +
                '或用环境变量指定：<code>TOYAGENT_PY_PATH=/path/to/ToyAgent-Python</code>' +
                '</div>';
        }
        if (dom.sessionList) {
            dom.sessionList.className = 'course-nav';
            dom.sessionList.innerHTML = '<div class="session-empty">ToyAgent-Python 未就绪</div>';
        }
    }

    function unmount() {
        L.active = false;
        if (dom.newSession) dom.newSession.style.display = '';
        removeMockHint();
        var sg = document.querySelector('.session-group');
        if (sg) sg.style.display = '';
        var lm = document.getElementById('loadMore');
        if (lm) lm.style.display = '';
        if (dom.sessionList) dom.sessionList.className = 'session-list';
        if (dom.resetBtn) dom.resetBtn.onclick = null;

        // 关键：恢复顶部标题，否则会残留上一个学习场景的标题
        updateHeader('LoopHarness', '执行全程可见', '');
        document.querySelectorAll('.header-title').forEach(function (h) {
            h.innerHTML = '<b>LoopHarness</b> · 执行全程可见';
        });

        var tabs = document.getElementById('learnPanelTabs');
        if (tabs) tabs.remove();
        var art = document.getElementById('articlePane');
        if (art) art.remove();
        // 恢复三张观测卡显示
        document.querySelectorAll('.panel-scroll > .pcard').forEach(function (c) {
            c.style.display = '';
        });
        if (dom.input) dom.input.placeholder = '输入消息，Enter 发送 · Shift+Enter 换行';
    }

    global.Learn = {
        mount: mount,
        unmount: unmount,
        send: send,
        reset: reset,
        isBusy: function () { return L.busy; },
        isActive: function () { return !!L.active; },
        state: L,

        // 供全屏时序图取数：学习模式的时序存在 L.lastSeq，不是 App 的 S.seq。
        // 不暴露这里，全屏会去读 S.seq，显示上一个自由对话会话的残留动线。
        seq: function () { return (L.lastSeq || []).slice(); },
        loopCount: function () {
            return (L.lastSeq || []).reduce(function (m, s) {
                return Math.max(m, s.loop || 0);
            }, 0);
        }
    };
})(window);
