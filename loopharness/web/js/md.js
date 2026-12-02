/* ============================================================
   迷你 Markdown 渲染
   只覆盖模型实际会输出的语法：标题、列表、加粗、行内码、
   代码块、引用、表格、分隔线、链接。
   不引第三方库 —— 一个 200 行的解析器比 30KB 的依赖更合适。
   ============================================================ */
(function (global) {
    'use strict';

    function esc(s) {
        return String(s == null ? '' : s)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;');
    }

    /**
     * 行内元素：代码 → 加粗 → 斜体 → 删除 → 链接
     *
     * 每一步的产物都换成占位符，最后统一还原。
     * 这样后一步不会看到前一步生成的 HTML（否则 `**365 * 24 * 3600**`
     * 加粗后残留的单个星号会被斜体规则误吃）。
     */
    function inline(text) {
        var out = esc(text);
        var stash = [];

        function hold(html) {
            stash.push(html);
            return '\u0000' + (stash.length - 1) + '\u0000';
        }

        // 行内代码
        out = out.replace(/`([^`\n]+)`/g, function (_, code) {
            return hold('<code>' + code + '</code>');
        });

        // 加粗：内容允许单个星号，但不允许出现 **
        out = out.replace(/\*\*((?:[^*]|\*(?!\*))+?)\*\*/g, function (_, inner) {
            return hold('<strong>' + inner + '</strong>');
        });

        // 斜体：* 两侧不能是空白（否则 `365 * 24 * 3600` 会被当成斜体）
        out = out.replace(/(^|[^*\w])\*(?![\s*])([^*\n]*[^\s*])\*(?![*\w])/g,
            function (_, pre, inner) {
                return pre + hold('<em>' + inner + '</em>');
            });

        // 删除线
        out = out.replace(/~~([^~\n]+)~~/g, function (_, inner) {
            return hold('<del>' + inner + '</del>');
        });

        // 链接
        out = out.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, function (_, label, url) {
            return hold('<a href="' + url + '" target="_blank" rel="noopener">' + label + '</a>');
        });

        // 还原（可能嵌套，循环几轮直到稳定）
        for (var i = 0; i < 3 && /\u0000\d+\u0000/.test(out); i++) {
            out = out.replace(/\u0000(\d+)\u0000/g, function (_, n) { return stash[+n]; });
        }
        return out;
    }

    function render(md) {
        if (!md) return '';
        var src = String(md).replace(/\r\n/g, '\n');
        var lines = src.split('\n');
        var html = [];
        var i = 0;

        while (i < lines.length) {
            var line = lines[i];

            // ---- 代码块 ----
            var fence = line.match(/^\s*```(\w*)\s*$/);
            if (fence) {
                var lang = fence[1];
                var buf = [];
                i++;
                while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) {
                    buf.push(lines[i]);
                    i++;
                }
                i++; // 跳过结束围栏
                html.push(
                    '<pre><code' + (lang ? ' class="lang-' + esc(lang) + '"' : '') + '>' +
                    esc(buf.join('\n')) + '</code></pre>'
                );
                continue;
            }

            // ---- 空行 ----
            if (!line.trim()) { i++; continue; }

            // ---- 分隔线 ----
            if (/^\s*([-*_])\1{2,}\s*$/.test(line)) {
                html.push('<hr>');
                i++;
                continue;
            }

            // ---- 标题 ----
            var h = line.match(/^(#{1,6})\s+(.*)$/);
            if (h) {
                var lv = h[1].length;
                html.push('<h' + lv + '>' + inline(h[2]) + '</h' + lv + '>');
                i++;
                continue;
            }

            // ---- 引用 ----
            if (/^\s*>\s?/.test(line)) {
                var q = [];
                while (i < lines.length && /^\s*>\s?/.test(lines[i])) {
                    q.push(lines[i].replace(/^\s*>\s?/, ''));
                    i++;
                }
                html.push('<blockquote>' + render(q.join('\n')) + '</blockquote>');
                continue;
            }

            // ---- 表格 ----
            if (/\|/.test(line) && i + 1 < lines.length && /^\s*\|?[\s:|-]+\|[\s:|-]*$/.test(lines[i + 1])) {
                var rows = [];
                var header = splitRow(line);
                i += 2;
                while (i < lines.length && /\|/.test(lines[i]) && lines[i].trim()) {
                    rows.push(splitRow(lines[i]));
                    i++;
                }
                var t = '<table><thead><tr>';
                header.forEach(function (c) { t += '<th>' + inline(c) + '</th>'; });
                t += '</tr></thead><tbody>';
                rows.forEach(function (r) {
                    t += '<tr>';
                    r.forEach(function (c) { t += '<td>' + inline(c) + '</td>'; });
                    t += '</tr>';
                });
                t += '</tbody></table>';
                html.push(t);
                continue;
            }

            // ---- 有序列表 ----
            if (/^\s*\d+\.\s+/.test(line)) {
                var ol = [];
                while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
                    ol.push(lines[i].replace(/^\s*\d+\.\s+/, ''));
                    i++;
                }
                html.push('<ol>' + ol.map(function (x) { return '<li>' + inline(x) + '</li>'; }).join('') + '</ol>');
                continue;
            }

            // ---- 无序列表 ----
            if (/^\s*[-*+]\s+/.test(line)) {
                var ul = [];
                while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
                    ul.push(lines[i].replace(/^\s*[-*+]\s+/, ''));
                    i++;
                }
                html.push('<ul>' + ul.map(function (x) { return '<li>' + inline(x) + '</li>'; }).join('') + '</ul>');
                continue;
            }

            // ---- 段落 ----
            var para = [];
            while (i < lines.length && lines[i].trim() &&
                   !/^\s*```/.test(lines[i]) &&
                   !/^#{1,6}\s/.test(lines[i]) &&
                   !/^\s*[-*+]\s+/.test(lines[i]) &&
                   !/^\s*\d+\.\s+/.test(lines[i]) &&
                   !/^\s*>\s?/.test(lines[i])) {
                para.push(lines[i]);
                i++;
            }
            if (para.length) {
                html.push('<p>' + inline(para.join(' ')) + '</p>');
            } else {
                i++; // 防御性推进，避免死循环
            }
        }
        return html.join('');
    }

    function splitRow(line) {
        return line.replace(/^\s*\|/, '').replace(/\|\s*$/, '')
            .split('|').map(function (c) { return c.trim(); });
    }

    global.MD = { render: render, esc: esc };
})(window);
