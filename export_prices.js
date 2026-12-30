// 把 index.html 里所有装备组的价格导成 data/page_prices.json（verify_market.py 用）
const fs = require('fs'), vm = require('vm'), path = require('path');
const ROOT = __dirname;
const html = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
const code = html.split('<script>')[1].split('</script>')[0];
const sb = { module: { exports: {} }, console };
vm.createContext(sb);
vm.runInContext(code, sb);
const { EQUIP_GROUPS } = sb.module.exports;
const out = [];
for (const g of EQUIP_GROUPS) {
  g.scrolls.forEach(s => out.push({ kind: 'scroll', group: g.key, id: s.id, name: s.name, price: s.price }));
  g.equips.forEach(e => out.push({ kind: 'equip', group: g.key, id: e[0], name: e[1], price: e[5] || e[6] || 1 }));
}
fs.writeFileSync(path.join(ROOT, 'data', 'page_prices.json'), JSON.stringify(out, null, 1));
console.log('exported', out.length, 'prices');
