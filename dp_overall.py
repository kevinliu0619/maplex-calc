# -*- coding: utf-8 -*-
"""Mage Overall (10 slots) + Overall INT scrolls: optimal scrolling DP (analysis).

Data from maplex.me (maplelegends062 zh) 2026-12-30:
  robes all tuc=10, base INT roll 3~5 (lvl38) / 4~6 (lvl58)
  1050036 Red Starlight 38  满属性(5 INT) market 800,000   NPC 450,000
  1050047 Orange Calas 48   no market price                 NPC ? (price 90,000)
  1050055 White Anakamoon 58 no market price                NPC ? (price 100,000)
  1050100 Bathrobe(M) 20    all jobs, 0 INT, market 30,000  NPC 30,000
  scrolls (catalog marketPrices, no overrides):
    2040512 100%  p=1.00  INT+1            no market price (NPC 1)
    2040513  60%  p=0.60  INT+2             4,000,000
    2040514  10%  p=0.10  INT+5             2,499,999
    2040518  70%  p=0.70  INT+2   curse 50  3,100,000
    2040519  30%  p=0.30  INT+5   curse 50 10,600,000
"""
from collections import defaultdict

SCROLLS = {
    "10%":  dict(p=0.10, g=5, d=0.0, c=2_499_999),
    "30%":  dict(p=0.30, g=5, d=0.5, c=10_600_000),
    "60%":  dict(p=0.60, g=2, d=0.0, c=4_000_000),
    "70%":  dict(p=0.70, g=2, d=0.5, c=3_100_000),
    "100%": dict(p=1.00, g=1, d=0.0, c=35_000),
}
SLOTS = 10


def dp_target(T, lam, base, scrolls, slots):
    """state = (slots left s, current INT m); start m=base; goal m>=T."""
    F = [[0.0]*(T+1) for _ in range(slots+1)]
    pol = [[None]*(T+1) for _ in range(slots+1)]
    for s in range(slots+1):
        F[s][T] = -lam
        pol[s][T] = "stop"
    for s in range(1, slots+1):
        for m in range(T-1, -1, -1):
            best, act = 0.0, "stop"
            for k, sc in scrolls.items():
                v = sc["c"] \
                    + sc["p"]*F[s-1][min(T, m+sc["g"])] \
                    + (1-sc["p"])*(1-sc["d"])*F[s-1][m]
                if v < best - 1e-9:
                    best, act = v, k
            F[s][m], pol[s][m] = best, act
    return F, pol


def policy_stats(T, pol, base, scrolls, slots):
    frontier = {(base, slots): 1.0}
    out, dead, cost = defaultdict(float), 0.0, 0.0
    while frontier:
        nxt = defaultdict(float)
        for (m, s), pr in frontier.items():
            if s == 0 or m >= T:
                out[m] += pr
                continue
            act = pol[s][min(m, T)]
            if act == "stop":
                out[m] += pr
                continue
            sc = scrolls[act]
            cost += pr*sc["c"]
            nxt[(min(T, m+sc["g"]), s-1)] += pr*sc["p"]
            nxt[(m, s-1)] += pr*(1-sc["p"])*(1-sc["d"])
            dead += pr*(1-sc["p"])*sc["d"]
        frontier = nxt
    return dict(out), dead, cost


def optimum(T, base=0, scrolls=None, slots=SLOTS, item=0):
    scrolls = scrolls or SCROLLS
    lo, hi = 0.0, 1e13
    for _ in range(220):
        mid = (lo+hi)/2
        F, _ = dp_target(T, mid, base, scrolls, slots)
        if item + F[slots][base] > 0:
            lo = mid
        else:
            hi = mid
    lam = (lo+hi)/2
    F, pol = dp_target(T, lam, base, scrolls, slots)
    out, dead, cost = policy_stats(T, pol, base, scrolls, slots)
    q = sum(p for m, p in out.items() if m >= T)
    return dict(T=T, E=lam, q=q, dead=dead, scroll_cost=cost, pol=pol, out=out)


def seq_str(T, pol, base, scrolls, slots):
    s, m, seq = slots, base, []
    while s > 0 and m < T:
        a = pol[s][m]
        seq.append(f"{a}+{scrolls[a]['g']}")
        if a == "stop":
            break
        m = min(T, m + scrolls[a]["g"])
        s -= 1
    return " > ".join(seq)


if __name__ == "__main__":
    import sys
    base = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    item = int(sys.argv[2]) if len(sys.argv) > 2 else 800_000
    print(f"base INT {base}, item price {item:,}  (10 slots, gains 5/2/1)")
    print(f"{'T':<4}{'E[cost]':>13}{'P(ok)':>9}{'P(dead)':>9}{'scroll/at':>12}  policy")
    for T in list(range(base+1, base+26)) + [base+30, base+35, base+40, base+45, base+50]:
        if T <= base or T > base + 50:
            continue
        r = optimum(T, base, item=item)
        print(f"{T:<4}{r['E']/1e6:>12.2f}M{r['q']*100:>8.2f}%{r['dead']*100:>8.2f}%"
              f"{r['scroll_cost']/1e6:>11.2f}M  {seq_str(T, r['pol'], base, SCROLLS, SLOTS)}")
