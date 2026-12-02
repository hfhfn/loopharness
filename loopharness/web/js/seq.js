/* ============================================================
   SEQUENCE 执行时序图 —— 手绘 SVG，不用 mermaid
   为什么不用 mermaid：原版的视觉语言（黑色胶囊泳道头、薄荷绿
   节点框、圆角 loop 框、参数气泡）全都不是 mermaid 默认主题能
   做到的样子。要还原就得自己算坐标、自己画 path。

   布局算法（自顶向下累加 y）：
     1. 四条泳道 → x 坐标均分
     2. 每条消息 → 占一行 y，累加
     3. 同一轮内的消息归入一个 loop 框
     4. 最后按总高度出 viewBox，自适应容器宽度
   ============================================================ */
(function (global) {
    'use strict';

    var LANES = [
        { key: 'user', label: '用户' },
        { key: 'harness', label: 'Harness' },
        { key: 'model', label: '模型' },
        { key: 'tool', label: '工具' }
    ];

    var PAD_TOP = 8;        // 泳道头上方留白
    var PILL_H = 17;        // 胶囊高度
    var LANE_GAP = 26;      // 胶囊底到第一条消息
    var ROW = 30;           // 每条消息占的高度
    var NODE_H = 15;        // 节点框高度
    var PAD_BOTTOM = 16;
    var PAD_X = 12;

    var FONT = '-apple-system, "PingFang SC", "Microsoft YaHei", sans-serif';
    var MONO = '"SF Mono", "JetBrains Mono", Consolas, monospace';

    /* ---------------------------------------------------------------- 工具 */

    function esc(s) {
        return String(s == null ? '' : s)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;')
            .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    }

    /** 按视觉宽度截断（中文算 2 个单位） */
    function clip(s, maxUnits) {
        s = String(s == null ? '' : s)
            // 时序图是纯文本渲染，先剥掉 Markdown 标记，否则会显示字面 ** 和 `
            .replace(/\*\*([^*]*)\*\*/g, '$1')
            .replace(/`([^`]*)`/g, '$1')
            .replace(/^\s*#+\s*/gm, '')
            .replace(/^\s*[-*+]\s+/gm, '')
            .replace(/\s+/g, ' ')
            .trim();
        var w = 0, out = '';
        for (var i = 0; i < s.length; i++) {
            var c = s.charCodeAt(i);
            var u = (c > 0x2e80) ? 2 : 1;
            if (w + u > maxUnits) return out + '…';
            w += u;
            out += s.charAt(i);
        }
        return out;
    }

    function laneX(i, w) {
        // 四条泳道均分宽度，各取中心
        var usable = w - PAD_X * 2;
        return PAD_X + usable * (i + 0.5) / LANES.length;
    }

    /* ---------------------------------------------------------------- 主渲染 */

    /**
     * render(container, seq, opts)
     * seq: [{lane, kind, label, detail, loop}]
     * opts: {loopCount, width}
     */
    function render(container, seq, opts) {
        opts = opts || {};
        var width = opts.width || 460;

        if (!seq || !seq.length) {
            container.innerHTML = '<div class="seq-empty">发一条消息，这里会实时画出<br>' +
                '用户 → Harness → 模型 → 工具 的动线</div>';
            return;
        }

        // ---- 1. 规划：把 seq 转成绘图指令 ----
        var plan = layout(seq, width);
        var height = plan.height;

        // ---- 2. 出 SVG ----
        var svg = [];
        svg.push('<svg class="seq-svg" viewBox="0 0 ' + width + ' ' + height + '" ' +
                 'preserveAspectRatio="xMidYMid meet" xmlns="http://www.w3.org/2000/svg">');

        // 泳道头 + 生命线
        var pillW = Math.min(58, (width - PAD_X * 2) / LANES.length - 8);
        LANES.forEach(function (lane, i) {
            var x = laneX(i, width);
            svg.push('<rect class="seq-lane-pill" x="' + (x - pillW / 2) + '" y="' + PAD_TOP +
                     '" width="' + pillW + '" height="' + PILL_H + '" rx="' + (PILL_H / 2) + '"/>');
            svg.push('<text class="seq-lane-text" x="' + x + '" y="' + (PAD_TOP + PILL_H / 2 + 3.4) + '">' +
                     esc(lane.label) + '</text>');
            svg.push('<line class="seq-lifeline" x1="' + x + '" y1="' + (PAD_TOP + PILL_H + 3) +
                     '" x2="' + x + '" y2="' + (height - PAD_BOTTOM) + '"/>');
        });

        // loop 框（先画，让消息覆盖在上面）
        plan.loops.forEach(function (lp) {
            svg.push('<rect class="seq-loop" x="' + PAD_X + '" y="' + lp.y +
                     '" width="' + (width - PAD_X * 2) + '" height="' + lp.h + '"/>');
            svg.push('<text class="seq-loop-text" x="' + (PAD_X + 5) + '" y="' + (lp.y + lp.h - 4) + '">' +
                     'loop:' + lp.n + '</text>');
        });

        // 节点框（Harness 泳道）
        plan.nodes.forEach(function (n) {
            svg.push('<rect class="seq-node" x="' + (n.x - n.w / 2) + '" y="' + (n.y - NODE_H / 2) +
                     '" width="' + n.w + '" height="' + NODE_H + '" rx="5"/>');
            svg.push('<text class="seq-node-text" x="' + n.x + '" y="' + (n.y + 3.2) +
                     '" text-anchor="middle">' + esc(n.text) + '</text>');
        });

        // 参数气泡
        plan.params.forEach(function (p) {
            svg.push('<rect class="seq-param" x="' + (p.x - p.w / 2) + '" y="' + (p.y - 7) +
                     '" width="' + p.w + '" height="14" rx="4"/>');
            svg.push('<text class="seq-param-text" x="' + p.x + '" y="' + (p.y + 3) +
                     '" text-anchor="middle">' + esc(p.text) + '</text>');
        });

        // 消息箭头
        plan.msgs.forEach(function (m) {
            var cls = m.kind === 'guard' ? 'seq-msg-guard' : (m.kind === 'return' ? 'seq-msg-return' : 'seq-msg-call');
            var acls = m.kind === 'guard' ? 'seq-arrow-guard' : (m.kind === 'return' ? 'seq-arrow-return' : 'seq-arrow-call');
            var lcls = m.kind === 'guard' ? 'seq-label-guard' : (m.kind === 'return' ? 'seq-label-return' : 'seq-label');

            svg.push('<line class="' + cls + '" x1="' + m.x1 + '" y1="' + m.y +
                     '" x2="' + m.x2 + '" y2="' + m.y + '"/>');

            // 箭头三角
            var dir = m.x2 > m.x1 ? 1 : -1;
            var ax = m.x2;
            svg.push('<path class="' + acls + '" d="M' + ax + ' ' + m.y +
                     ' L' + (ax - dir * 5) + ' ' + (m.y - 2.8) +
                     ' L' + (ax - dir * 5) + ' ' + (m.y + 2.8) + ' Z"/>');

            if (m.label) {
                // 标签居中放在连线上方 5px：既不被箭头压住，也不会溢出泳道
                var mid = (m.x1 + m.x2) / 2;
                var anchor = 'middle';
                var labelY = m.y - 5;

                // 极短连线（同泳道内）把标签挪到线外侧，否则会压住箭头三角
                if (Math.abs(m.x2 - m.x1) < 46) {
                    anchor = 'start';
                    mid = Math.max(m.x1, m.x2) + 6;
                }
                svg.push('<text class="' + lcls + '" x="' + mid + '" y="' + labelY +
                         '" text-anchor="' + anchor + '">' + esc(m.label) + '</text>');
            }
        });

        svg.push('</svg>');
        container.innerHTML = svg.join('');
    }

    /* ---------------------------------------------------------------- 布局 */

    function layout(seq, width) {
        var laneIdx = { user: 0, harness: 1, model: 2, tool: 3 };
        var msgs = [];
        var nodes = [];
        var params = [];
        var loops = [];

        var y = PAD_TOP + PILL_H + LANE_GAP;
        var loopStartY = null;
        var loopLastY = null;
        var curLoop = -1;

        // 关闭当前 loop 框：底边贴住本轮最后一条消息 + 10px 留白。
        // 不能用「下一条消息的 y」当底边 —— 那会正好压在下一条的标签上。
        function closeLoop() {
            if (loopStartY !== null && curLoop > 0) {
                loops.push({ y: loopStartY, h: (loopLastY + 10) - loopStartY, n: curLoop });
            }
            loopStartY = null;
            loopLastY = null;
            curLoop = -1;
        }

        seq.forEach(function (s) {
            var from = laneIdx[s.lane];
            if (from === undefined) from = 1;

            var thisLoop = s.loop || 0;

            // loop 值变化：关闭旧的，开新的
            if (thisLoop !== curLoop) {
                closeLoop();
                if (thisLoop > 0) {
                    curLoop = thisLoop;
                    // 框顶比第一条消息的标签再高一点，避免压住文字
                    loopStartY = y - 15;
                }
            }

            if (s.kind === 'note' || s.kind === 'guard') {
                var nx = laneX(1, width);
                var text = clip(s.label, 26);
                var w = Math.min(width - PAD_X * 2 - 8, textUnits(text) * 4.9 + 12);
                nodes.push({ x: nx, y: y, w: w, text: text });
                if (thisLoop > 0) loopLastY = y;
                y += ROW * 0.86;
                return;
            }

            if (s.kind === 'call') {
                var toLane = (from === 1) ? 2 : 3;
                msgs.push({
                    x1: laneX(from, width),
                    x2: laneX(toLane, width),
                    y: y,
                    kind: 'call',
                    label: clip(s.label, 18)
                });
                if (thisLoop > 0) loopLastY = y;

                // 工具调用：参数气泡画在箭头下方，避开标签
                if (toLane === 3 && s.detail) {
                    var pt = clip(s.detail, 14);
                    params.push({
                        x: laneX(3, width),
                        y: y + 9,
                        w: Math.min(width / 4 - 4, textUnits(pt) * 4.3 + 7),
                        text: pt
                    });
                    y += 9;
                }
                y += ROW;
                return;
            }

            if (s.kind === 'return') {
                var fromL = (from === 3) ? 3 : 2;
                msgs.push({
                    x1: laneX(fromL, width),
                    x2: laneX(1, width),
                    y: y,
                    kind: 'return',
                    label: clip(s.detail || s.label, 20)
                });
                if (thisLoop > 0) loopLastY = y;
                y += ROW;
                return;
            }

            y += ROW * 0.7;
        });

        closeLoop();

        return {
            msgs: msgs,
            nodes: nodes,
            params: params,
            loops: loops,
            height: Math.max(y + PAD_BOTTOM, 96)
        };
    }

    /** 粗略估算文字视觉宽度（单位数） */
    function textUnits(s) {
        var w = 0;
        for (var i = 0; i < s.length; i++) {
            w += s.charCodeAt(i) > 0x2e80 ? 2 : 1;
        }
        return w;
    }

    /* ---------------------------------------------------------------- 导出 */

    global.Seq = {
        render: render,
        /** 导出当前容器里的 SVG 为可独立打开的文件 */
        toSvgString: function (container) {
            var svg = container.querySelector('svg');
            if (!svg) return null;
            var clone = svg.cloneNode(true);
            clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
            clone.setAttribute('width', svg.viewBox.baseVal.width);
            clone.setAttribute('height', svg.viewBox.baseVal.height);

            // 内联关键样式（导出的 SVG 拿不到页面 CSS）
            var style = document.createElementNS('http://www.w3.org/2000/svg', 'style');
            style.textContent = [
                '.seq-lane-pill{fill:#1f2328}',
                '.seq-lane-text{fill:#fff;font-size:9.5px;font-weight:600;text-anchor:middle;font-family:' + FONT + '}',
                '.seq-lifeline{stroke:#dedcd4;stroke-width:1;stroke-dasharray:3 4}',
                '.seq-node{fill:#eaf4ef;stroke:#2e8b6a;stroke-width:1}',
                '.seq-node-text{fill:#2e8b6a;font-size:9px;font-weight:600;font-family:' + FONT + '}',
                '.seq-msg-call{stroke:#26282b;stroke-width:1.3;fill:none}',
                '.seq-msg-return{stroke:#2e8b6a;stroke-width:1.3;fill:none;stroke-dasharray:4 3}',
                '.seq-msg-guard{stroke:#d0453f;stroke-width:1.3;fill:none}',
                '.seq-arrow-call{fill:#26282b}',
                '.seq-arrow-return{fill:#2e8b6a}',
                '.seq-arrow-guard{fill:#d0453f}',
                '.seq-label{font-size:8.5px;fill:#3c4043;font-family:' + FONT + '}',
                '.seq-label-return{fill:#2e8b6a}',
                '.seq-label-guard{fill:#d0453f}',
                '.seq-param{fill:#f1f0ea;stroke:#e6e5e0;stroke-width:.8}',
                '.seq-param-text{font-size:8px;fill:#3c4043;font-family:' + MONO + '}',
                '.seq-loop{fill:none;stroke:#e6e5e0;stroke-width:1}',
                '.seq-loop-text{font-size:8px;fill:#a3a6a2;font-family:' + MONO + '}'
            ].join('');
            clone.insertBefore(style, clone.firstChild);
            clone.setAttribute('style', 'background:#fff');

            return new XMLSerializer().serializeToString(clone);
        }
    };
})(window);
