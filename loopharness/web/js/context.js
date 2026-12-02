/* ============================================================
   CONTEXT 上下文构成 —— 堆叠条 + 拆账列表
   核心洞察：工具定义往往占掉上下文的一半以上。
   把它从 system 里拆出来单独算，才看得见这个事实。
   ============================================================ */
(function (global) {
    'use strict';

    var ORDER = ['system', 'tools', 'assistant', 'tool_result', 'user'];

    function fmt(n) {
        if (n >= 1000) {
            var v = (n / 1000).toFixed(1);
            return (v.slice(-2) === '.0' ? v.slice(0, -2) : v) + 'K';
        }
        return String(n);
    }

    function esc(s) {
        return String(s == null ? '' : s)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }

    /**
     * render({barEl, listEl, totalEl, noteEl}, ctx, opts)
     * ctx: {items:[{kind,label,count,tokens,pct}], total, msgCount, toolCount}
     * opts.order: 自定义类目顺序（学习模式用中文类目，不套自由对话的 5 类）
     * opts.note:  自定义说明文字
     */
    function render(els, ctx, opts) {
        opts = opts || {};
        if (!ctx || !ctx.items) {
            els.totalEl.innerHTML = '— <span class="unit">tok</span>';
            els.barEl.innerHTML = '';
            els.listEl.innerHTML = '';
            els.noteEl.textContent = '发送后这里会拆开这一回合的上下文预算。';
            return;
        }

        var items;
        if (opts.order) {
            // 自定义顺序：按传入的类目名取，取不到的类目按原顺序补在后面
            var byKind = {};
            ctx.items.forEach(function (i) { byKind[i.kind] = i; });
            items = opts.order.map(function (k) { return byKind[k]; }).filter(Boolean);
            ctx.items.forEach(function (i) {
                if (opts.order.indexOf(i.kind) === -1) items.push(i);
            });
        } else {
            items = ORDER.map(function (k) {
                return ctx.items.filter(function (i) { return i.kind === k; })[0];
            }).filter(Boolean);
        }

        // ---- 总量 ----
        els.totalEl.innerHTML = fmt(ctx.total) + ' <span class="unit">tok</span>';

        // ---- 堆叠条 ----
        var segs = items.filter(function (i) { return i.tokens > 0; }).map(function (i) {
            // flex-grow 用 token 数，小于 2% 的段给一个最小可见宽度
            var g = Math.max(i.tokens, ctx.total * 0.006);
            return '<div class="ctx-seg" data-kind="' + i.kind + '" ' +
                   'style="flex:' + g + ' 1 0" ' +
                   'title="' + esc(i.label) + ' ' + fmt(i.tokens) + ' tok (' + i.pct + '%)"></div>';
        });
        els.barEl.innerHTML = segs.join('');

        // ---- 拆账列表 ----
        var rows = items.map(function (i) {
            return '<div class="ctx-row" data-kind="' + i.kind + '">' +
                '<span class="ctx-dot"></span>' +
                '<span class="ctx-name">' + esc(i.label) +
                    '<span class="times">×' + i.count + '</span></span>' +
                '<span class="ctx-tokens">' + fmt(i.tokens) + '</span>' +
                '<span class="ctx-pct">' + i.pct + '%</span>' +
                '</div>';
        });
        els.listEl.innerHTML = rows.join('');

        // ---- 说明 ----
        els.noteEl.innerHTML = opts.note || (
            '本回合共 <b>' + ctx.msgCount + ' msgs</b> 发给模型。' +
            '粗估口径：CJK ≈ 1 字 1 token，其余 ≈ 4 字符 1 token；' +
            '工具清单常驻系统提示词，拆账归入「工具定义」。');
    }

    global.ContextView = { render: render, fmt: fmt };
})(window);
