/* ============================================================
   app.js —— 编排层
   负责：会话管理 / SSE 事件分发 / 三个面板的联动 / 交互细节
   ============================================================ */
(function () {
    'use strict';

    /* ==================== 状态 ==================== */

    var S = {
        sessionId: null,
        sessions: [],
        busy: false,
        stream: null,
        model: { name: 'mock', mode: 'mock' },
        seq: [],            // 当前回合的时序节点
        loopCount: 0,
        chart: [],          // [{turn, tokens, compacted}]
        turnIndex: 0,
        pendingTools: {},   // callId -> 工具卡 handle
        approvalCard: null
    };

    /* ==================== DOM ==================== */

    var $ = function (id) { return document.getElementById(id); };

    var dom = {
        chatArea: $('chatArea'),
        chatInner: $('chatInner'),
        input: $('input'),
        sendBtn: $('sendBtn'),
        resetBtn: $('resetBtn'),
        newSession: $('newSession'),
        sessionList: $('sessionList'),
        sessionCount: $('sessionCount'),
        loadMore: $('loadMore'),
        metaCtx: $('metaCtx'),
        metaTools: $('metaTools'),
        modelName: $('modelName'),
        modelBadge: $('modelBadge'),
        modelLink: $('modelLink'),
        // 面板
        seqWrap: $('seqWrap'),
        seqLegend: $('seqLegend'),
        loopBadge: $('loopBadge'),
        ctxTotal: $('ctxTotal'),
        ctxBar: $('ctxBar'),
        ctxList: $('ctxList'),
        ctxNote: $('ctxNote'),
        compWater: $('compWater'),
        compFill: $('compFill'),
        compHint: $('compHint'),
        compBefore: $('compBefore'),
        compOld: $('compOld'),
        compKeep: $('compKeep'),
        compAfter: $('compAfter'),
        compNote: $('compNote'),
        compChartSvg: $('compChartSvg'),
        chartTip: $('chartTip'),
        // 弹窗
        seqFullscreenModal: $('seqFullscreenModal'),
        fsSeqWrap: $('fsSeqWrap'),
        fsLoopBadge: $('fsLoopBadge'),
        modelModal: $('modelModal'),
        toast: $('toast')
    };

    var ctxEls = {
        totalEl: dom.ctxTotal,
        barEl: dom.ctxBar,
        listEl: dom.ctxList,
        noteEl: dom.ctxNote
    };

    var compEls = {
        waterEl: dom.compWater,
        fillEl: dom.compFill,
        hintEl: dom.compHint,
        beforeEl: dom.compBefore,
        oldEl: dom.compOld,
        keepEl: dom.compKeep,
        afterEl: dom.compAfter,
        noteEl: dom.compNote
    };

    /* ==================== 工具函数 ==================== */

    function toast(msg) {
        dom.toast.textContent = msg;
        dom.toast.hidden = false;
        clearTimeout(toast._t);
        toast._t = setTimeout(function () { dom.toast.hidden = true; }, 2200);
    }

    /* ==================== 模式切换 ==================== */

    var MODE_KEY = 'th-mode';
    var currentMode = 'harness';

    function setMode(mode, silent) {
        if (mode === currentMode && !silent) return;
        currentMode = mode;
        localStorage.setItem(MODE_KEY, mode);

        document.querySelectorAll('.mode-tab').forEach(function (t) {
            t.classList.toggle('active', t.dataset.mode === mode);
        });

        if (mode === 'learn') {
            Learn.mount();
        } else {
            Learn.unmount();
            // 回到自由对话：重建会话视图
            Chat.clear();
            resetPanels();
            var saved = localStorage.getItem('th-session');
            refreshSessions().then(function () {
                if (saved && S.sessions.some(function (s) { return s.id === saved; })) {
                    S.sessionId = saved;
                    renderSessions();
                    loadSession(saved);
                } else {
                    Chat.emptyState(pickSample);
                }
            });
        }
    }

    function initModeSwitch() {
        var sw = document.getElementById('modeSwitch');
        if (!sw) return;
        sw.addEventListener('click', function (e) {
            var t = e.target.closest('.mode-tab');
            if (!t) return;
            if (Learn.isBusy() || S.busy) { toast('当前还有任务在执行'); return; }
            setMode(t.dataset.mode);
        });
        // 恢复上次模式
        var saved = localStorage.getItem(MODE_KEY);
        if (saved === 'learn') {
            setMode('learn', true);
        }
    }

    /* ==================== 主题 ==================== */

    function initTheme() {
        var saved = localStorage.getItem('th-theme') || 'paper';
        document.documentElement.dataset.theme = saved;
        document.querySelectorAll('.theme-dot').forEach(function (d) {
            d.classList.toggle('active', d.dataset.theme === saved);
            d.addEventListener('click', function () {
                var t = d.dataset.theme;
                document.documentElement.dataset.theme = t;
                localStorage.setItem('th-theme', t);
                document.querySelectorAll('.theme-dot').forEach(function (x) {
                    x.classList.toggle('active', x === d);
                });
                // 时序图颜色取自 CSS 变量，切主题后重绘
                renderSeq();
            });
        });
    }

    /* ==================== 右栏：SEQUENCE ==================== */

    function renderSeq() {
        if (!S.seq.length) {
            dom.seqLegend.hidden = true;
            return;
        }
        var width = Math.max(360, dom.seqWrap.clientWidth || 460);
        Seq.render(dom.seqWrap, S.seq, { width: width });
        dom.seqLegend.hidden = false;
        dom.loopBadge.textContent = 'loop:' + S.loopCount;
        dom.fsLoopBadge.textContent = 'loop:' + S.loopCount;
    }

    function renderSeqFullscreen() {
        // 全屏必须尊重当前模式：学习模式下时序存在 Learn 的 lastSeq 里，
        // 直接读 S.seq 会显示上一个自由对话会话的残留动线（用户报过此 bug）。
        var inLearn = typeof Learn !== 'undefined' && Learn.isActive && Learn.isActive();
        var seq = inLearn ? Learn.seq() : S.seq;
        var loops = inLearn ? Learn.loopCount() : S.loopCount;

        dom.fsLoopBadge.textContent = 'loop:' + loops;

        if (!seq || !seq.length) {
            dom.fsSeqWrap.innerHTML =
                '<div class="seq-empty">还没有执行动线。<br>' +
                '发一条消息后，这里会画出模型 → 工具 → 观察的完整路径。</div>';
            return;
        }

        // 注意：Seq.render 的所有几何与字号都是 viewBox 单位，SVG 会铺满容器。
        // 所以传 width = 实际像素时，全屏只是把泳道拉宽，字号一点没变（读起来仍很小）。
        // 全屏想要的是「整体放大」，因此传入一个较小的逻辑宽度，让 viewBox 等比缩放。
        var avail = Math.min(1100, window.innerWidth - 120);
        var scale = 1.9;                              // 期望放大倍数
        var logical = Math.round(avail / scale);
        logical = Math.max(520, Math.min(720, logical));   // 太窄会挤，太宽等于没放大

        Seq.render(dom.fsSeqWrap, seq, { width: logical });
    }

    /* ==================== 右栏：CONTEXT ==================== */

    function renderContext(ctx) {
        ContextView.render(ctxEls, ctx);
        if (ctx) {
            dom.metaCtx.textContent = 'ctx ' + ctx.msgCount + ' msgs';
            dom.metaTools.textContent = 'tools ' + ctx.toolCount;
        }
    }

    /* ==================== 右栏：COMPACTION ==================== */

    function renderWatermark(n) {
        CompactionView.updateWater(compEls, n);
    }

    function renderCompaction(stats, executed) {
        CompactionView.updatePlan(compEls, stats, executed);
    }

    function pushChartPoint(tokens, compacted) {
        S.turnIndex += 1;
        S.chart.push({ turn: S.turnIndex, tokens: tokens, compacted: !!compacted });
        if (S.chart.length > 30) S.chart.shift();
        CompactionView.renderChart(dom.compChartSvg, dom.chartTip, S.chart);
    }

    /* ==================== 会话列表 ==================== */

    function renderSessions() {
        dom.sessionList.innerHTML = '';
        dom.sessionCount.textContent = S.sessions.length ? S.sessions.length : '';

        if (!S.sessions.length) {
            var e = document.createElement('div');
            e.className = 'session-empty';
            e.textContent = '还没有对话记录。点「新会话」或直接发消息开始。';
            dom.sessionList.appendChild(e);
            return;
        }

        S.sessions.forEach(function (s) {
            var item = document.createElement('div');
            item.className = 'session-item' + (s.id === S.sessionId ? ' active' : '');
            item.dataset.id = s.id;

            var dot = document.createElement('span');
            dot.className = 'dot';
            var title = document.createElement('span');
            title.className = 'title';
            title.textContent = s.title || '新对话';
            var del = document.createElement('button');
            del.className = 'del';
            del.textContent = '×';
            del.title = '删除会话';

            item.appendChild(dot);
            item.appendChild(title);
            item.appendChild(del);

            item.addEventListener('click', function (ev) {
                if (ev.target === del) return;
                switchSession(s.id);
            });

            del.addEventListener('click', function (ev) {
                ev.stopPropagation();
                API.delSession(s.id).then(function () {
                    if (s.id === S.sessionId) {
                        S.sessionId = null;
                        Chat.clear();
                        Chat.emptyState(pickSample);
                        resetPanels();
                    }
                    refreshSessions();
                });
            });

            dom.sessionList.appendChild(item);
        });
    }

    function refreshSessions() {
        return API.listSessions().then(function (r) {
            S.sessions = r.sessions || [];
            renderSessions();
        }).catch(function () { /* 静默 */ });
    }

    function switchSession(id) {
        if (S.busy) { toast('当前回合还在执行，稍等'); return; }
        S.sessionId = id;
        localStorage.setItem('th-session', id);
        renderSessions();
        loadSession(id);
    }

    function loadSession(id) {
        API.getSession(id).then(function (s) {
            Chat.clear();
            resetPanels();

            var turns = s.turns || [];
            if (!turns.length) {
                Chat.emptyState(pickSample);
                return;
            }

            S.chart = [];
            S.turnIndex = 0;

            turns.forEach(function (t) {
                Chat.user(t.input);
                if (t.compaction) Chat.compactBanner(t.compaction);
                Chat.agent(t.answer, t.tokens, t.ms, S.model.name);

                S.turnIndex += 1;
                S.chart.push({
                    turn: S.turnIndex,
                    tokens: (t.context && t.context.total) || t.tokens || 0,
                    compacted: !!t.compaction
                });
            });

            // 用最后一回合的观测数据填充右侧面板
            var last = turns[turns.length - 1];
            if (last.seq) {
                S.seq = last.seq;
                S.loopCount = last.loopCount || 0;
                renderSeq();
            }
            if (last.context) renderContext(last.context);
            if (last.compaction) renderCompaction(last.compaction, true);
            renderWatermark(s.history ? s.history.length : turns.length * 2);
            CompactionView.renderChart(dom.compChartSvg, dom.chartTip, S.chart);
            Chat.scroll(true);
        }).catch(function () {
            toast('加载会话失败');
        });
    }

    function newSession() {
        if (S.busy) { toast('当前回合还在执行'); return; }
        S.sessionId = null;
        localStorage.removeItem('th-session');
        Chat.clear();
        Chat.emptyState(pickSample);
        resetPanels();
        renderSessions();
    }

    function resetPanels() {
        S.seq = [];
        S.loopCount = 0;
        S.chart = [];
        S.turnIndex = 0;
        S.pendingTools = {};
        dom.seqWrap.innerHTML = '<div class="seq-empty">发一条消息，这里会实时画出<br>' +
                                '用户 → Harness → 模型 → 工具 的动线</div>';
        dom.seqLegend.hidden = true;
        renderContext(null);
        renderCompaction(null, false);
        renderWatermark(0);
        CompactionView.renderChart(dom.compChartSvg, dom.chartTip, []);
        dom.metaCtx.textContent = 'ctx 0 msgs';
    }

    /* ==================== 发送 ==================== */

    function pickSample(text) {
        dom.input.value = text;
        autoGrow();
        send();
    }

    function autoGrow() {
        dom.input.style.height = 'auto';
        dom.input.style.height = Math.min(dom.input.scrollHeight, 140) + 'px';
    }

    function send() {
        // 学习模式下转交给 Learn 模块
        if (currentMode === 'learn') {
            Learn.send();
            return;
        }

        var text = dom.input.value.trim();
        if (!text || S.busy) return;

        // 清空空态
        if (dom.chatInner.querySelector('.empty-state')) Chat.clear();

        S.busy = true;
        dom.sendBtn.disabled = true;
        dom.input.value = '';
        autoGrow();

        Chat.user(text);
        var typingEl = Chat.typing();

        // 本回合状态复位（但 chart 累积）
        S.seq = [];
        S.loopCount = 0;
        S.pendingTools = {};
        S.approvalCard = null;

        var agentShell = null;
        var pendingCompaction = null;

        function ensureAgent() {
            if (!agentShell) {
                if (typingEl && typingEl.parentNode) typingEl.remove();
                agentShell = Chat.agentShell();
            }
            return agentShell;
        }

        S.stream = API.chatStream(
            { sessionId: S.sessionId, message: text },
            {
                onEvent: function (type, d) {
                    switch (type) {
                        case 'session':
                            if (d.sessionId) {
                                S.sessionId = d.sessionId;
                                localStorage.setItem('th-session', d.sessionId);
                            }
                            break;

                        case 'turn.start':
                            break;

                        case 'guard.input':
                            S.seq.push({
                                lane: 'harness', kind: 'guard',
                                label: '输入守卫' + (d.ok ? ' ✓' : ' ✗'),
                                detail: d.detail || '', loop: 0
                            });
                            renderSeq();
                            break;

                        case 'guard.block':
                            if (typingEl && typingEl.parentNode) typingEl.remove();
                            Chat.guardBlock(d.detail || '输入被拦截');
                            break;

                        case 'context.build':
                            renderContext(d);
                            S.seq.push({
                                lane: 'harness', kind: 'note', label: '组装上下文',
                                detail: d.msgCount + ' msgs · ' + d.total + ' tok', loop: 0
                            });
                            renderSeq();
                            break;

                        case 'loop.step':
                            if (d.phase === 'model') {
                                S.loopCount = Math.max(S.loopCount, d.step);
                                S.seq.push({
                                    lane: 'harness', kind: 'call',
                                    label: '第' + d.step + '轮 调用',
                                    detail: '', loop: d.step
                                });
                                renderSeq();
                            }
                            break;

                        case 'model.delta':
                            Chat.agentAppend(ensureAgent(), d.text || '');
                            break;

                        case 'model.toolcalls':
                            (d.calls || []).forEach(function (c) {
                                var h = Chat.toolCard(c.name, c.args || {});
                                S.pendingTools[c.id] = h;
                                S.seq.push({
                                    lane: 'model', kind: 'call', label: c.name,
                                    detail: briefArgs(c.args), loop: S.loopCount
                                });
                            });
                            renderSeq();
                            break;

                        case 'model.final':
                            break;

                        case 'model.error':
                            if (typingEl && typingEl.parentNode) typingEl.remove();
                            Chat.agent('模型调用失败：' + (d.detail || ''), 0, 0, S.model.name);
                            break;

                        case 'tool.start':
                            if (!S.pendingTools[d.callId]) {
                                var hh = Chat.toolCard(d.name, d.args || {});
                                S.pendingTools[d.callId] = hh;
                            }
                            break;

                        case 'tool.end':
                            var handle = S.pendingTools[d.callId];
                            if (handle) Chat.toolDone(handle, d.ok, d.ms, d.result);
                            S.seq.push({
                                lane: 'tool', kind: 'return', label: '回填 ' + d.name,
                                detail: d.ok ? briefText(d.result) : '执行失败',
                                loop: S.loopCount
                            });
                            renderSeq();
                            break;

                        case 'approval.req':
                            if (typingEl && typingEl.parentNode) typingEl.remove();
                            S.approvalCard = Chat.approval(d, function (kind) {
                                API.approve(S.sessionId, d.callId, kind).catch(function () {
                                    toast('审批提交失败');
                                });
                            });
                            S.seq.push({
                                lane: 'harness', kind: 'guard', label: '请求批准',
                                detail: briefText(d.command), loop: S.loopCount
                            });
                            renderSeq();
                            break;

                        case 'approval.res':
                            S.seq.push({
                                lane: 'harness', kind: 'note',
                                label: d.decision === 'deny' ? '审批拒绝' : '审批通过',
                                detail: d.decision, loop: S.loopCount
                            });
                            renderSeq();
                            break;

                        case 'guard.tool':
                            if (typingEl && typingEl.parentNode) typingEl.remove();
                            Chat.guardBlock('工具守卫拦截 · ' + (d.name || '') + '：' + (d.detail || ''));
                            break;

                        case 'guard.fuse':
                            Chat.guardBlock(d.detail || '保险丝熔断');
                            break;

                        case 'guard.output':
                            S.seq.push({
                                lane: 'harness', kind: 'guard',
                                label: '输出守卫' + (d.ok ? ' ✓' : ' ✗'),
                                detail: d.detail || '', loop: 0
                            });
                            renderSeq();
                            break;

                        case 'compaction.plan':
                        case 'compaction':
                            pendingCompaction = d;
                            break;

                        case 'compaction.watermark':
                            renderWatermark(d.before || 0);
                            renderCompaction(d, false);
                            break;

                        case 'turn.end':
                            finalizeTurn(d, agentShell, typingEl);
                            agentShell = null;
                            break;
                    }
                },

                onDone: function (d) {
                    if (d.sessionId) {
                        S.sessionId = d.sessionId;
                        localStorage.setItem('th-session', d.sessionId);
                    }
                    if (pendingCompaction && pendingCompaction.executed) {
                        // 已在 turn.end 处理；这里兜底
                    }
                    S.busy = false;
                    dom.sendBtn.disabled = false;
                    dom.input.focus();
                    refreshSessions();
                },

                onError: function (err) {
                    if (typingEl && typingEl.parentNode) typingEl.remove();
                    Chat.agent('网络异常：' + (err.message || '无法连接服务'), 0, 0, S.model.name);
                    S.busy = false;
                    dom.sendBtn.disabled = false;
                },

                onClose: function () {
                    // 兜底：SSE 正常结束但没收到 done 时，也要解除 busy。
                    // 否则浏览器 6 连接上限被占满后，后续请求全部静默失败。
                    if (S.busy) {
                        if (typingEl && typingEl.parentNode) typingEl.remove();
                        S.busy = false;
                        dom.sendBtn.disabled = false;
                        dom.input.focus();
                        refreshSessions();
                    }
                }
            }
        );
    }

    function finalizeTurn(d, agentShell, typingEl) {
        if (typingEl && typingEl.parentNode) typingEl.remove();

        // 助手正文
        if (agentShell) {
            Chat.agentFinalize(agentShell, d.answer, d.tokens, d.ms, S.model.name);
        } else {
            Chat.agent(d.answer, d.tokens, d.ms, S.model.name);
        }

        // 压缩横幅（放在回答之后，因为它是本回合结束时的动作）
        if (d.compaction && d.compaction.executed) {
            Chat.compactBanner(d.compaction);
            renderCompaction(d.compaction, true);
            renderWatermark(d.compaction.after);
        }

        // 时序完整快照（比流式累积更准）
        if (d.seq && d.seq.length) {
            S.seq = d.seq;
            S.loopCount = d.loopCount || S.loopCount;
            renderSeq();
        }

        if (d.context) renderContext(d.context);

        pushChartPoint(
            (d.context && d.context.total) || d.tokens || 0,
            !!(d.compaction && d.compaction.executed)
        );
    }

    function briefArgs(args) {
        if (!args) return '';
        var keys = Object.keys(args);
        if (!keys.length) return '';
        var v = String(args[keys[0]]);
        return v.length > 24 ? v.slice(0, 24) + '…' : v;
    }

    function briefText(s) {
        if (!s) return '';
        var one = String(s).replace(/\s+/g, ' ').trim();
        return one.length > 40 ? one.slice(0, 40) + '…' : one;
    }

    /* ==================== 模型配置 ==================== */

    function loadModel() {
        return API.getModel().then(function (m) {
            S.model = m;
            // Mock 模式不把「mock」写进 UI —— 只在模型名后加一个轻标记，
            // 免得像调试信息。真模型就直接显示名字。
            dom.modelName.textContent = m.mode === 'mock' ? 'Mock 演示' : m.name;
            dom.modelBadge.title = m.mode === 'mock'
                ? '当前为内置 Mock 模型（点此配置真实模型）'
                : m.name + ' · ' + (m.baseUrl || '');
        }).catch(function () { /* 静默 */ });
    }

    function openModelModal() {
        API.getModel().then(function (m) {
            $('cfgBaseUrl').value = m.baseUrl || '';
            $('cfgApiKey').value = '';
            $('cfgApiKey').placeholder = m.hasKey ? '已配置（留空则保持不变）' : '留空表示继续用 Mock';
            $('cfgModel').value = m.mode === 'mock' ? '' : (m.name || '');
            $('modelStatus').textContent = '';
            dom.modelModal.classList.add('show');
        });
    }

    function closeModelModal() {
        dom.modelModal.classList.remove('show');
    }

    function initModelModal() {
        dom.modelLink.addEventListener('click', function (e) {
            e.preventDefault();
            openModelModal();
        });
        dom.modelBadge.addEventListener('click', openModelModal);
        $('modelClose').addEventListener('click', closeModelModal);

        $('testModelBtn').addEventListener('click', function () {
            var btn = this;
            btn.disabled = true;
            $('modelStatus').textContent = '正在测试…';
            API.testModel({
                baseUrl: $('cfgBaseUrl').value.trim(),
                apiKey: $('cfgApiKey').value.trim(),
                model: $('cfgModel').value.trim()
            }).then(function (r) {
                $('modelStatus').textContent = (r.ok ? '✓ 连接成功：' : '✗ 失败：') + r.message;
                $('modelStatus').style.color = r.ok ? 'var(--green)' : 'var(--red)';
            }).catch(function (e) {
                $('modelStatus').textContent = '✗ ' + e.message;
                $('modelStatus').style.color = 'var(--red)';
            }).finally(function () {
                btn.disabled = false;
            });
        });

        $('useMockBtn').addEventListener('click', function () {
            $('cfgBaseUrl').value = '';
            $('cfgApiKey').value = '';
            $('cfgModel').value = '';
            $('modelStatus').textContent = '已清空 —— 保存后回到 Mock 模式';
            $('modelStatus').style.color = 'var(--muted)';
        });

        $('saveModelBtn').addEventListener('click', function () {
            var btn = this;
            btn.disabled = true;
            API.saveModel({
                baseUrl: $('cfgBaseUrl').value.trim(),
                apiKey: $('cfgApiKey').value.trim(),
                model: $('cfgModel').value.trim()
            }).then(function (r) {
                S.model = r.model;
                dom.modelName.textContent = r.model.name + (r.model.mode === 'mock' ? ' (mock)' : '');
                closeModelModal();
                toast('已生效：' + r.model.name + (r.model.mode === 'mock' ? '（Mock）' : ''));
            }).catch(function (e) {
                toast('保存失败：' + e.message);
            }).finally(function () {
                btn.disabled = false;
            });
        });
    }

    /* ==================== 右栏交互 ==================== */

    function initPanel() {
        // 拖拽调宽
        var resizer = $('panelResizer');
        var dragging = false;

        resizer.addEventListener('mousedown', function (e) {
            dragging = true;
            e.preventDefault();
            document.body.style.cursor = 'col-resize';
            document.body.style.userSelect = 'none';
        });

        window.addEventListener('mousemove', function (e) {
            if (!dragging) return;
            var w = Math.min(720, Math.max(380, window.innerWidth - e.clientX));
            document.documentElement.style.setProperty('--panel-w', w + 'px');
            renderSeq();
        });

        window.addEventListener('mouseup', function () {
            if (!dragging) return;
            dragging = false;
            document.body.style.cursor = '';
            document.body.style.userSelect = '';
        });

        resizer.addEventListener('dblclick', function () {
            document.documentElement.style.setProperty('--panel-w', '500px');
            renderSeq();
        });

        // 全屏时序图
        $('seqFullscreen').addEventListener('click', function () {
            // 校验必须先按模式取数：学习模式的时序在 Learn.lastSeq，
            // 只查 S.seq 会让学习模式永远弹不出来（还错误提示"先发一条消息"）。
            var inLearn = typeof Learn !== 'undefined' && Learn.isActive && Learn.isActive();
            var seq = inLearn ? Learn.seq() : S.seq;
            if (!seq || !seq.length) { toast('先发一条消息'); return; }
            dom.seqFullscreenModal.classList.add('show');
            renderSeqFullscreen();
        });
        $('fsClose').addEventListener('click', function () {
            dom.seqFullscreenModal.classList.remove('show');
        });
        dom.seqFullscreenModal.addEventListener('click', function (e) {
            if (e.target === dom.seqFullscreenModal) {
                dom.seqFullscreenModal.classList.remove('show');
            }
        });

        // 下载 SVG
        $('seqDownload').addEventListener('click', function () {
            var str = Seq.toSvgString(dom.seqWrap);
            if (!str) { toast('还没有时序图'); return; }
            var blob = new Blob([str], { type: 'image/svg+xml;charset=utf-8' });
            var a = document.createElement('a');
            a.href = URL.createObjectURL(blob);
            a.download = 'loopharness-sequence-' + Date.now() + '.svg';
            a.click();
            setTimeout(function () { URL.revokeObjectURL(a.href); }, 2000);
            toast('已下载 SVG');
        });

        // 窗口缩放后重绘（SVG 宽度依赖容器）
        var rt;
        window.addEventListener('resize', function () {
            clearTimeout(rt);
            rt = setTimeout(renderSeq, 140);
        });
    }

    /* ==================== 输入交互 ==================== */

    function initComposer() {
        dom.input.addEventListener('input', autoGrow);

        dom.input.addEventListener('keydown', function (e) {
            if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
                e.preventDefault();
                send();
            }
        });

        dom.sendBtn.addEventListener('click', send);

        dom.resetBtn.addEventListener('click', function () {
            if (S.busy) { toast('当前回合还在执行'); return; }
            API.reset(S.sessionId).then(function () {
                Chat.clear();
                Chat.emptyState(pickSample);
                resetPanels();
                toast('已重置：记忆、历史、审批信任全部清空');
                refreshSessions();
            }).catch(function () {
                toast('重置失败');
            });
        });

        dom.newSession.addEventListener('click', newSession);

        // 快捷键
        window.addEventListener('keydown', function (e) {
            if (e.key === 'Escape') {
                dom.seqFullscreenModal.classList.remove('show');
                dom.modelModal.classList.remove('show');
            }
            if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
                e.preventDefault();
                dom.input.focus();
            }
        });
    }

    /* ==================== 启动 ==================== */

    function boot() {
        Chat.setRoot(dom.chatInner);
        Chat.bindScroll(dom.chatArea);

        // 暴露 toast 给 Learn 模块
        window.App = { toast: toast };

        initTheme();
        initComposer();
        initModelModal();
        initPanel();

        loadModel().then(function () {
            resetPanels();

            var saved = localStorage.getItem('th-session');
            refreshSessions().then(function () {
                if (saved && S.sessions.some(function (s) { return s.id === saved; })) {
                    S.sessionId = saved;
                    renderSessions();
                    loadSession(saved);
                } else {
                    Chat.emptyState(pickSample);
                }
                // 模式切换要在会话渲染之后初始化（学习模式会接管左栏）
                initModeSwitch();
            });
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', boot);
    } else {
        boot();
    }
})();
