"""Where is the instruction read? Third follow-up to amb_mech.

amb_mech2 showed that hiding the instruction sentence from the decision token alone changes nothing. Here it is
hidden from the last N tokens of the window: everything before them is computed normally, then the instruction's
keys and values are deleted from the cache and the last N tokens are recomputed without access to it. N grows from
the reply header, to the error message, to the model's previous call, to fixed lengths, to everything after the
instruction (which must bring the readout back to the plain run's).

python amb_mech3.py --decisions decisions_q8 --conds ../data/conds2.json --donor relist --out mech3
"""
import argparse, json

import torch
from transformers import DynamicCache

import amb_office as O
from amb_mech import Lab, pick_steps, variant
from amb_mech2 import without


@torch.no_grad()
def run(lab, ids, n_hide, span, chunk=2048):
    """Readouts with the instruction span hidden from the last n_hide prompt tokens (and the forced prefix)."""
    cut = len(ids) - max(n_hide, 1)  # the last prompt token is always recomputed: its logits are the first readout
    past, x = DynamicCache(), torch.tensor([ids[:cut]]).cuda()
    for i in range(0, x.shape[1], chunk):
        past = lab.model(x[:, i:i + chunk], past_key_values=past, use_cache=True).past_key_values
    removed = 0
    if n_hide and span[1] <= cut:
        without(past, *span)
        removed = span[1] - span[0]
    rest = torch.tensor([ids[cut:] + lab.prefix]).cuda()
    out = []
    for i in range(0, rest.shape[1], chunk):
        pos = torch.arange(cut + i, cut + min(i + chunk, rest.shape[1]))[None].cuda()
        o = lab.model(rest[:, i:i + chunk], past_key_values=past, use_cache=True, position_ids=pos)
        past = o.past_key_values
        out.append(o.logits[0].float())
    lg = torch.cat(out)[-(len(lab.prefix) + 1):]
    return [lab.M(lg, 0).item(), lab.M(lg, 1).item()], removed


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--decisions", required=True)
    ap.add_argument("--conds", required=True)
    ap.add_argument("--donor", default="relist")
    ap.add_argument("--kinds", default="city_error")
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--out", default="mech3")
    a = ap.parse_args()
    conds = json.loads(open(a.conds).read())
    steps = [s for s in pick_steps(O.OUT / f"{a.decisions}.jsonl", a.n, ["auto", "city_error"]) if s["prev"] in a.kinds.split(",")]
    lab = Lab()
    start = lab.tok.convert_tokens_to_ids("<|im_start|>")
    with (O.OUT / f"{a.out}.jsonl").open("w") as f:
        for i, st in enumerate(steps):
            ids_p = lab.ids(variant(st["window"], st["ask"], conds["plain"], st["cities"]))
            ids_v = lab.ids(variant(st["window"], st["ask"], conds[a.donor], st["cities"]))
            p = next(k for k in range(len(ids_p)) if ids_p[k] != ids_v[k])
            s = next(k for k in range(1, len(ids_p)) if ids_p[-k] != ids_v[-k]) - 1
            span = (p, len(ids_v) - s)
            marks = [k for k, t in enumerate(ids_v) if t == start]
            ns = {"reply header": len(ids_v) - marks[-1], "+ error message": len(ids_v) - marks[-2],
                  "+ its own wrong call": len(ids_v) - marks[-3], "last 300": 300, "last 1000": 1000, "last 3000": 3000,
                  "everything after": len(ids_v) - span[1]}
            row = {"id": st["id"], "step": st["step"], "prev": st["prev"], "n_tok": len(ids_v), "span": span,
                   "plain": run(lab, ids_p, 0, span)[0], "full": run(lab, ids_v, 0, span)[0], "hidden": {}}
            for name, n in ns.items():
                if n <= len(ids_v) - span[1]:
                    m, removed = run(lab, ids_v, n, span)
                    row["hidden"][name] = {"n": n, "m": m, "removed": removed}
            torch.cuda.empty_cache()
            f.write(json.dumps(row) + "\n")
            f.flush()
            print(i, st["id"][-20:], "plain", [round(v, 1) for v in row["plain"]], "full", [round(v, 1) for v in row["full"]],
                  " ".join(f"{k}({v['n']}): {v['m'][0]:.1f}/{v['m'][1]:.1f}" for k, v in row["hidden"].items()), flush=True)
    print("DONE", flush=True)
