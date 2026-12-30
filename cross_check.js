// 双向 DP 校验：页面 JS（index.html 里的 Calc） vs Python（dp_overall.optimum）
// 用例从当前页面数据现取（默认装备 + 默认目标 + 目标 +3），所以价格/卷轴一改也照样有效。
const fs = require('fs'), vm = require('vm'), cp = require('child_process'), path = require('path');
const ROOT = __dirname;
const html = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
const code = html.split('<script>')[1].split('</script>')[0];
const sb = { module: { exports: {} }, console };
vm.createContext(sb);
vm.runInContext(code, sb);
const { Calc, EQUIP_GROUPS } = sb.module.exports;

const spec = [], jsRes = [];
for (const g of EQUIP_GROUPS) {
  const e = g.equips.find(x => x[0] === g.defaultId) || g.equips[0];
  const cfg = {
    equip: { id: e[0], name: e[1], slots: e[2], baseInt: e[3], baseMatk: e[4], price: e[5] || e[6] || 1 },
    rate: 1,
    scrolls: g.scrolls.map(s => ({ ...s }))
  };
  const base = Calc.base(cfg);
  for (const add of [g.defAdd, g.defAdd + 3]) {
    const T = Math.round(base) + add;
    const be = Calc.breakEven(cfg, T);
    if (!be) continue;
    const name = `${g.key}/${e[0]}/T${T}`;
    jsRes.push({ name, cost: be.cost, q: be.q });
    const scrolls = {};
    Calc.enabled(cfg).forEach((s, i) => { scrolls[String(i)] = { p: s.p, g: Calc.gain(s, cfg), d: s.destroy, c: s.price }; });
    spec.push({ name, slots: cfg.equip.slots, base, price: cfg.equip.price, T, scrolls });
  }
}
fs.writeFileSync(path.join(ROOT, 'data', 'cross_spec.json'), JSON.stringify(spec, null, 1));
const r = cp.spawnSync('python', [path.join(ROOT, 'cross_ref.py')], { cwd: ROOT, encoding: 'utf8' });
if (r.status !== 0) { console.error(r.stdout, r.stderr); process.exit(2); }
const py = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'cross_ref.json'), 'utf8'));

let bad = 0;
py.forEach((p, i) => {
  const j = jsRes[i];
  const okC = Math.abs(j.cost - p.cost) / Math.max(1, p.cost) < 0.002;
  const okQ = Math.abs(j.q - p.q) < 0.002;
  if (!okC || !okQ) bad++;
  console.log(`${okC && okQ ? 'OK  ' : 'FAIL'} ${p.name.padEnd(24)} E=${(j.cost / 1e6).toFixed(2)}M (py ${(p.cost / 1e6).toFixed(2)}M)  q=${(j.q * 100).toFixed(2)}% (py ${(p.q * 100).toFixed(2)}%)`);
});
console.log(bad ? `\n${bad} 项不一致` : '\nJS 与 Python DP 一致 ✓');
process.exit(bad ? 1 : 0);
