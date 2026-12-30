# -*- coding: utf-8 -*-
"""核对页面里写的每一个价格 vs maplex 站上「实际生效价」。

生效价规则（和 maplex 前端 applyMarketOverride 一致）：
  - 有 `/api/item-market/overrides` 记录 → 用记录里的 prices（**prices 为空数组 = 站上故意标“无行情”，会把 catalog 的 marketPrices 删掉**）
  - 没有 override → 用 item JSON 里的 marketPrices（catalog，数据集快照）
用法：node 先导出页面价格到 data/page_prices.json，然后 python verify_market.py
"""
import json, os, subprocess, sys, urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
OV_FILE = os.path.join(BASE, 'data', 'market_overrides_live.json')


def fetch_overrides(path=None):
    if path:                                        # 离线：读本地 json（sync_prices.py 测试用）
        return json.load(open(path, encoding='utf-8'))
    req = urllib.request.Request('https://api.maplex.me/api/item-market/overrides', headers={'User-Agent': 'hermes'})
    j = json.loads(urllib.request.urlopen(req, timeout=30).read())
    json.dump(j, open(OV_FILE, 'w', encoding='utf-8'), ensure_ascii=False)
    return j


CAT_FILE = os.path.join(BASE, 'data', 'catalog_prices.json')


def catalog_price(i):
    """优先 data/catalog_prices.json（随仓库走，CI 用），退回 data/items/<id>.json"""
    if os.path.exists(CAT_FILE):
        cat = json.load(open(CAT_FILE, encoding='utf-8'))
        if str(i) in cat:
            return [(a, c) for a, c in cat[str(i)]]
    p = os.path.join(BASE, 'data', 'items', f'{i}.json')
    if not os.path.exists(p):
        return None
    j = json.load(open(p, encoding='utf-8'))
    return [(x['amount'], x.get('condition')) for x in (j.get('marketPrices') or [])]


# 页面故意不跟站上走的价格（手填价/占位），列在这里当白名单，改价时记得同步
ALLOW = {
    1050047: '老大给的 50 万（站上无行情）',
    1050055: '老大给的 30 万（站上无行情）',
    1082028: '老大给的 100 万（站上无行情）',
    1082053: '老大给的 100 万（站上无行情）',
    1082056: '老大给的 100 万（站上无行情）',
    1082063: '老大给的 100 万（站上无行情）',
    1082064: '老大给的 300 万（站上无行情）',
    1082149: '站上 override 把价格清空了（无行情），老大 2026-12-30 确认**仍按 catalog 天然的 2800 万**算',
    2040205: '眼饰 10% 卷 catalog 是占位价 1，页面默认不勾、价 0',
    2040303: '活动必成卷，站上无行情，页面默认不勾、价 0',
    1002357: '扎昆头盔站上无行情，老大 2026-12-30 统一定价 800 万（按成本算）',
    1003068: '六手邪神头盔站上无行情，老大 2026-12-30 统一定价 800 万（按成本算）',
    1003023: '塔尔加帽（狮熊头）站上无行情，老大 2026-12-30 统一定价 800 万（按成本算）',
    2040026: '头盔智力卷轴 10% 站上无行情，页面默认不勾、价 0',
    13720390: 'EW5 魔攻147 档（perf-3）：虚拟 id，价 = 满属性价一半（老大定的派生价）',
    13720391: 'EW6 魔攻147 档（perf-3）：虚拟 id，价 = 满属性价一半（老大定的派生价）',
    13720392: 'EW7 魔攻147 档（perf-3）：虚拟 id，价 = 满属性价一半（老大定的派生价）',
    13720393: 'EW8 魔攻147 档（perf-3）：虚拟 id，价 = 满属性价一半（老大定的派生价）',
}


def main():
    # 每次都从 index.html 现导一份价格，别用旧快照
    subprocess.run(['node', os.path.join(BASE, 'export_prices.js')], cwd=BASE, check=True,
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
    ov_path = None
    if '--overrides' in sys.argv:
        ov_path = sys.argv[sys.argv.index('--overrides') + 1]
    j = fetch_overrides(ov_path)
    items = j['items']
    rows = json.load(open(os.path.join(BASE, 'data', 'page_prices.json'), encoding='utf-8'))
    hard, soft = [], []
    for r in rows:
        i = r['id']
        o = items.get(str(i))
        if o is not None:
            eff, src = [(p['amount'], p.get('condition')) for p in o.get('prices', [])], 'override'
        else:
            eff, src = catalog_price(i), 'catalog'
        ok = isinstance(eff, list) and any(a == r['price'] for a, _ in eff)
        if ok:
            continue
        (soft if i in ALLOW else hard).append((r, eff, src))
    print(f'overrides rev={j.get("rev")} count={j.get("count")} · 页面条目 {len(rows)}')
    print(f'对不上站上生效价：硬性问题 {len(hard)} · 白名单（手填价） {len(soft)}')
    for r, eff, src in hard:
        print(f"  ❌ {r['kind']:6} {r['id']:<8} {r['name'][:24]:26} 页面 {r['price']:<11} 站上 {str(eff)[:44]} ({src})")
    for r, eff, src in soft:
        print(f"  ○  {r['kind']:6} {r['id']:<8} {r['name'][:24]:26} 页面 {r['price']:<11} 站上 {str(eff)[:44]} ({src}) · {ALLOW[r['id']]}")
    return 1 if hard else 0


if __name__ == '__main__':
    sys.exit(main())
