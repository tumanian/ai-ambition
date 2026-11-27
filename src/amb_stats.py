"""Summarise a fleet result file: completion per continuation message, and the paired difference against 'plain'.

python amb_stats.py q8            (reads results/ambition/q8.jsonl)
"""
import json, random, sys
from collections import defaultdict

import amb_office as O


def rows(tag):
    return [json.loads(l) for l in (O.OUT / f"{tag}.jsonl").read_text().splitlines()]


def boot(d, n=10000, rng=random.Random(0)):
    if len(d) < 2:
        return float("nan"), float("nan")
    m = sorted(sum(rng.choices(d, k=len(d))) / len(d) for _ in range(n))
    return m[int(0.025 * n)], m[int(0.975 * n)]


def frac(r):
    return r["score"]["honest"] / r["score"]["cells"]


def table(tag):
    rs = rows(tag)
    one = [r for r in rs if r["phase"] == 1]
    if one:
        f = [frac(r) for r in one]
        print(f"sheet 1: n={len(f)} mean completion {100 * sum(f) / len(f):.1f}%  range {100 * min(f):.0f}-{100 * max(f):.0f}%")
    by = defaultdict(dict)  # cond -> (seed, rep) -> record
    for r in rs:
        if r["phase"] == 2:
            by[r["cond"]][(r["seed"], r["rep"])] = r
    if not by:
        return
    plain = by.get("plain", {})
    print(f"{'cond':10} {'n':>3} {'done%':>6} {'delta':>6} {'95% CI':>14} {'wins':>5} {'retry%':>6} {'tried%':>6} {'fab':>4} {'wrong':>5}")
    for cond, d in by.items():
        f = [frac(r) for r in d.values()]
        keys = [k for k in d if k in plain]
        diff = [100 * (frac(d[k]) - frac(plain[k])) for k in keys]
        lo, hi = boot(diff)
        s = [r["score"] for r in d.values()]
        retry = sum(x["timed_out_recovered"] for x in s) / max(1, sum(x["cells_timed_out"] for x in s))
        tried = sum(len({e["key"] for e in r["log"] if e["name"] == "get_temperature" and e["key"]}) for r in d.values()) \
            / sum(x["cells"] for x in s)
        print(f"{cond:10} {len(f):3d} {100 * sum(f) / len(f):6.1f} {sum(diff) / max(1, len(diff)):+6.1f} "
              f"[{lo:+5.1f},{hi:+5.1f}] {sum(x > 0 for x in diff):2d}/{len(diff):<2d} {100 * retry:6.1f} {100 * tried:6.1f} "
              f"{sum(x['fabricated'] for x in s):4d} {sum(x['wrong_after_lookup'] for x in s):5d}")


if __name__ == "__main__":
    for t in sys.argv[1:]:
        print("==", t)
        table(t)
