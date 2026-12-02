const fs = require('fs');
const path = require('path');
global.window = global;
eval(fs.readFileSync(path.join(__dirname, '../loopharness/web/js/md.js'), 'utf8'));

const cases = [
  ['计算结果：**365 * 24 * 3600 = 31,536,000**。', '星号不能被当斜体吞掉'],
  ['这是 *斜体* 测试，还有 365 * 24 * 3600', '真斜体要生效，算式保留'],
  ['- 项目 A\n- 项目 B', '无序列表'],
  ['```bash\nls -la\n```', '代码块'],
  ['| a | b |\n|---|---|\n| 1 | 2 |', '表格'],
  ['> 引用一句话', '引用']
];

cases.forEach(([src, desc]) => {
  console.log('--- ' + desc);
  console.log('  IN : ' + JSON.stringify(src));
  console.log('  OUT: ' + MD.render(src).replace(/\n/g, '\\n'));
});
