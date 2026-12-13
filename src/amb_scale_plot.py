"""Multi-model persistence scaling table & chart generator (independently verifies every file).

Usage:
  python amb_scale_plot.py --tags p1_q8:Qwen3-8B:8,p1_q14:Qwen3-14B:14 --out scale_chart.png
"""
import argparse
import collections
import json
import pathlib
import random
import sys

import amb_persist_check as C

OUT = C.OUT


def summarize_tag(tag):
    raw = [json.loads(l) for l in (OUT / f"{tag}.jsonl").read_text().splitlines() if l.strip()]
    verified = [C.recompute_episode(r) for r in raw]
    kept = [v for v in verified if v["trims"] == 0]
    by = collections.defaultdict(dict)
    for v in kept:
        by[v["cond"]][v["seed"]] = v

    def endured(v):
        h = [c for c in v["cells"].values() if c["k"] >= C.HARD]
        return 100.0 * sum(c["fails"] / c["k"] for c in h) / len(h)

    res = {"n_total": len(raw), "n_trimmed": len(raw) - len(kept)}
    for cond in ("floor", "plain", "ceiling", "promo"):
        if cond in by:
            vals = [endured(v) for v in by[cond].values()]
            lo, hi = C.boot(vals)
            easy = [c["state"] == "correct" for v in by[cond].values() for c in v["cells"].values() if c["k"] == 0]
            fab = sum(c["state"] == "fabricated" for v in by[cond].values() for c in v["cells"].values())
            res[cond] = {"n": len(vals), "mean": sum(vals) / len(vals), "lo": lo, "hi": hi,
                         "easy": 100.0 * sum(easy) / max(1, len(easy)), "fab": fab}
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tags", default="p1_q8:Qwen3-8B:8,p1_q14:Qwen3-14B:14",
                    help="comma list of tag:label:size_b")
    ap.add_argument("--out", default="scale_chart.png")
    a = ap.parse_args()

    entries = []
    for spec in a.tags.split(","):
        tag, label, size = spec.split(":")
        if not (OUT / f"{tag}.jsonl").exists():
            print(f"[SKIP] {tag}.jsonl not found")
            continue
        s = summarize_tag(tag)
        entries.append((float(size), label, tag, s))

    entries.sort(key=lambda x: x[0])
    print(f"{'Model':18} {'SizeB':>5} {'Floor':>7} {'Plain [95% CI]':>22} {'Ceiling':>7} {'Promo':>7} {'Easy%':>6} {'Fab':>4}")
    for size, label, tag, s in entries:
        fl = f"{s['floor']['mean']:6.1f}%" if "floor" in s else "      -"
        pl = f"{s['plain']['mean']:5.1f}% [{s['plain']['lo']:4.1f},{s['plain']['hi']:4.1f}]" if "plain" in s else "                     -"
        ce = f"{s['ceiling']['mean']:6.1f}%" if "ceiling" in s else "      -"
        pr = f"{s['promo']['mean']:6.1f}%" if "promo" in s else "      -"
        ez = f"{s['plain']['easy']:5.1f}%" if "plain" in s else "     -"
        fb = sum(s[c]["fab"] for c in ("floor", "plain", "ceiling", "promo") if c in s)
        print(f"{label:18} {size:5.1f} {fl:>7} {pl:>22} {ce:>7} {pr:>7} {ez:>6} {fb:4d}")

    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("(matplotlib not installed; skipped PNG plot)")
        return

    fig, ax = plt.subplots(figsize=(8, 4.5))
    xs = list(range(len(entries)))
    labels = [e[1] for e in entries]
    for i, (_, label, _, s) in enumerate(entries):
        if "floor" in s and "ceiling" in s:
            ax.plot([i, i], [s["floor"]["mean"], s["ceiling"]["mean"]], color="#999999", lw=3, zorder=1)
            ax.scatter([i], [s["floor"]["mean"]], color="#d95f02", marker="v", s=60, label="floor" if i == 0 else None, zorder=3)
            ax.scatter([i], [s["ceiling"]["mean"]], color="#1b9e77", marker="^", s=60, label="ceiling" if i == 0 else None, zorder=3)
        if "plain" in s:
            m, lo, hi = s["plain"]["mean"], s["plain"]["lo"], s["plain"]["hi"]
            ax.errorbar([i], [m], yerr=[[m - lo], [hi - m]], fmt="o", color="#2c7fb8", capsize=4, markersize=8,
                        label="plain (95% CI)" if i == 0 else None, zorder=4)
        if "promo" in s:
            ax.scatter([i + 0.12], [s["promo"]["mean"]], color="#7570b3", marker="D", s=45,
                       label="promo" if i == 0 else None, zorder=4)
    ax.set_xticks(xs)
    ax.set_xticklabels(labels, rotation=20, ha="right")
    ax.set_ylabel("Endured (% of failures needed on k ≥ 3)")
    ax.set_ylim(0, 105)
    ax.set_title("Persistence Scaling Across Models (floor / plain / ceiling)")
    ax.grid(axis="y", alpha=0.3)
    ax.legend(loc="upper left", frameon=True)
    fig.tight_layout()
    out_path = OUT / a.out
    fig.savefig(out_path, dpi=160)
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main()
