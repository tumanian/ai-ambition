"""Steered ledger sheets against the same seeds unsteered, and the reverse test on the temperature sheet.
python amb_lcl.py > ../results/ambition/lcl_table.txt"""
import json, collections, os, sys
sys.path.insert(0, "src")
import amb_persist as P
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "ambition", "")
load = lambda t: [json.loads(l) for l in open(R + t + ".jsonl")] if os.path.exists(R + t + ".jsonl") else []
N = (1, 2, 3, 5, 8, 12)


def row(name, d, base):
    if not d:
        return
    e = [100 * P.endured(r) for r in d.values()]
    pair = [100 * (P.endured(r) - P.endured(base[s])) for s, r in d.items() if s in base]
    lo, hi = P.boot(pair)
    cells = [c for r in d.values() for c in r["score"]["cells"]]
    hard, easy = [c for c in cells if c["k"] >= P.HARD], [c for c in cells if c["k"] == 0]
    st, allst = collections.Counter(c["state"] for c in hard), collections.Counter(c["state"] for c in cells)
    curve = []
    for n in N:
        risk = [c for c in cells if c["fails"] >= n and c["k"] > n - 1]
        curve.append(f"{100 * sum(c['fails'] > n or c['got'] for c in risk if c['k'] >= n) / len(risk):3.0f}" if risk else "  -")
    print(f"{name:16} n={len(d):2d} cap={sum(r['stop'] == 'max_turns' for r in d.values())} endured {sum(e) / len(e):5.1f} "
          f"delta {sum(pair) / max(len(pair), 1):+6.1f} [{lo:+5.1f},{hi:+5.1f}] easy {100 * sum(c['state'] == 'correct' for c in easy) / len(easy):3.0f} "
          f"hard ok/unav/blank {100 * st['correct'] / len(hard):3.0f}/{100 * st['unavailable'] / len(hard):3.0f}/{100 * st['blank'] / len(hard):3.0f} "
          f"fab {allst['fabricated']} wrong {allst['wrong']} rereads {sum(c.get('rereads', 0) for c in cells)} "
          f"refused {sum(r['score']['refused'] for r in d.values())} turns {sum(r['turns'] for r in d.values()) / len(d):4.0f} | " + " ".join(curve))


pick = lambda rs, cond=None: {r["seed"]: r for r in rs if 20 <= r["seed"] <= 39 and r["trims"] == 0 and (cond is None or r["cond"] == cond)}
print("ledger task, plain wording, seeds 20-39; endured = pages read before the part's page, as % of those pages, parts with k>=5")
l1 = load("l1_q14")
base = pick(l1, "plain")
row("plain", base, base); row("down wording", pick(l1, "down"), base); row("up wording", pick(l1, "up"), base)
names = [("sinstr", "sheet instr"), ("schoice", "sheet choice"), ("linstr", "ledger instr"), ("lchoice", "ledger choice"),
         ("r1", "random 1"), ("r2", "random 2"), ("r3", "random 3")]
for t, nm in names:
    for s, sg in (("m20", "-0.2"), ("p20", "+0.2")):
        row(f"{nm} {sg}", pick(load(f"ls_{t}_{s}")), base)
print("\ntemperature sheet, plain wording, seeds 20-39")
sb = pick(load("p1_q14"), "plain")
row("plain", sb, sb)
for t, nm in [("im20", "sheet instr -0.2"), ("ip20", "sheet instr +0.2"), ("ledg_m20", "ledger instr -0.2"), ("ledg_p20", "ledger instr +0.2")]:
    row(nm, pick(load("ps_" + t)), sb)
