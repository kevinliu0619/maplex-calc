# -*- coding: utf-8 -*-
"""maplex 行情价每日同步脚本。

用法：
  python sync_prices.py                 # 只看有没有变化（dry-run）
  python sync_prices.py --apply         # 真有变化才改 index.html，改完自动跑校验，校验挂了自动回滚
  python sync_prices.py --apply --force # 忽略 rev（上次已同步也强制核对价格）
  python sync_prices.py --deploy        # --apply 成功后再推 GitHub Pages（走凭据管理器里的 PAT）
  python sync_prices.py --overrides <file>   # 离线：用本地 overrides json 代替线上（测试用）

价格口径（和 maplex 前端 applyMarketOverride 一致）：
  - 有 overrides 条目 → 用它的 prices（`prices: []` = 站上标无行情 → **不自动改价**，只提示）
  - 没有 → 用 data/items/<id>.json 的 catalog marketPrices（快照）
  - 多档价格默认取第一档（= maplex 卡片上显示的主价）；个别页面特意选别的档位写在 CONDITION_PICK 里
  - verify_market.ALLOW 里的 id 是「手填价 / 占位」，脚本永远不碰
"""
import argparse, datetime, json, os, re, shutil, subprocess, sys, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(ROOT, 'index.html')
OV_LIVE = os.path.join(ROOT, 'data', 'market_overrides_live.json')
STATE = os.path.join(ROOT, 'data', 'market_state.json')
BACKUP = os.path.join(ROOT, 'data', 'index.backup.html')
OV_URL = 'https://api.maplex.me/api/item-market/overrides'

# 多档价格里页面特意要的那一档（condition 子串）；没写的走第一档
CONDITION_PICK = {
    1102042: '8魔攻',     # 浪人披风·紫：页面按满属性 8 魔攻（第一档是 7 魔攻）
}

RE_EQUIP = re.compile(r'(\[\s*)(\d{7})(\s*,\s*"[^"]*"\s*,\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*)(\d+)')
# 卷轴定义行：{id:NNNNNNN,name:'…',short:'…',…,price:NNN,…}（必须带 short 才不会误抓到 cfg 里的 equip 对象）
RE_SCROLL = re.compile(r"(\{\s*id\s*:\s*)(\d+)(\s*,\s*name\s*:\s*'[^']*'\s*,\s*short\s*:\s*'[^']*'(?:[^\n]*?)price\s*:\s*)(\d+)")


def load_allow():
    sys.path.insert(0, ROOT)
    import verify_market
    return verify_market.ALLOW


def fetch_overrides(path):
    if path:
        return json.load(open(path, encoding='utf-8'))
    req = urllib.request.Request(OV_URL, headers={'User-Agent': 'hermes'})
    j = json.loads(urllib.request.urlopen(req, timeout=30).read())
    json.dump(j, open(OV_LIVE, 'w', encoding='utf-8'), ensure_ascii=False)
    return j


def parse_page():
    """把 index.html 里的卷轴（{id:..price:}）和装备（[id,"名",槽,智,魔攻,价]）都抓出来。"""
    txt = open(PAGE, encoding='utf-8').read()
    rows = []
    for m in RE_SCROLL.finditer(txt):
        rows.append(dict(kind='scroll', id=int(m.group(2)), price=int(m.group(4)), span=m.span(), m=m))
    for m in RE_EQUIP.finditer(txt):
        name_m = re.search(r'"([^"]*)"', m.group())
        rows.append(dict(kind='equip', id=int(m.group(2)), price=int(m.group(4)),
                         name=name_m.group(1) if name_m else '', span=m.span(), m=m))
    return txt, rows


def pick(prices, cond=None):
    """prices = [(amount, condition), ...]"""
    prices = prices or []
    if not prices:
        return None
    if cond:
        for amount, c in prices:
            if cond in (c or ''):
                return amount
        return None
    return prices[0][0]


CAT_FILE = os.path.join(ROOT, 'data', 'catalog_prices.json')


def catalog_prices(i):
    """catalog（数据集快照）价。优先读 data/catalog_prices.json（跟着仓库走，CI 用），
    没有就退回 data/items/<id>.json（本地全量抓取）。"""
    if os.path.exists(CAT_FILE):
        cat = json.load(open(CAT_FILE, encoding='utf-8'))
        if str(i) in cat:
            return [(a, c) for a, c in cat[str(i)]], 'catalog'
    p = os.path.join(ROOT, 'data', 'items', f'{i}.json')
    if not os.path.exists(p):
        return None, 'missing_item_json'
    j = json.load(open(p, encoding='utf-8'))
    return [(x['amount'], x.get('condition')) for x in (j.get('marketPrices') or [])], 'catalog'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true', help='把变化写进 index.html（默认只看）')
    ap.add_argument('--force', action='store_true', help='不管 rev 有没有变都核对')
    ap.add_argument('--deploy', action='store_true', help='apply 且校验通过后推 GitHub Pages')
    ap.add_argument('--overrides', help='用本地 overrides json（测试用）')
    a = ap.parse_args()

    allow = load_allow()
    ov = fetch_overrides(a.overrides)
    rev = ov.get('rev')
    state = json.load(open(STATE, encoding='utf-8')) if os.path.exists(STATE) else {}
    print(f"overrides rev={rev} count={ov.get('count')} | 上次同步 rev={state.get('rev')} at={state.get('appliedAt')}")
    if not a.force and state.get('rev') == rev:
        print('rev 没变 → 站上行情今天没动，跳过（要强制核对加 --force）')
        return 0

    txt, rows = parse_page()
    print(f'页面里解析到 {len(rows)} 条价格（卷轴 {sum(1 for r in rows if r["kind"]=="scroll")} + 装备 {sum(1 for r in rows if r["kind"]=="equip")}）')
    changes, skips = [], []
    items = ov.get('items') or {}
    for r in rows:
        i = r['id']
        if i in allow:
            skips.append((i, r['price'], '手填价/占位（verify_market.ALLOW）'))
            continue
        o = items.get(str(i))
        if o is not None:
            prices = [(p['amount'], p.get('condition')) for p in o.get('prices', [])]
            src = 'override'
            if not prices:
                skips.append((i, r['price'], '站上 override 已清空 → 标无行情，不自动改（人工确认）'))
                continue
        else:
            prices, src = catalog_prices(i)
            if prices is None:
                skips.append((i, r['price'], '没有 item json / 无行情'))
                continue
            if not prices:
                skips.append((i, r['price'], '站上无行情（catalog 也没价）'))
                continue
        cond = CONDITION_PICK.get(i)
        want = pick(prices, cond)
        if want is None:
            skips.append((i, r['price'], f'override/catalog 里没匹配到档位 cond={cond}'))
            continue
        if want != r['price']:
            changes.append(dict(id=i, kind=r['kind'], name=r.get('name', ''), old=r['price'], new=want, src=src, cond=cond))

    print(f'\n要改价：{len(changes)} 条 · 跳过：{len(skips)} 条')
    for c in changes:
        print(f"  ✏️  {c['kind']:6} {c['id']} {c['name'][:22]:24} {c['old']:>12,} → {c['new']:>12,}  [{c['src']}{'/'+c['cond'] if c['cond'] else ''}]")
    for s in skips:
        print(f"  ·  {s[0]} 保持 {s[1]:>12,}：{s[2]}")

    if not changes:
        state.update(rev=rev, checkedAt=datetime.datetime.now().isoformat(timespec='seconds'))
        json.dump(state, open(STATE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('\n价格已经和站上一致，不用改（state 已记 rev）')
        return 0
    if not a.apply:
        print('\n（dry-run：加 --apply 才会改 index.html）')
        return 0

    shutil.copyfile(PAGE, BACKUP)
    out = txt
    for c in changes:
        ms = [r for r in rows if r['id'] == c['id']]
        for r in ms:
            m = r['m']
            if r['kind'] == 'equip':
                new_m = m.group(1) + m.group(2) + m.group(3) + str(c['new'])
            else:
                new_m = m.group(1) + m.group(2) + m.group(3) + str(c['new'])
            out = out.replace(m.group(0), new_m, 1)
    open(PAGE, 'w', encoding='utf-8', newline='').write(out)

    # 复核：重新解析，确认真的改上了
    rows2 = []
    for m in RE_SCROLL.finditer(out):
        rows2.append((int(m.group(2)), int(m.group(4))))
    for m in RE_EQUIP.finditer(out):
        rows2.append((int(m.group(2)), int(m.group(4))))
    got = dict(rows2)
    bad = [c for c in changes if got.get(c['id']) != c['new']]
    if bad:
        shutil.copyfile(BACKUP, PAGE)
        print('❌ 写回后复核不一致，已回滚：', bad)
        return 1

    # 校验：价格对站上 + JS/Python DP 一致
    ok = True
    vm_cmd = [sys.executable, 'verify_market.py'] + (['--overrides', a.overrides] if a.overrides else [])
    for cmd, label in [(vm_cmd, 'verify_market'), (['node', 'cross_check.js'], 'cross_check')]:
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
        tail = (r.stdout or '').strip().splitlines()[-1:] or ['']
        print(f'[{label}] exit={r.returncode} {tail[0] if tail else ""}')
        if r.returncode != 0:
            print((r.stdout or '')[-1500:], (r.stderr or '')[-800:])
            ok = False
    if not ok:
        shutil.copyfile(BACKUP, PAGE)
        print('❌ 校验没过，已把 index.html 回滚到改之前')
        return 1

    state.update(rev=rev, checkedAt=datetime.datetime.now().isoformat(timespec='seconds'),
                 appliedAt=datetime.datetime.now().isoformat(timespec='seconds'),
                 lastChanges=[{k: c[k] for k in ('id', 'name', 'old', 'new')} for c in changes])
    json.dump(state, open(STATE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'\n✅ 改了 {len(changes)} 条价格并过了校验')

    if a.deploy:
        r = subprocess.run([sys.executable, 'deploy.py', '--msg', f'chore(price): 同步 maplex 行情 rev {rev}'], cwd=ROOT)
        if r.returncode != 0:
            print('❌ 部署失败（本地改动保留）')
            return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
