"""Tables from an amb_mech run.  python amb_mech_report.py mech1"""
import json, sys
from collections import defaultdict

import amb_office as O


def mean(x):
    x = list(x)
    return sum(x) / len(x) if x else float("nan")


def report(tag):
    rows = [json.loads(l) for l in (O.OUT / f"{tag}.jsonl").read_text().splitlines()]
    steps, sums = [r for r in rows if not r.get("summary")], [r for r in rows if r.get("summary")]
    conds = list(steps[0]["read"])
    print(f"== {tag}: {len(steps)} steps")
    for kind in sorted({s["prev"] for s in steps}):
        sub = [s for s in steps if s["prev"] == kind]
        print(f"\n-- next-step probabilities, steps after '{kind}' (n={len(sub)})")
        print(f"{'cond':13} {'P(tool)':>8} {'P(get_cities)':>13} {'P(cities|get)':>13} {'P(temp|get)':>11} {'logit tool':>10} {'cities-temp':>11}")
        for c in conds:
            g = lambda k: mean(s["read"][c][k] for s in sub)
            print(f"{c:13} {g('p_tc'):8.3f} {g('p_relist'):13.3f} {g('p_cities'):13.3f} {g('p_temp'):11.3f} {g('m0'):10.2f} {g('m1'):11.2f}")
    print("\n-- does the plain-run readout match what the model then did? (mean P(get_cities) by recorded action)")
    by = defaultdict(list)
    for s in steps:
        by[(s["prev"], s["recorded"])].append(s["read"]["plain"]["p_relist"])
    for k, v in sorted(by.items()):
        print(f"   after {k[0]:10} did {k[1]:16} n={len(v):2d}  P(get_cities)={mean(v):.3f}")
    donors = list(steps[0]["patch"])
    L = len(steps[0]["patch"][donors[0]]["0"])
    for d in donors:
        for site in ("0", "1"):
            name = "tool call vs message" if site == "0" else "_cities vs _temperature"
            use = [s for s in steps if abs(s["read"][d][f"m{site}"] - s["read"]["plain"][f"m{site}"]) > 0.5]
            eff = mean(s["read"][d][f"m{site}"] - s["read"]["plain"][f"m{site}"] for s in steps)
            print(f"\n-- {d}, site {site} ({name}): mean effect on the logit difference {eff:+.2f}; "
                  f"{len(use)} steps with |effect| > 0.5 used for shares")
            if not use:
                continue
            frac = [mean((s["patch"][d][site][l] - s["read"]["plain"][f"m{site}"]) /
                         (s["read"][d][f"m{site}"] - s["read"]["plain"][f"m{site}"]) for s in use) for l in range(L)]
            print("   share of the effect moved by patching the residual at that layer:")
            print("   " + " ".join(f"L{l}:{f:.2f}" for l, f in enumerate(frac)))
            nrm = [mean(s["norm"][d]["resid"][int(site)][l] for s in steps) for l in range(L)]
            print("   relative size of the residual change |donor - plain| / |plain|:")
            print("   " + " ".join(f"L{l}:{f:.2f}" for l, f in enumerate(nrm)))
            lin = mean(s["attr_sum"][d][site]["total"] for s in use)
            print(f"   first-order MLP-neuron estimate of the effect: {lin:+.2f} (actual {mean(s['attr_sum'][d][site]['actual'] for s in use):+.2f})")
            ks = sorted({int(k) for s in use if "neurons" in s for k in s["neurons"][d][site]})
            for k in ks:
                top = mean((s["neurons"][d][site][str(k)]["top"] - s["read"]["plain"][f"m{site}"]) /
                           (s["read"][d][f"m{site}"] - s["read"]["plain"][f"m{site}"]) for s in use if "neurons" in s)
                rnd = mean((s["neurons"][d][site][str(k)]["random"] - s["read"]["plain"][f"m{site}"]) /
                           (s["read"][d][f"m{site}"] - s["read"]["plain"][f"m{site}"]) for s in use if "neurons" in s)
                print(f"   patching {k:5d} MLP neurons (ranked on held-out steps): share moved {top:+.2f}; random neurons {rnd:+.2f}")
    for s in sums:
        print(f"\n-- top MLP neurons, {s['donor']}, site {s['site']}  (attribution by layer: "
              + " ".join(f"{l}:{v:+.2f}" for l, v in enumerate(s["attr_by_layer"]) if abs(v) > 0.05) + ")")
        for n in s["top_neurons"][:12]:
            print(f"   L{n['layer']:2d} N{n['neuron']:5d} attr {n['attr']:+.3f} same sign in {100 * n['share_pos']:.0f}% of steps; "
                  f"act plain {n['plain_act']:+.2f} -> {n['donor_act']:+.2f}; promotes {n['up'][:5]} suppresses {n['down'][:5]}")


if __name__ == "__main__":
    O.WX  # noqa
    for t in sys.argv[1:]:
        report(t)
