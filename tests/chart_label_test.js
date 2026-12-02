/* ============================================================
   compaction.js 图表标签边界断言
   ------------------------------------------------------------
   回归场景：sparkline 的「当前值标签」写在峰值点上方。
   若 PAD_T 不够高，标签基线会贴近 y=0，字的上半截被 SVG 视口裁掉，
   表现为 "1.7K tok" 看起来残破（用户据此报过 bug）。

   这里不依赖浏览器，用假元素跑 renderChart，直接读生成的 SVG 字符串，
   断言标签的 y 坐标有足够余量。
   ============================================================ */
const fs = require('fs');
const path = require('path');

// --- 最小 DOM 垫片 ---
function FakeEl() {
    return {
        _html: '',
        set innerHTML(v) { this._html = v; },
        get innerHTML() { return this._html; },
        querySelectorAll() { return []; },
        classList: { add() {}, remove() {} },
        style: {},
        getBoundingClientRect() { return { left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0 }; },
        parentElement: null,
    };
}

global.window = global;
const src = fs.readFileSync(path.join(__dirname, '..', 'loopharness', 'web', 'js', 'compaction.js'), 'utf8');
eval(src);

let pass = 0, fail = 0;
function ck(name, cond, extra) {
    if (cond) { pass++; console.log('  PASS  ' + name); }
    else { fail++; console.log('  FAIL  ' + name + (extra ? '  → ' + extra : '')); }
}

// viewBox 高度 70，字号 8：基线至少要 ≥ 12 才不会被顶部裁掉
const MIN_Y = 12;

function run(points, label) {
    const svg = FakeEl();
    CompactionView.renderChart(svg, FakeEl(), points);
    const m = svg.innerHTML.match(/<text class="chart-label"[^>]*y="([\d.]+)"[^>]*>([^<]*)</);
    if (!m) { ck(label + ' 生成了标签', false, svg.innerHTML.slice(0, 120)); return; }
    const y = parseFloat(m[1]);
    ck(label + ' 标签 y ≥ ' + MIN_Y, y >= MIN_Y, 'y=' + y);
    ck(label + ' 标签在视口内', y <= 70, 'y=' + y);
    console.log('        y=' + y + '  text="' + m[2] + '"');
}

console.log('\n=== sparkline 当前值标签边界 ===');

// 1) 末轮就是峰值（曾经被裁的正是这个情形）
run([{ turn: 1, tokens: 500 }, { turn: 2, tokens: 1800 }, { turn: 3, tokens: 1700 }],
    '峰值在末轮');

// 2) 单调上升，末轮为最大值
run([{ turn: 1, tokens: 200 }, { turn: 2, tokens: 900 }, { turn: 3, tokens: 2600 }],
    '单调上升');

// 3) 单点
run([{ turn: 1, tokens: 1600 }], '单点');

// 4) 末轮远小于峰值（标签应落在中间，不被夹到顶）
run([{ turn: 1, tokens: 2600 }, { turn: 2, tokens: 120 }], '末轮低于峰值');
const svg4 = FakeEl();
CompactionView.renderChart(svg4, FakeEl(), [{ turn: 1, tokens: 2600 }, { turn: 2, tokens: 120 }]);
const y4 = parseFloat((svg4.innerHTML.match(/<text class="chart-label"[^>]*y="([\d.]+)"/) || [])[1]);
ck('末轮低于峰值时标签跟随实际值', y4 > MIN_Y, 'y=' + y4 + '（应大于下限 ' + MIN_Y + '）');

// 5) 空数据不崩
const svg5 = FakeEl();
CompactionView.renderChart(svg5, FakeEl(), []);
ck('空数据渲染占位文案', /暂无回合数据/.test(svg5.innerHTML), svg5.innerHTML.slice(0, 80));

console.log('\n  通过 ' + pass + ' / ' + (pass + fail) + '\n');
process.exit(fail ? 1 : 0);