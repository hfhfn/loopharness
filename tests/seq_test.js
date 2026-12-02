/* 验证 seq.js 的 layout 分组与坐标 */
const fs = require('fs');
const path = require('path');
global.window = global;
eval(fs.readFileSync(path.join(__dirname, '../loopharness/web/js/seq.js'), 'utf8'));

// 后端真实产生的 seq（loop=3 场景）
const seq = [
  { lane: 'harness', kind: 'guard', label: '输入守卫 ✓', detail: '长度与安全检查通过', loop: 0 },
  { lane: 'harness', kind: 'note', label: '组装上下文', detail: '1 msgs · 1659 tok', loop: 0 },
  { lane: 'harness', kind: 'note', label: '跨轮记忆', detail: '空', loop: 0 },
  { lane: 'harness', kind: 'call', label: '第1轮 调用', detail: '', loop: 1 },
  { lane: 'model', kind: 'call', label: 'get_time', detail: '', loop: 1 },
  { lane: 'tool', kind: 'return', label: '回填 get_time', detail: '2026-11-29 11:45:03 星期日', loop: 1 },
  { lane: 'harness', kind: 'call', label: '第2轮 调用', detail: '', loop: 2 },
  { lane: 'model', kind: 'call', label: 'calculator', detail: '365*24*3600', loop: 2 },
  { lane: 'tool', kind: 'return', label: '回填 calculator', detail: '365*24*3600 = 31,536,000', loop: 2 },
  { lane: 'harness', kind: 'call', label: '第3轮 调用', detail: '', loop: 3 },
  { lane: 'model', kind: 'return', label: '最终文本流', detail: '现在是 2026-11-29...', loop: 3 },
  { lane: 'harness', kind: 'guard', label: '输出守卫 ✓', detail: '', loop: 0 }
];

// 通过 render 到假 DOM 来观察（直接调内部 layout 不方便，改成暴露出来）
const container = {
  innerHTML: '',
  querySelector: () => null,
  querySelectorAll: () => []
};
Seq.render(container, seq, { width: 460 });

// 从生成的 SVG 里抠出 loop 框
const loops = [...container.innerHTML.matchAll(/<rect class="seq-loop" x="([\d.]+)" y="([\d.]+)" width="[\d.]+" height="([\d.]+)"/g)]
  .map(m => ({ y: +m[2], h: +m[3] }));
const loopTexts = [...container.innerHTML.matchAll(/loop:(\d+)<\/text>/g)].map(m => +m[1]);

console.log('loop 框数量:', loops.length, ' 标签:', loopTexts);
loops.forEach((l, i) => console.log(`  loop:${loopTexts[i]}  y=${l.y.toFixed(1)}  h=${l.h.toFixed(1)}  bottom=${(l.y + l.h).toFixed(1)}`));

// 所有消息行的 y
const msgYs = [...container.innerHTML.matchAll(/<line class="seq-msg-\w+" x1="[\d.]+" y1="([\d.]+)"/g)].map(m => +m[1]);
console.log('\n消息行 y:', msgYs.map(y => y.toFixed(1)).join(', '));

// 标签的 y（y-4）
const labelYs = [...container.innerHTML.matchAll(/<text class="seq-label[^"]*" x="[\d.]+" y="([\d.]+)"/g)].map(m => +m[1]);
console.log('标签 y  :', labelYs.map(y => y.toFixed(1)).join(', '));

console.log('\n--- 检查：标签是否落在 loop 框边界上 ---');
loops.forEach((l, i) => {
  const hit = labelYs.filter(ly => Math.abs(ly - l.y) < 4 || Math.abs(ly - (l.y + l.h)) < 4);
  if (hit.length) console.log(`  loop:${loopTexts[i]} 边界 y=${l.y.toFixed(1)}/${(l.y + l.h).toFixed(1)} 与标签 ${hit.join(',')} 冲突`);
});
