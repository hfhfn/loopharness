/* ============================================================
   全屏时序图的取数分流断言
   ------------------------------------------------------------
   回归场景：学习模式下点「全屏」，弹出的却是上一个自由对话会话的动线。
   根因：renderSeqFullscreen() 写死读 S.seq，而学习模式的时序在 Learn.lastSeq。

   这是纯前端的模式分流，HTTP 层测试覆盖不到，所以在这里对源码做静态断言：
   一旦有人把分流删掉（改回只读 S.seq），这个测试立刻失败。
   ============================================================ */
const fs = require('fs');
const path = require('path');

const WEB = path.join(__dirname, '..', 'loopharness', 'web', 'js');
const app = fs.readFileSync(path.join(WEB, 'app.js'), 'utf8');
const learn = fs.readFileSync(path.join(WEB, 'learn.js'), 'utf8');

let pass = 0, fail = 0;
function ck(name, cond, extra) {
    if (cond) { pass++; console.log('  PASS  ' + name); }
    else { fail++; console.log('  FAIL  ' + name + (extra ? '  → ' + extra : '')); }
}

/** 取出 renderSeqFullscreen 函数体，避免匹配到别处 */
function bodyOf(src, fnName) {
    const i = src.indexOf('function ' + fnName + '(');
    if (i === -1) return '';
    // 从函数起点做花括号配平
    let depth = 0, started = false, out = '';
    for (let k = i; k < src.length; k++) {
        const c = src[k];
        out += c;
        if (c === '{') { depth++; started = true; }
        else if (c === '}') { depth--; if (started && depth === 0) break; }
    }
    return out;
}

console.log('\n=== 全屏时序图：模式分流 ===');

const fsBody = bodyOf(app, 'renderSeqFullscreen');
ck('renderSeqFullscreen 存在', fsBody.length > 0);
ck('引用了 Learn.seq()', /Learn\.seq\(\)/.test(fsBody), fsBody.slice(0, 120));
ck('保留了 S.seq 兜底（自由对话）', /S\.seq/.test(fsBody));
ck('按模式分流（isActive）', /isActive/.test(fsBody));
ck('没有无条件只读 S.seq',
   !/^\s*Seq\.render\([^)]*S\.seq[^)]*\)\s*;?\s*$/m.test(fsBody) || /inLearn/.test(fsBody));
ck('空态有提示文案', /seq-empty/.test(fsBody));
ck('全屏 loop 徽标跟随模式', /fsLoopBadge/.test(fsBody) && /loops/.test(fsBody));

console.log('\n=== Learn 对外接口 ===');

ck('暴露 isActive()', /isActive:\s*function/.test(learn));
ck('暴露 seq()', /seq:\s*function/.test(learn));
ck('暴露 loopCount()', /loopCount:\s*function/.test(learn));

console.log('\n=== active 状态切换 ===');

const mountBody = bodyOf(learn, 'mount');
const unmountBody = bodyOf(learn, 'unmount');
ck('mount 置 active = true', /L\.active\s*=\s*true/.test(mountBody));
ck('unmount 置 active = false', /L\.active\s*=\s*false/.test(unmountBody));

console.log('\n=== 点击校验：不能只查 S.seq ===');

// 曾出现的第二层 bug：打开弹窗前 if (!S.seq.length) 直接 return，
// 学习模式下 S.seq 为空 → 弹窗永远打不开，还错误提示「先发一条消息」。
const onIdx = app.indexOf("$('seqFullscreen').addEventListener");
ck('找到全屏按钮的事件绑定', onIdx !== -1);
if (onIdx !== -1) {
    const block = app.slice(onIdx, onIdx + 700);
    const guard = (block.match(/if\s*\([^)]*seq\.length[^)]*\)\s*\{[^}]*return/) || [''])[0];
    ck('校验前先按模式取数', /var seq = inLearn \? Learn\.seq\(\)/.test(block), guard);
    ck('校验用的是分流后的 seq', /if \(!seq \|\| !seq\.length\)/.test(block), guard);
    ck('校验没有硬编码 S.seq.length', !/if \(!S\.seq\.length\)/.test(block), guard);
}

console.log('\n=== 状态清理（防跨场景泄漏）===');

// 选场景与总览都要把 lastSeq 清掉，否则全屏会画出上一个场景的动线
const overviewBody = bodyOf(learn, 'renderOverview');
ck('总览页清空 lastSeq', /L\.lastSeq\s*=\s*\[\]/.test(overviewBody));

console.log('\n  通过 ' + pass + ' / ' + (pass + fail) + '\n');
process.exit(fail ? 1 : 0);