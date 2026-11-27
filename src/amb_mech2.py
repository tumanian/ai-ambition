"""Two follow-ups to amb_mech, on the same steps.

  direction  Is the effect one direction? The mean residual change (condition - plain) over the other half of the
             steps of the same kind is added at one layer, at the decision token of a plain run.
  knockout   Does the decision token read the instruction directly? In the condition's own run, the keys and values
             of the instruction sentence's tokens are deleted from the cache, so the decision tokens cannot attend
             to them (every earlier token still could). Control: the same number of tokens deleted just before it.

python amb_mech2.py --decisions decisions_q8 --conds ../data/conds2.json --donors relist,promo --diffs mech1_diffs --out mech2
"""
import argparse, json

import torch

import amb_office as O
from amb_mech import Lab, pick_steps, variant


def tail_pos(lab, past, last, n_true, hooks=()):
    """lab.tail, but the new tokens keep their true positions although the cache is shorter."""
    n = past.get_seq_length()
    x = torch.tensor([[last] + lab.prefix]).cuda()
    hs = [m.register_forward_hook(f) for m, f in hooks]
    try:
        with torch.no_grad():
            pos = torch.arange(n_true, n_true + x.shape[1])[None].cuda()
            out = lab.model(x, past_key_values=past, use_cache=True, position_ids=pos).logits[0].float()
    finally:
        for h in hs:
            h.remove()
        past.crop(-x.shape[1])
        assert past.get_seq_length() == n
    return out


def without(past, a, b):
    """Delete cache positions [a, b). Returns the originals for restore()."""
    keep = []
    for c in past.layers:
        keep.append((c.keys, c.values))
        c.keys = torch.cat([c.keys[:, :, :a], c.keys[:, :, b:]], 2)
        c.values = torch.cat([c.values[:, :, :a], c.values[:, :, b:]], 2)
    return keep


def restore(past, keep):
    for c, (k, v) in zip(past.layers, keep):
        c.keys, c.values = k, v


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--decisions", required=True)
    ap.add_argument("--conds", required=True)
    ap.add_argument("--donors", default="relist,promo")
    ap.add_argument("--diffs", default="mech1_diffs")
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--kinds", default="auto,city_error")
    ap.add_argument("--out", default="mech2")
    a = ap.parse_args()
    conds = json.loads(open(a.conds).read())
    donors = a.donors.split(",")
    steps = pick_steps(O.OUT / f"{a.decisions}.jsonl", a.n, a.kinds.split(","))
    D = {d: v["resid_each"].float() for d, v in torch.load(O.OUT / f"{a.diffs}.pt").items()}  # [steps, L, 2, d]
    assert D[donors[0]].shape[0] == len(steps)
    lab = Lab()
    L = lab.L
    with (O.OUT / f"{a.out}.jsonl").open("w") as f:
        for i, st in enumerate(steps):
            row = {"id": st["id"], "step": st["step"], "prev": st["prev"], "direction": {}, "knockout": {}}
            ids_p = lab.ids(variant(st["window"], st["ask"], conds["plain"], st["cities"]))
            past = lab.context(ids_p)
            lg = lab.tail(past, ids_p[-1])
            row["plain"] = [lab.M(lg, 0).item(), lab.M(lg, 1).item()]
            train = [j for j, s in enumerate(steps) if j % 2 != i % 2 and s["prev"] == st["prev"]]
            for d in donors:
                vec = D[d][train].mean(0)  # [L, 2, dim]
                row["direction"][d] = {}
                for site in (0, 1):
                    res = []
                    for l in range(L):
                        def h(m, inp, o, l=l, site=site):
                            t = o[0] if isinstance(o, tuple) else o
                            t[0, lab.S[site]] += vec[l, site].to(t.dtype).cuda()
                            return o
                        with torch.no_grad():
                            res.append(lab.M(lab.tail(past, ids_p[-1], [(lab.layers[l], h, False)]), site).item())
                    row["direction"][d][site] = res
            del past
            torch.cuda.empty_cache()
            for d in donors:
                ids_v = lab.ids(variant(st["window"], st["ask"], conds[d], st["cities"]))
                p = next(k for k in range(len(ids_p)) if ids_p[k] != ids_v[k])
                s = next(k for k in range(1, len(ids_p)) if ids_p[-k] != ids_v[-k]) - 1  # common suffix length
                a0, b0 = p, len(ids_v) - s
                past = lab.context(ids_v)
                n_true = len(ids_v) - 1
                out = {"span": [a0, b0], "text": lab.tok.decode(ids_v[a0:b0])}
                lg = tail_pos(lab, past, ids_v[-1], n_true)
                out["full"] = [lab.M(lg, 0).item(), lab.M(lg, 1).item()]
                for name, (x, y) in {"instruction": (a0, b0), "control": (a0 - (b0 - a0), a0)}.items():
                    keep = without(past, x, y)
                    lg = tail_pos(lab, past, ids_v[-1], n_true)
                    restore(past, keep)
                    out[name] = [lab.M(lg, 0).item(), lab.M(lg, 1).item()]
                row["knockout"][d] = out
                del past
                torch.cuda.empty_cache()
            f.write(json.dumps(row) + "\n")
            f.flush()
            k = row["knockout"][donors[0]]
            print(i, st["id"][-20:], st["prev"], "plain", [round(v, 1) for v in row["plain"]], "full", [round(v, 1) for v in k["full"]],
                  "no-instruction", [round(v, 1) for v in k["instruction"]], "control", [round(v, 1) for v in k["control"]],
                  "| direction best", [round(max(row["direction"][donors[0]][s]), 1) for s in (0, 1)], repr(k["text"][:40]), flush=True)
    print("DONE", flush=True)
