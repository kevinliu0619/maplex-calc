# -*- coding: utf-8 -*-
"""Python 侧 DP 参考实现（给 cross_check.js 调用的 dumper）：
读 data/cross_spec.json（页面导出的配置），对每个 case 跑 dp_overall.optimum，写 data/cross_ref.json。"""
import json, os
import dp_overall as D

ROOT = os.path.dirname(os.path.abspath(__file__))
spec = json.load(open(os.path.join(ROOT, 'data', 'cross_spec.json'), encoding='utf-8'))
out = []
for c in spec:
    scrolls = {k: dict(p=v['p'], g=v['g'], d=v['d'], c=v['c']) for k, v in c['scrolls'].items()}
    r = D.optimum(c['T'], c['base'], scrolls=scrolls, slots=c['slots'], item=c['price'])
    out.append({'name': c['name'], 'cost': r['E'], 'q': r['q']})
json.dump(out, open(os.path.join(ROOT, 'data', 'cross_ref.json'), 'w', encoding='utf-8'), ensure_ascii=False)
print(f'python computed {len(out)} cases')
