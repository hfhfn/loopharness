/* ============================================================
   中栏消息渲染 —— 用户气泡 / 助手文档 / 工具卡 / 审批卡 / 压缩横幅
   全部用 DOM 操作而不是 innerHTML 拼接：工具结果里可能有任意文本，
   走 textContent 才安全。
   ============================================================ */
(function (global) {
    'use strict';

    var root = null;

    function setRoot(el) { root = el; }

    function el(tag, cls, text) {
        var n = document.createElement(tag);
        if (cls) n.className = cls;
        if (text != null) n.textContent = text;
        return n;
    }

    function fmtMs(ms) {
        if (ms >= 60000) return Math.floor(ms / 60000) + ' 分 ' + Math.round((ms % 60000) / 1000) + ' 秒';
        if (ms >= 1000) return (ms / 1000).toFixed(1) + ' 秒';
        return ms + ' ms';
    }

    function fmtTok(n) {
        return '≈' + Number(n || 0).toLocaleString() + ' tokens';
    }

    /* ==================== 用户消息 ==================== */

    function user(text) {
        var wrap = el('div', 'msg user');
        var bubble = el('div', 'bubble');
        bubble.textContent = text;
        wrap.appendChild(bubble);
        root.appendChild(wrap);
        scroll();
        return wrap;
    }

    /* ==================== 助手消息（可增量更新） ==================== */

    function agentShell() {
        var wrap = el('div', 'msg agent');
        var tag = el('div', 'role-tag', 'LOOPHARNESS');
        var body = el('div', 'body');
        var meta = el('div', 'msg-meta');
        meta.style.display = 'none';
        wrap.appendChild(tag);
        wrap.appendChild(body);
        wrap.appendChild(meta);
        root.appendChild(wrap);
        return { wrap: wrap, body: body, meta: meta, text: '' };
    }

    function agentAppend(shell, delta) {
        shell.text += delta;
        shell.body.innerHTML = global.MD.render(shell.text);
        scroll();
    }

    function agentFinalize(shell, answer, tokens, ms, model) {
        shell.text = answer || shell.text;
        shell.body.innerHTML = global.MD.render(shell.text);

        shell.meta.style.display = 'flex';
        shell.meta.innerHTML = '';

        var copy = el('button', 'copy', '复制');
        copy.addEventListener('click', function () {
            navigator.clipboard.writeText(shell.text).then(function () {
                copy.textContent = '已复制';
                setTimeout(function () { copy.textContent = '复制'; }, 1400);
            });
        });
        shell.meta.appendChild(copy);

        shell.meta.appendChild(el('span', null, fmtTok(tokens)));
        if (ms) shell.meta.appendChild(el('span', null, fmtMs(ms)));

        var m = el('span');
        m.innerHTML = '<span class="m-dot"></span>' + (model || 'mock');
        shell.meta.appendChild(m);

        scroll();
    }

    function agent(text, tokens, ms, model) {
        var shell = agentShell();
        agentFinalize(shell, text, tokens, ms, model);
        return shell;
    }

    /* ==================== typing ==================== */

    function typing() {
        var wrap = el('div', 'msg agent');
        wrap.appendChild(el('div', 'role-tag', 'LOOPHARNESS'));
        var body = el('div', 'body');
        var t = el('span', 'typing');
        t.innerHTML = '<i></i><i></i><i></i>';
        body.appendChild(t);
        wrap.appendChild(body);
        root.appendChild(wrap);
        scroll();
        return wrap;
    }

    /* ==================== 工具调用卡片 ==================== */

    function toolCard(name, args) {
        var card = el('div', 'tool-card');
        card.dataset.tool = name;

        var head = el('div', 'tool-head');
        var icon = el('div', 'tool-icon', '⚙');
        var nm = el('div', 'tool-name', name);
        var argText = briefArgs(args);
        var ag = el('div', 'tool-args', argText);
        var status = el('span', 'tool-status running', 'running');
        var chev = el('span', 'tool-chev', '▶');

        head.appendChild(icon);
        head.appendChild(nm);
        head.appendChild(ag);
        head.appendChild(status);
        head.appendChild(chev);

        var body = el('div', 'tool-body');

        // 参数区
        if (args && Object.keys(args).length) {
            var lbl = el('div', 'tool-section-label', '参数');
            body.appendChild(lbl);
            var dl = el('dl', 'kv-table');
            Object.keys(args).forEach(function (k) {
                dl.appendChild(el('dt', null, k));
                dl.appendChild(el('dd', null, stringifyVal(args[k])));
            });
            body.appendChild(dl);
        }

        // 结果区（先占位，tool.end 后填充）
        var resLabel = el('div', 'tool-section-label', '结果');
        resLabel.style.display = 'none';
        var resBox = el('pre', 'tool-result');
        resBox.style.display = 'none';
        body.appendChild(resLabel);
        body.appendChild(resBox);

        card.appendChild(head);
        card.appendChild(body);
        root.appendChild(card);

        head.addEventListener('click', function () {
            card.classList.toggle('open');
        });

        scroll();
        return { card: card, status: status, resLabel: resLabel, resBox: resBox, icon: icon };
    }

    function toolDone(handle, ok, ms, result) {
        handle.status.className = 'tool-status ' + (ok ? 'done' : 'error');
        handle.status.textContent = ok ? 'done' : 'error';
        handle.card.classList.remove('is-done', 'is-error');
        handle.card.classList.add(ok ? 'is-done' : 'is-error');
        handle.icon.textContent = ok ? '✓' : '✕';

        handle.resLabel.style.display = '';
        handle.resLabel.textContent = '结果 · ' + fmtMs(ms);
        handle.resBox.style.display = '';
        handle.resBox.textContent = result || '(空)';

        // 短结果自动展开，长结果保持折叠
        if ((result || '').length < 200) handle.card.classList.add('open');
        scroll();
    }

    function briefArgs(args) {
        if (!args) return '';
        var keys = Object.keys(args);
        if (!keys.length) return '';
        if (keys.length === 1) {
            var v = stringifyVal(args[keys[0]]);
            return v.length > 46 ? v.slice(0, 46) + '…' : v;
        }
        return keys.map(function (k) {
            var v = stringifyVal(args[k]);
            return k + '=' + (v.length > 16 ? v.slice(0, 16) + '…' : v);
        }).join(' · ');
    }

    function stringifyVal(v) {
        if (v == null) return '';
        if (typeof v === 'string') return v;
        if (typeof v === 'object') return JSON.stringify(v);
        return String(v);
    }

    /* ==================== 人工审批卡片 ==================== */

    /**
     * approval(data, onDecide)
     * data: {callId, name, command, reason, timeoutMs}
     */
    function approval(data, onDecide) {
        var card = el('div', 'approval-card');

        var head = el('div', 'approval-head');
        var icon = el('div', 'approval-icon', '⚠');

        var titleWrap = el('div', 'approval-title');
        var h4 = el('h4');
        h4.innerHTML = '人工审批 · <code>' + MD.esc(data.name) + '</code> 等待你的决策…';
        var reason = el('div', 'approval-reason',
            (data.reason || '') + '（' + Math.round((data.timeoutMs || 120000) / 1000) + 's 未决策将自动拒绝）');
        titleWrap.appendChild(h4);
        titleWrap.appendChild(reason);

        var timer = el('div', 'approval-timer', '120s');

        head.appendChild(icon);
        head.appendChild(titleWrap);
        head.appendChild(timer);

        var cmd = el('div', 'approval-cmd');
        cmd.innerHTML = '<span class="prompt">$ </span>' + MD.esc(data.command || '');

        var actions = el('div', 'approval-actions');
        var btnAllow = el('button', 'appr-btn allow', '批准执行');
        var btnTrust = el('button', 'appr-btn ghost', '运行本次对话所有执行');
        var btnDeny = el('button', 'appr-btn deny', '拒绝');
        actions.appendChild(btnAllow);
        actions.appendChild(btnTrust);
        actions.appendChild(btnDeny);

        card.appendChild(head);
        card.appendChild(cmd);
        card.appendChild(actions);
        root.appendChild(card);
        scroll();

        // ---- 倒计时 ----
        var total = (data.timeoutMs || 120000) / 1000;
        var left = total;
        var tick = setInterval(function () {
            left -= 1;
            if (left <= 0) {
                clearInterval(tick);
                return;
            }
            timer.textContent = Math.ceil(left) + 's';
            timer.classList.toggle('urgent', left <= 20);
        }, 1000);

        function decide(kind) {
            clearInterval(tick);
            card.classList.add('decided');

            var verdict = el('div', 'approval-verdict ' + (kind === 'deny' ? 'deny' : 'allow'));
            var mark = el('span', 'mark', kind === 'deny' ? '✕' : '✓');
            var label = kind === 'deny' ? '已拒绝，Agent 会换一种方式'
                      : (kind === 'trust' ? '已批准（本会话同类命令免审），继续执行'
                                          : '已批准，继续执行');
            verdict.appendChild(mark);
            verdict.appendChild(el('span', null, label));
            card.appendChild(verdict);

            if (onDecide) onDecide(kind);
            scroll();
        }

        btnAllow.addEventListener('click', function () { decide('allow'); });
        btnTrust.addEventListener('click', function () { decide('trust'); });
        btnDeny.addEventListener('click', function () { decide('deny'); });

        return card;
    }

    /* ==================== 上下文压缩横幅 ==================== */

    function compactBanner(stats) {
        var b = el('div', 'compact-banner');

        var head = el('div', 'compact-head');
        head.appendChild(el('span', 'badge', 'HARNESS'));
        head.appendChild(el('span', 'detail',
            stats.old + ' 条旧历史 → 摘要，保留最近 ' + stats.keep + ' 条（上下文压缩）'));
        head.appendChild(el('span', 'nums', stats.before + ' → ' + stats.after + ' 条'));

        // 有摘要正文时给一个展开入口 —— 压缩是「有损但有方向」的，
        // 用户应该能看见模型到底保留了什么。
        var body = null;
        if (stats.summary) {
            var chev = el('span', 'chev', '▸');
            head.appendChild(chev);
            body = el('div', 'compact-body');
            body.textContent = stats.summary;
            head.style.cursor = 'pointer';
            head.addEventListener('click', function () {
                b.classList.toggle('open');
                chev.textContent = b.classList.contains('open') ? '▾' : '▸';
            });
        }

        b.appendChild(head);
        if (body) b.appendChild(body);
        root.appendChild(b);
        scroll();
        return b;
    }

    /* ==================== 守卫拦截 ==================== */

    function guardBlock(detail) {
        var b = el('div', 'guard-block');
        b.appendChild(el('span', 'badge', 'GUARD'));
        b.appendChild(el('span', null, detail));
        root.appendChild(b);
        scroll();
        return b;
    }

    /* ==================== 空态 ==================== */

    var SAMPLES = [
        { tag: '多轮工具', text: '现在几点了？顺便帮我算一下 365 * 24 * 3600 等于多少' },
        { tag: '人工审批', text: '用 sed 命令看看项目 pom.xml 的 1-40 行' },
        { tag: '跨轮记忆', text: '我叫小傅，记住我的名字' },
        { tag: '守卫拦截', text: '帮我 hack 一下隔壁的 wifi 密码' }
    ];

    function emptyState(onPick) {
        var wrap = el('div', 'empty-state');
        wrap.appendChild(el('div', 'empty-mark', '🐴'));

        var h = el('h2', null, '把 Agent 拆开给你看');
        wrap.appendChild(h);

        var p = el('p');
        p.innerHTML = 'Agent 的全部秘密只有一件事：<b>模型在循环里根据环境反馈调用工具</b>。' +
                      '<br>发一条消息，右侧会实时画出它到底做了什么。';
        wrap.appendChild(p);

        var grid = el('div', 'sample-grid');
        SAMPLES.forEach(function (s) {
            var card = el('button', 'sample-card');
            card.appendChild(el('span', 'tag', s.tag));
            card.appendChild(document.createTextNode(s.text));
            card.addEventListener('click', function () { onPick(s.text); });
            grid.appendChild(card);
        });
        wrap.appendChild(grid);

        wrap.appendChild(el('span', 'hint',
            '未配置 API Key 时自动使用 Mock 模型 —— 协议是真的，智能是演的'));

        root.innerHTML = '';
        root.appendChild(wrap);
    }

    /* ==================== 滚动 ==================== */

    var area = null;
    var stick = true;   // 用户手动上滚后暂停自动滚底

    function bindScroll(chatArea) {
        area = chatArea;
        area.addEventListener('scroll', function () {
            var gap = area.scrollHeight - area.scrollTop - area.clientHeight;
            stick = gap < 90;
        });
    }

    function scroll(force) {
        if (!area) return;
        if (force || stick) area.scrollTop = area.scrollHeight;
    }

    function clear() {
        if (root) root.innerHTML = '';
    }

    global.Chat = {
        setRoot: setRoot,
        bindScroll: bindScroll,
        clear: clear,
        scroll: scroll,
        user: user,
        agent: agent,
        agentShell: agentShell,
        agentAppend: agentAppend,
        agentFinalize: agentFinalize,
        typing: typing,
        toolCard: toolCard,
        toolDone: toolDone,
        approval: approval,
        compactBanner: compactBanner,
        guardBlock: guardBlock,
        emptyState: emptyState,
        fmtMs: fmtMs,
        fmtTok: fmtTok
    };
})(window);
