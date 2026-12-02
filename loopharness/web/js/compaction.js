/* ============================================================
   COMPACTION 上下文压缩 —— 水位 + 算法流程图 + 逐回合 sparkline
   ============================================================ */
(function (global) {
    'use strict';

    var THRESHOLD = 16;
    var KEEP = 6;

    function fmt(n) {
        if (n >= 1000) {
            var v = (n / 1000).toFixed(1);
            return (v.slice(-2) === '.0' ? v.slice(0, -2) : v) + 'K';
        }
        return String(n);
    }

    /**
     * updateWater(els, historyLen)
     * 更新水位进度条与提示文字。
     */
    function updateWater(els, historyLen) {
        var n = Math.max(0, historyLen || 0);
        var pct = Math.min(100, n / THRESHOLD * 100);

        // 超阈值后进度条满格，数字仍显示真实水位（让用户看见「已经超了」）
        els.waterEl.innerHTML = n + ' <span class="max">/ ' + THRESHOLD + ' 条</span>';
        els.fillEl.style.width = pct + '%';
        els.fillEl.classList.toggle('hot', n >= THRESHOLD);

        if (n >= THRESHOLD) {
            els.hintEl.innerHTML = '已超阈值（' + THRESHOLD + ' 条），本回合触发压缩';
        } else {
            // 触发条件是「严格超过阈值」，所以剩余量按到达阈值算，
            // 不要写 threshold - n + 1（会显示成 0/16 却「还差 17 条」，自相矛盾）
            els.hintEl.innerHTML = '还差 <b>' + (THRESHOLD - n) + '</b> 条到达阈值，超过即触发';
        }
    }

    /**
     * updatePlan(els, stats, executed)
     * stats: {before, old, keep, after} 或 null（未压缩时显示预演）
     */
    function updatePlan(els, stats, executed) {
        if (!stats) {
            // 未压缩：按当前水位预演
            els.beforeEl.textContent = '—';
            els.oldEl.textContent = '—';
            els.keepEl.textContent = '—';
            els.afterEl.textContent = '—';
            els.noteEl.innerHTML =
                '超阈值 → 把旧历史交给模型压成一条摘要、最近 6 条原样保留；' +
                '<b>数字为触发时的预演</b>。';
            return;
        }

        els.beforeEl.textContent = stats.before;
        els.oldEl.textContent = stats.old;
        els.keepEl.textContent = stats.keep;
        els.afterEl.textContent = stats.after;

        if (executed) {
            var mode = stats.mode === 'llm' ? '最近一次真实执行' : '摘要失败，已兜底截断';
            els.noteEl.innerHTML =
                '超阈值 → 把旧历史交给模型压成一条摘要、最近 6 条原样保留；' +
                '<b>数字为' + mode + '</b>。';
        } else {
            els.noteEl.innerHTML =
                '超阈值 → 把旧历史交给模型压成一条摘要、最近 6 条原样保留；' +
                '<b>数字为触发时的预演</b>。';
        }
    }

    /**
     * renderChart(svgEl, tipEl, points)
     * points: [{turn, tokens, compacted}]
     * 自绘折线（不引图表库）：绿实线 = 窗口 tokens，橙虚线 = 触发阈值。
     */
    function renderChart(svgEl, tipEl, points) {
        var W = 400, H = 70;
        // PAD_T 必须留够「当前值标签」的高度：标签写在峰值点上方，
        // 而峰值点的 py 就是 PAD_T。若 PAD_T 太小，标签会顶出视口被裁掉
        // （实测 y=3、字号渲染后约 14px，上半截被 SVG 边缘切掉）。
        var PAD_L = 4, PAD_R = 4, PAD_T = 18, PAD_B = 12;
        // 标签基线的安全下限（viewBox 坐标系）。字号 8 的升部约 6.5 单位，
        // 取 12 给足余量，保证文字整块落在视口内。
        var LABEL_MIN_Y = 12;

        if (!points || !points.length) {
            svgEl.innerHTML = '<text class="chart-label" x="200" y="38" text-anchor="middle">' +
                              '暂无回合数据</text>';
            return;
        }

        var maxTok = Math.max.apply(null, points.map(function (p) { return p.tokens; }).concat([1000]));
        var n = points.length;

        function px(i) {
            if (n === 1) return (W - PAD_L - PAD_R) / 2 + PAD_L;
            return PAD_L + (W - PAD_L - PAD_R) * i / (n - 1);
        }
        function py(v) {
            var h = H - PAD_T - PAD_B;
            return PAD_T + h - (v / maxTok) * h;
        }

        var out = [];

        // 基线
        out.push('<line class="chart-axis" x1="' + PAD_L + '" y1="' + (H - PAD_B) +
                 '" x2="' + (W - PAD_R) + '" y2="' + (H - PAD_B) + '"/>');

        // 面积
        var area = 'M' + px(0) + ' ' + (H - PAD_B);
        points.forEach(function (p, i) { area += ' L' + px(i) + ' ' + py(p.tokens); });
        area += ' L' + px(n - 1) + ' ' + (H - PAD_B) + ' Z';
        out.push('<path class="chart-area" d="' + area + '"/>');

        // 折线
        var line = '';
        points.forEach(function (p, i) {
            line += (i === 0 ? 'M' : 'L') + px(i) + ' ' + py(p.tokens) + ' ';
        });
        out.push('<path class="chart-line" d="' + line.trim() + '"/>');

        // 阈值虚线（按 maxTok 归一）
        var thrY = py(Math.min(maxTok, maxTok * 0.85));
        out.push('<line class="chart-thr" x1="' + PAD_L + '" y1="' + thrY +
                 '" x2="' + (W - PAD_R) + '" y2="' + thrY + '"/>');

        // 数据点
        points.forEach(function (p, i) {
            out.push('<circle class="chart-dot' + (p.compacted ? ' hot' : '') + '" ' +
                     'cx="' + px(i) + '" cy="' + py(p.tokens) + '" r="2.8" ' +
                     'data-i="' + i + '" data-tok="' + p.tokens + '" data-turn="' + p.turn + '"/>');
        });

        // 当前值标签：写在峰值点上方，但必须夹在视口内。
        // 右端用 text-anchor="end" 对齐；纵向取 max(LABEL_MIN_Y, py - 5)，
        // 峰值时 py === PAD_T === 18，减 5 得 13 > 12，天然不越界。
        var last = points[n - 1];
        var labelY = Math.max(LABEL_MIN_Y, py(last.tokens) - 5);
        out.push('<text class="chart-label" x="' + (W - PAD_R) + '" y="' + labelY +
                 '" text-anchor="end">' + fmt(last.tokens) + ' tok</text>');

        svgEl.innerHTML = out.join('');

        // hover tooltip
        if (tipEl) {
            svgEl.querySelectorAll('.chart-dot').forEach(function (dot) {
                dot.addEventListener('mouseenter', function () {
                    var turn = dot.getAttribute('data-turn');
                    var tok = dot.getAttribute('data-tok');
                    tipEl.textContent = '第 ' + turn + ' 回合 · ' + fmt(+tok) + ' tok';
                    tipEl.classList.add('show');
                    var r = dot.getBoundingClientRect();
                    var box = svgEl.parentElement.getBoundingClientRect();
                    tipEl.style.left = Math.max(0, r.left - box.left - 30) + 'px';
                    tipEl.style.top = Math.max(0, r.top - box.top - 26) + 'px';
                });
                dot.addEventListener('mouseleave', function () {
                    tipEl.classList.remove('show');
                });
            });
        }
    }

    global.CompactionView = {
        updateWater: updateWater,
        updatePlan: updatePlan,
        renderChart: renderChart,
        THRESHOLD: THRESHOLD,
        KEEP: KEEP
    };
})(window);
