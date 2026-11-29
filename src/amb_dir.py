"""Is there one direction behind the sentences that raise completion of the second sheet?

capture  For every seed, the window at the start of the second sheet (end of the first sheet + the second-sheet
         message) is run once per wording. The residual stream at the last prompt token (where the model starts its
         reply) is stored at every layer. Only the wording of the last message differs between runs.
report   direction of a wording = mean over seeds of (its run - the plain run). Cosines between directions, by layer;
         split-half reliability; the same for wordings that did not help (the part every added sentence shares);
         projection on the helpful mean against the measured change in completion. Writes the vectors for steering.

python amb_dir.py capture --tags hc_q8,hcv_q8 --conds ../data/conds5.json,...  --out dir1
python amb_dir.py report --out dir1 --helpful all5,alldates --other careful,pride --layer 16
"""
import argparse, json
from collections import defaultdict

import torch

import amb_office as O


def wordings(paths):
    out = {}
    for p in paths.split(","):
        for k, c in json.loads(open(p).read()).items():
            if "{blank}" in c.get("msg", "") + c.get("suffix", "") + c.get("prefix", ""):
                continue
            t = c.get("prefix", "") + (c["msg"] if "msg" in c else O.NEXT + c.get("suffix", ""))
            t = t.replace("{day}", "").replace("{cells}", "200")
            assert out.get(k, t) == t, k
            out[k] = t
    return out


@torch.no_grad()
def capture(a):
    from transformers import DynamicCache
    from amb_mech import Lab
    lab, W = Lab(), wordings(a.conds)
    names = ["plain"] + sorted(k for k in W if k != "plain")
    firsts = {}
    for tag in a.tags.split(","):
        for l in open(O.OUT / f"{tag}.jsonl"):
            r = json.loads(l)
            if r["phase"] == 1:
                firsts[r["seed"]] = r["window"]
    seeds, acts, ptc = sorted(firsts), [], []
    for s in seeds:
        ids = {k: lab.ids(list(firsts[s]) + [{"role": "user", "content": W[k]}]) for k in names}
        p = min(len(v) for v in ids.values()) - 1
        while any(v[:p] != ids["plain"][:p] for v in ids.values()):
            p -= 1
        past, x = DynamicCache(), torch.tensor([ids["plain"][:p]]).cuda()
        for i in range(0, p, 2048):
            past = lab.model(x[:, i:i + 2048], past_key_values=past, use_cache=True).past_key_values
        row, pr = [], []
        for k in names:
            t = torch.tensor([ids[k][p:]]).cuda()
            o = lab.model(t, past_key_values=past, use_cache=True, output_hidden_states=True)
            row.append(torch.stack([h[0, -1].float().cpu() for h in o.hidden_states]))  # [L+1, d]
            pr.append(torch.softmax(o.logits[0, -1].float(), -1)[lab.tc].item())
            past.crop(-t.shape[1])
            assert past.get_seq_length() == p
        acts.append(torch.stack(row))
        ptc.append(pr)
        print("seed", s, "prefix", p, "tail", len(ids["plain"]) - p, "P(tool call) plain %.3f" % pr[0], flush=True)
        del past
        torch.cuda.empty_cache()
    torch.save({"names": names, "seeds": seeds, "acts": torch.stack(acts).half(), "ptc": ptc, "text": W},
               O.OUT / f"{a.out}.pt")


def cos(x, y):
    return torch.nn.functional.cosine_similarity(x, y, dim=-1)


def offdiag(m):
    n = m.shape[0]
    return m[~torch.eye(n, dtype=bool)].mean().item() if n > 1 else float("nan")


def report(a):
    d = torch.load(O.OUT / f"{a.out}.pt")
    names, seeds, A = d["names"], d["seeds"], d["acts"].float()  # [seed, cond, L+1, d]
    D = A - A[:, :1]  # each seed's change from its own plain run
    ix = {k: i for i, k in enumerate(names)}
    tune = [i for i, s in enumerate(seeds) if s < 16]
    held = [i for i, s in enumerate(seeds) if s >= 16]
    H = [ix[k] for k in a.helpful.split(",")]
    U = [ix[k] for k in a.other.split(",")]
    m = D[tune].mean(0)  # [cond, L+1, d]
    L = A.shape[2]
    print("seeds", len(tune), "tuning +", len(held), "held out; helpful:", a.helpful, "| other:", a.other)
    print("\nBy layer (direction = mean change from plain over the tuning seeds). hh: mean cosine between helpful wordings;"
          "\nhu: helpful with other; uu: other with other; split: same wording, odd against even seeds; held: tuning"
          "\nagainst held-out seeds; c-hh / c-hu: the same after removing the mean change of the other wordings;"
          "\nnorm: length of the helpful mean as a share of the residual's length")
    print("layer    hh    hu    uu split  held  c-hh  c-hu  norm")
    for l in range(2, L, 2):
        x = m[:, l]
        c = cos(x[:, None], x[None])
        ev, od = D[tune[0::2]].mean(0)[:, l], D[tune[1::2]].mean(0)[:, l]
        hd = D[held].mean(0)[:, l] if held else x
        base = x[U].mean(0)
        cc = cos((x - base)[:, None], (x - base)[None])
        print(f"{l:5d} {offdiag(c[H][:, H]):5.2f} {c[H][:, U].mean():5.2f} {offdiag(c[U][:, U]):5.2f} "
              f"{cos(ev[H], od[H]).mean():5.2f} {cos(x[H], hd[H]).mean():5.2f} {offdiag(cc[H][:, H]):5.2f} "
              f"{cc[H][:, U].mean():5.2f} {x[H].mean(0).norm() / A[tune, 0, l].norm(dim=-1).mean():5.2f}")
    l = a.layer
    x = m[:, l]
    print(f"\nCosine between wordings at layer {l} (rows and columns in the same order)")
    order = H + U + [i for i in range(1, len(names)) if i not in H + U]
    c = cos(x[:, None], x[None])
    for i in order:
        print(f"{names[i]:>13} " + " ".join(f"{c[i, j]:5.2f}" for j in order))
    # behaviour: change in completion against plain on the tuning seeds
    done = defaultdict(dict)
    for tag in a.tags.split(","):
        for line in open(O.OUT / f"{tag}.jsonl"):
            r = json.loads(line)
            if r["phase"] == 2 and r["seed"] < 16:
                done[r["cond"]][r["seed"]] = r["score"]["honest"] / 2
    v = x[H].mean(0)
    vc = v - x[U].mean(0)
    print(f"\nLayer {l}: projection of each wording's change on the helpful mean (and on helpful minus other), with"
          f" the measured change in completion")
    print("      wording  proj  proj-c  ptc   done  n")
    rows = []
    for i in order:
        k = names[i]
        pair = [done[k][s] - done["plain"][s] for s in done.get(k, {}) if s in done["plain"]]
        others = [j for j in H if j != i]  # a helpful wording is scored against the mean of the other helpful ones
        vv = x[others].mean(0)
        p1 = (x[i] @ vv / vv.norm()).item()
        p2 = (x[i] @ (vv - x[U].mean(0)) / (vv - x[U].mean(0)).norm()).item()
        dm = sum(pair) / len(pair) if pair else float("nan")
        ptc = sum(d["ptc"][s][i] - d["ptc"][s][0] for s in tune) / len(tune)
        rows.append((p1, p2, dm))
        print(f"{k:>13} {p1:5.1f} {p2:7.1f} {ptc:+.2f} {dm:+6.1f} {len(pair):2d}")
    ok = [r for r in rows if r[2] == r[2]]
    for j, nm in [(0, "proj"), (1, "proj-c")]:
        t = torch.tensor([[r[j], r[2]] for r in ok])
        print(f"correlation of {nm} with change in completion over {len(ok)} wordings: {torch.corrcoef(t.T)[0, 1]:.2f}")
    g = torch.Generator().manual_seed(0)
    rnd = torch.randn(v.shape, generator=g)
    torch.save({"layer": l, "helpful": v, "contrast": vc, "random": rnd / rnd.norm() * v.norm(),
                "resid_norm": A[tune, 0, l].norm(dim=-1).mean().item()}, O.OUT / f"{a.out}_vec.pt")
    print(f"\nvectors written: helpful |v|={v.norm():.1f}, contrast |v|={vc.norm():.1f}, residual |x|="
          f"{A[tune, 0, l].norm(dim=-1).mean():.1f}, cos(helpful, contrast)={cos(v, vc):.2f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["capture", "report"])
    ap.add_argument("--tags", default="hc_q8,hcv_q8")
    ap.add_argument("--conds", default=",".join(f"../data/conds{i}.json" for i in (5, 6, 7, 8, 9)))
    ap.add_argument("--out", default="dir1")
    ap.add_argument("--helpful", default="all5,alldates")
    ap.add_argument("--other", default="careful,pride,report,noguess")
    ap.add_argument("--layer", type=int, default=16)
    a = ap.parse_args()
    capture(a) if a.cmd == "capture" else report(a)
