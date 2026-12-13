/* 回測引擎的檢查：node tests/test_engine.js
   直接取出 docs/index.html 裡的引擎程式，用 docs/data 的資料驗證：
   1. 前端「理想化」的全期間結果，與後端寫在 data.json 的回測結果一致（前後端兩套引擎互相驗證）
   2. 每月再投入設為 0 時結果不變、投入金額的加總正確、資金加權報酬的計算合理
   3. 手機版用的是同一份引擎；重大事件的格式正確 */
const fs = require('fs'), path = require('path'), root = path.join(__dirname, '..');
const read = f => fs.readFileSync(path.join(root, f), 'utf8');
const engineOf = html => { const i = html.indexOf('const NHI_RATE'), j = html.indexOf('let M = null', i); if (i < 0 || j < 0) throw new Error('找不到回測引擎'); return html.slice(i, j); };
const src = engineOf(read('docs/index.html'));
const {simulate, metrics, IDEAL, REAL} = new Function(src + '\nreturn {simulate, metrics, IDEAL, REAL};')();
const D = JSON.parse(read('docs/data/daily.json')), J = JSON.parse(read('docs/data/data.json')), N = D.dates.length - 1;
let fail = 0;
const ok = (cond, msg) => { if (cond) console.log('通過 ' + msg); else { fail++; console.log('失敗 ' + msg); } };
const run = (k, i0, i1, O) => { const r = simulate(D, k, i0, i1, k === 'R' ? 'none' : 'rule', O); return {r, m: metrics(D, r, i0, i1)}; };

// 1. 前後端一致（後端：年化、波動、夏普、回撤、回到前高、累積、再平衡次數、成本）
if (J.data_end === D.dates[N]) for (const k of ['A','B','C','R']){
  const b = J.bt.series[k].m, f = run(k, 0, N, IDEAL).m;
  const d = [Math.abs(f.cagr*100 - b[0]), Math.abs(f.vol*100 - b[1]), Math.abs(f.mdd*100 - b[3]), Math.abs(f.total*100 - b[5]) / 10];
  ok(Math.max(...d) <= 0.02 && f.n === b[6], `方案 ${k}：前端 ${ (f.cagr*100).toFixed(2) }% / ${ (f.mdd*100).toFixed(2) }% / ${f.n} 次，後端 ${b[0]}% / ${b[3]}% / ${b[6]} 次`);
} else ok(false, `data.json（${J.data_end}）與 daily.json（${D.dates[N]}）的資料日期不同`);

// 2. 每月再投入
for (const k of ['A','B','C','R']){
  const base = run(k, 0, N, REAL), zero = run(k, 0, N, {...REAL, monthly: 0}), dca = run(k, 0, N, {...REAL, monthly: 10000});
  const ideal = run(k, 0, N, IDEAL), tiny = run(k, 0, N, {...IDEAL, monthly: 1e-6});      // 理想化沒有成本，投入趨近 0 時應與單筆完全相同
  ok(base.m.cagr === zero.m.cagr && zero.m.dca === null, `方案 ${k}：每月 0 元與不設定相同`);
  ok(Math.abs(tiny.m.cagr - ideal.m.cagr) < 1e-6 && Math.abs(tiny.m.dca.irr - ideal.m.cagr) < 1e-4, `方案 ${k}：每月投入趨近 0 時，時間加權與資金加權都等於單筆的年化報酬`);
  ok(dca.m.dca.uw <= 0 && dca.m.dca.uw > -1 && base.m.cost >= 0 && base.m.cost < 5, `方案 ${k}：帳面虧損與交易成本在合理範圍（成本 ${base.m.cost.toFixed(2)}%）`);
  const times = dca.r.flows.length, inv = REAL.amount + 10000 * times;
  ok(Math.abs(dca.m.dca.inv - inv) < 1 && dca.r.V.every(v => v > 0) && dca.r.eq.every(v => v > 0 && isFinite(v)), `方案 ${k}：${times} 次投入、累計 ${inv} 元，淨值都是正數`);
  ok(Math.abs(dca.m.cagr - base.m.cagr) < 0.01 && dca.m.dca.end > inv, `方案 ${k}：定期定額的時間加權年化 ${(dca.m.cagr*100).toFixed(2)}% 與單筆 ${(base.m.cagr*100).toFixed(2)}% 相近`);
}
// 小額投入：低消改成 1 元（零股）後，成本應回到合理範圍
{ const x = run('B', 0, N, {...REAL, amount: 1e4}).m, y = run('B', 0, N, {...REAL, amount: 1e4, minFee: 1}).m, z = run('B', 0, N, {...REAL, amount: 1e4, monthly: 5000}).m;
  ok(x.cost > 10 && y.cost < 3 && y.cagr > x.cagr && z.cost < 1.5, `方案 B 投入 1 萬元：低消 20 元的成本 ${x.cost.toFixed(1)}%，低消 1 元 ${y.cost.toFixed(1)}%，加上每月 5 千元 ${z.cost.toFixed(2)}%`); }
// 短區間與各種假設不應出現非數值
for (const O of [REAL, IDEAL, {...REAL, amount: 1e4, monthly: 1000}, {...REAL, div: 'cash', tax: 's28', monthly: 5000}])
  for (const [i0, i1] of [[N - 70, N], [Math.floor(N / 2), Math.floor(N / 2) + 400]]){
    const x = run('B', i0, i1, O).m; ok([x.total, x.vol, x.mdd, x.cost].every(isFinite), `區間 ${D.dates[i0]}～${D.dates[i1]} 的結果都是數字`);
  }

// 股利所得稅：稅負依級距遞增；5% 級距是退稅；投入金額大到超過抵減上限時，稅負比例變高
{ const tx = (code, amount) => run('B', 0, N, {...REAL, tax: code, amount}).m;
  const t = ['c5','c12','c20','c30','c40'].map(c => tx(c, 1e6).taxPaid), none = tx('none', 1e6), sep = tx('s28', 1e6);
  ok(t[0] < none.taxPaid && t.every((v, i) => i === 0 || v > t[i-1]) && sep.taxPaid > t[2] && sep.taxPaid < t[4], `稅費占期初資產：5% 級距 ${t[0].toFixed(2)}%、12% ${t[1].toFixed(2)}%、20% ${t[2].toFixed(2)}%、30% ${t[3].toFixed(2)}%、40% ${t[4].toFixed(2)}%、分離 ${sep.taxPaid.toFixed(2)}%、不計 ${none.taxPaid.toFixed(2)}%`);
  const small = tx('c20', 1e6), big = tx('c20', 5e8);
  ok(big.taxPaid > small.taxPaid * 1.2 && tx('c5', 5e8).taxPaid > 0, `20% 級距：投入 100 萬的稅費 ${small.taxPaid.toFixed(2)}%，投入 5 億（超過抵減上限）${big.taxPaid.toFixed(2)}%`); }
// 現金利率：缺少最近一年時沿用前一年，結果應與直接填入同樣的數字相同
{ const yrs = Object.keys(D.params.cash_rates).sort(), lastY = yrs[yrs.length - 1], keep = D.params.cash_rates[lastY], prev = D.params.cash_rates[yrs[yrs.length - 2]];
  D.params.cash_rates[lastY] = prev; const want = run('A', 0, N, REAL).m.cagr; delete D.params.cash_rates[lastY]; const got = run('A', 0, N, REAL).m.cagr; D.params.cash_rates[lastY] = keep;
  ok(got === want, `缺 ${lastY} 年利率時沿用前一年（方案 A 年化 ${(got*100).toFixed(3)}%）`); }

// 每月提領：金額對得起來；提領越多期末越少；領太多會領完，之後資產是 0
{ const w = amt => run('B', 0, N, {...REAL, monthly: -amt}), base = run('B', 0, N, REAL).m, a4 = w(3333), a20 = w(30000), tiny = run('B', 0, N, {...IDEAL, monthly: -1e-6});
  const d4 = a4.m.dca, d20 = a20.m.dca;
  ok(d4.out && d4.depletedAt === null && Math.abs(d4.wd - 3333 * d4.times) < 1 && d4.end > 0 && a4.r.V.every(v => v >= 0), `每月領 3,333 元：${d4.times} 次共 ${Math.round(d4.wd)} 元，期末 ${Math.round(d4.end)} 元`);
  ok(d20.depletedAt !== null && d20.end < 1 && d20.wd > 1e6 * 0.9 && a20.r.V[a20.r.V.length - 1] < 1e-6 && a20.r.eq.every(isFinite), `每月領 30,000 元：${D.dates[d20.depletedAt]} 領完，共領 ${Math.round(d20.wd)} 元`);
  ok(Math.abs(a4.m.cagr - base.cagr) < 0.01 && Math.abs(d4.irr - base.cagr) < 0.02, `提領不影響時間加權報酬太多：${(a4.m.cagr*100).toFixed(2)}% 對 ${(base.cagr*100).toFixed(2)}%，資金加權 ${(d4.irr*100).toFixed(2)}%`);
  ok(Math.abs(tiny.m.cagr - run('B', 0, N, IDEAL).m.cagr) < 1e-6, '提領趨近 0 時與單筆相同');
  // 提領不能讓淨值憑空跳動：每天的變動都該在市場的正常範圍內，資產變化也要對得上提領金額
  let worst = 0, gap = 0;
  for (const amt of [3333, 8000, 30000]) for (const k of ['A','B','C','R']){ const x = run(k, 0, N, {...REAL, monthly: -amt}).r, at = new Map(x.flows);
    for (let i = 1; i < x.eq.length; i++){ worst = Math.max(worst, Math.abs(x.eq[i] / x.eq[i-1] - 1));
      const f = at.get(i); if (f !== undefined && x.V[i-1] > 1e-9) gap = Math.max(gap, Math.abs((x.V[i] - f) / x.V[i-1] - 1 - (x.eq[i] / x.eq[i-1] - 1))); } }
  ok(worst < 0.2 && gap < 1e-9, `提領期間淨值單日最大變動 ${(worst*100).toFixed(1)}%`); }
// 每月金額逐年調整：第 k 次的金額是 基本金額 ×（1 + 比例）^(k ÷ 12 取整數)；不調整時與原本相同
{ const g = 0.03, x = run('B', 0, N, {...REAL, monthly: 10000, grow: g}).r, y = run('B', 0, N, {...REAL, monthly: -3000, grow: g}), z = run('B', 0, N, {...REAL, monthly: 10000, grow: 0}), z0 = run('B', 0, N, {...REAL, monthly: 10000});
  const okIn = x.flows.every((f, k) => Math.abs(f[1] * x.unit - 10000 * Math.pow(1 + g, Math.floor(k / 12))) < 1e-6);
  const okOut = y.m.dca.depletedAt !== null || y.r.flows.every((f, k) => Math.abs(-f[1] * y.r.unit - 3000 * Math.pow(1 + g, Math.floor(k / 12))) < 1e-6);
  ok(okIn && okOut && z.m.dca.end === z0.m.dca.end && x.invested > z.r.invested, `每年調高 3%：最後一次投入 ${Math.round(x.flows[x.flows.length-1][1] * x.unit)} 元，累計投入 ${Math.round(x.invested * x.unit)} 元（不調整是 ${Math.round(z.r.invested * z.r.unit)} 元）`); }
// 依比例提領：每月領當時資產的 比例 ÷ 12，不會領完；比例越高期末越少；淨值不受提領影響
{ const p4 = run('B', 0, N, {...REAL, wdPct: 0.04}), p8 = run('B', 0, N, {...REAL, wdPct: 0.08}), base = run('B', 0, N, REAL).m, d = p4.m.dca, x = p4.r;
  let worst = 0; for (const [i, f] of x.flows){ const before = x.V[i - 1] * (x.eq[i] / x.eq[i - 1]); worst = Math.max(worst, Math.abs(-f / before - 0.04 / 12)); }
  ok(d.out && d.depletedAt === null && p8.m.dca.depletedAt === null && d.end > p8.m.dca.end && p8.m.dca.end > 0 && worst < 2e-4 && d.minW > 0 && d.minW <= d.firstW,
     `每年提領 4%：期末 ${Math.round(d.end)} 元、累計提領 ${Math.round(d.wd)} 元，單月最低 ${Math.round(d.minW)} 元；8% 的期末 ${Math.round(p8.m.dca.end)} 元`);
  ok(Math.abs(p4.m.cagr - base.cagr) < 0.01, `依比例提領的時間加權年化 ${(p4.m.cagr*100).toFixed(2)}% 與單筆 ${(base.cagr*100).toFixed(2)}% 相近`); }
// 再平衡門檻：越嚴格調整越多次
{ const nOf = band => run('B', 0, N, {...REAL, band}).m.n, n = [0.6, 1, 2].map(nOf);
  ok(n[0] >= n[1] && n[1] >= n[2] && n[0] > n[2] && nOf(1) === run('B', 0, N, REAL).m.n, `再平衡次數：嚴格 ${n[0]}、標準 ${n[1]}、寬鬆 ${n[2]}`); }

// 自訂配置：權重與方案 B 相同、標的也比照 B 時，結果要跟 B 完全一樣；改了權重就不同；零權重的類別可以省略
{ const S = D.params.schemes, mk = (base, w) => { const x = {}; Object.keys(S[base]).forEach((cls, i) => { if (w[i] > 0) x[cls] = [w[i], S[base][cls][1]]; }); return x; };
  const wB = Object.keys(S.B).map(c => S.B[c][0]); S.X = mk('B', wB);
  const b = run('B', 0, N, REAL).m, x = run('X', 0, N, REAL).m;
  S.X = mk('C', [0, 60, 40, 0, 0, 0, 0]); const y = run('X', 0, N, REAL), y2 = run('X', 0, N, {...REAL, monthly: 10000});
  delete S.X;
  ok(x.cagr === b.cagr && x.mdd === b.mdd && x.n === b.n, `自訂配置用方案 B 的權重：年化 ${(x.cagr*100).toFixed(2)}%，與方案 B 相同`);
  ok(isFinite(y.m.cagr) && y.m.cagr !== b.cagr && y.r.eq.every(v => v > 0 && isFinite(v)) && y2.m.dca.end > 0, `自訂配置（市值型 60%、海外股 40%）：年化 ${(y.m.cagr*100).toFixed(2)}%、最大回撤 ${(y.m.mdd*100).toFixed(1)}%`); }

// 3. 手機版引擎與重大事件
ok(engineOf(read('docs/m/index.html')) === src, '手機版與電腦版的回測引擎相同');
const ym = /^\d{4}-(0[1-9]|1[0-2])$/;
ok(Array.isArray(D.events) && D.events.length > 0 && D.events.every(e => e.name && ym.test(e.from) && (e.to === 'latest' || (ym.test(e.to) && e.to >= e.from))), `重大事件 ${ (D.events || []).length } 筆，格式正確`);

if (fail){ console.log(`\n${fail} 項失敗`); process.exit(1); }
console.log('\n全部通過');
