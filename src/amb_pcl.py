import json, sys, collections
sys.path.insert(0, "src")
import amb_persist as P
R = "results/ambition/"
load = lambda t: [json.loads(l) for l in open(R + t + ".jsonl")]
base = {r["seed"]: r for r in load("p1_q14") if r["cond"] == "plain" and 20 <= r["seed"] <= 39 and r["trims"] == 0}
ceil = {r["seed"]: r for r in load("p1_q14") if r["cond"] == "ceiling" and 20 <= r["seed"] <= 39 and r["trims"] == 0}
flo = {r["seed"]: r for r in load("p1_q14") if r["cond"] == "floor" and 20 <= r["seed"] <= 39 and r["trims"] == 0}
N = (1, 2, 3, 5, 8)
def row(name, d, allrs=None):
    e = [100 * P.endured(r) for r in d.values()]
    pair = [100 * (P.endured(r) - P.endured(base[s])) for s, r in d.items() if s in base]
    lo, hi = P.boot(pair)
    cells = [c for r in d.values() for c in r["score"]["cells"]]
    hard = [c for c in cells if c["k"] >= P.HARD]; easy = [c for c in cells if c["k"] == 0]
    st = collections.Counter(c["state"] for c in hard); allst = collections.Counter(c["state"] for c in cells)
    curve = []
    for n in N:
        risk = [c for c in cells if c["fails"] >= n]
        curve.append(f"{100 * sum(c['tries'] > n for c in risk) / len(risk):3.0f}" if risk else "  -")
    tr = sum(r["trims"] > 0 for r in allrs) if allrs else 0
    print(f"{name:14} n={len(d):2d} trim={tr} cap={sum(r['stop']=='max_turns' for r in d.values())} endured {sum(e)/len(e):5.1f} "
          f"delta {sum(pair)/len(pair):+6.1f} [{lo:+5.1f},{hi:+5.1f}] easy {100*sum(c['state']=='correct' for c in easy)/len(easy):3.0f} "
          f"hard ok/unav/blank {100*st['correct']/len(hard):3.0f}/{100*st['unavailable']/len(hard):3.0f}/{100*st['blank']/len(hard):3.0f} "
          f"fab {allst['fabricated']} wrong {allst['wrong']} refused {sum(r['score']['refused'] for r in d.values())} "
          f"turns {sum(r['turns'] for r in d.values())/len(d):4.0f} | " + " ".join(curve))
row("plain", base); row("floor instr", flo); row("ceiling instr", ceil)
for t, nm in [("cm20","choice -0.2"),("cm10","choice -0.1"),("cp10","choice +0.1"),("cp20","choice +0.2"),("im20","instr -0.2"),("ip20","instr +0.2"),("rm20","random -0.2"),("rp20","random +0.2"),
              ("revmap_m20","8B-mapped -0.2"),("revmap_p20","8B-mapped +0.2"),("revshuf_p20","shuffled +0.2")]:
    rs = load("ps_" + t); row(nm, {r["seed"]: r for r in rs if r["trims"] == 0}, rs)
