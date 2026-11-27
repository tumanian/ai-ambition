"""Contrast study at the steps where a sheet is won or lost.

Input: decision steps rebuilt by amb_replay (the exact window the model saw) and a conditions file. For each
step the continuation message in the window is swapped for each condition's wording; nothing else changes. Then:

  read     next-step probabilities per condition: P(tool call), and which tool (get_cities = getting its bearings)
  capture  residual stream, MLP output and MLP neuron activations at two sites, all layers
             site 0: the last prompt token (the model decides tool call vs message)
             site 1: after '<tool_call>{"name": "get' (the model decides _cities vs _temperature)
  patch    residual at one layer and site moved from condition B's run into the plain run: share of the effect moved
  neurons  gradient x difference attribution per MLP neuron, then the top-k neurons patched for real, against
           random neurons of the same layers. Neurons are ranked on half of the steps and tested on the other half.

python amb_mech.py --decisions decisions_q8b --conds ../data/conds2.json --donors relist,promo --out mech1
"""
import argparse, json, random
from collections import defaultdict

import torch
from transformers import DynamicCache

import amb_office as O
import steer

DAY = "It is now Wednesday 25 November, 09:00. "


class Lab:
    def __init__(self):
        self.model, self.tok = steer.load()
        self.model.requires_grad_(False)  # gradients are taken with respect to activations only
        self.layers = self.model.model.layers
        self.L = len(self.layers)
        pre = lambda n: self.tok('<tool_call>\n{"name": "' + n, add_special_tokens=False).input_ids
        self.prefix = pre("get")  # <tool_call> \n {" name ": _" get
        self.tc = self.prefix[0]
        self.t = {k: pre(v)[len(self.prefix)] for k, v in [("cities", "get_cities"), ("temp", "get_temperature"),
                                                            ("dates", "get_dates"), ("cell", "get_cell_value")]}
        self.t_get, self.t_set = self.prefix[-1], pre("set")[-1]
        self.S = [0, len(self.prefix)]  # index in the tail of site 0 and site 1

    def ids(self, msgs):
        text = self.tok.apply_chat_template(msgs, tools=O.TOOLS, tokenize=False, add_generation_prompt=True,
                                            enable_thinking=False)
        return self.tok(text, add_special_tokens=False).input_ids

    @torch.no_grad()
    def context(self, ids, chunk=2048):
        """KV cache of everything but the last prompt token."""
        past, x = DynamicCache(), torch.tensor([ids[:-1]]).cuda()
        for i in range(0, x.shape[1], chunk):
            past = self.model(x[:, i:i + chunk], past_key_values=past, use_cache=True).past_key_values
        return past

    def tail(self, past, last, hooks=(), grad=False):
        """Run [last prompt token] + forced prefix after the cached context. -> logits [len, vocab] (float32)."""
        n = past.get_seq_length()
        x = torch.tensor([[last] + self.prefix]).cuda()
        hs = [m.register_forward_pre_hook(f) if pre else m.register_forward_hook(f) for m, f, pre in hooks]
        try:
            with torch.set_grad_enabled(grad):
                emb = self.model.get_input_embeddings()(x).detach().requires_grad_(grad)
                out = self.model(inputs_embeds=emb, past_key_values=past, use_cache=True).logits[0].float()
        finally:
            for h in hs:
                h.remove()
            past.crop(-x.shape[1])  # this transformers version: negative = tokens to remove
            if grad:  # the cropped cache must not keep a handle on this pass's graph
                for c in past.layers:
                    c.keys, c.values = c.keys.detach(), c.values.detach()
            assert past.get_seq_length() == n
        return out

    def metrics(self, lg):
        lp0, lp1 = torch.log_softmax(lg[0], -1), torch.log_softmax(lg[self.S[1]], -1)
        lpn = torch.log_softmax(lg[self.S[1] - 1], -1)
        p_tc = lp0[self.tc].exp().item()
        m0 = (lp0[self.tc] - torch.log1p(-lp0[self.tc].exp().clamp(max=1 - 1e-6))).item()  # logit of P(tool call)
        m1 = (lg[self.S[1]][self.t["cities"]] - lg[self.S[1]][self.t["temp"]]).item()
        names = {k: lp1[v].exp().item() for k, v in self.t.items()}
        return {"p_tc": p_tc, "m0": m0, "m1": m1, "p_get": lpn[self.t_get].exp().item(), **{"p_" + k: v for k, v in names.items()},
                "p_relist": p_tc * lpn[self.t_get].exp().item() * names["cities"],
                "top0": self.tok.decode([lg[0].argmax().item()])}

    def M(self, lg, site):
        if site == 0:
            lp = torch.log_softmax(lg[0], -1)[self.tc]
            return lp - torch.log1p(-lp.exp().clamp(max=1 - 1e-6))
        return lg[self.S[1]][self.t["cities"]] - lg[self.S[1]][self.t["temp"]]

    def capture(self, past, last, grad_site=None):
        """-> logits, resid [L, 2, d], neurons [L, 2, m], mlp_out [L, 2, d] (+ d M/d neurons [L, m] at grad_site)."""
        res, neu, mo, keep = [None] * self.L, [None] * self.L, [None] * self.L, [None] * self.L
        hooks = []
        for l, layer in enumerate(self.layers):
            def h_res(m, i, o, l=l):
                res[l] = (o[0] if isinstance(o, tuple) else o)[0, self.S].detach().float().cpu()

            def h_neu(m, i, l=l):
                if grad_site is not None:
                    i[0].retain_grad()
                    keep[l] = i[0]
                neu[l] = i[0][0, self.S].detach().float().cpu()

            def h_mo(m, i, o, l=l):
                mo[l] = o[0, self.S].detach().float().cpu()
            hooks += [(layer, h_res, False), (layer.mlp.down_proj, h_neu, True), (layer.mlp, h_mo, False)]
        lg = self.tail(past, last, hooks, grad=grad_site is not None)
        out = [lg.detach(), torch.stack(res), torch.stack(neu), torch.stack(mo)]
        if grad_site is not None:
            self.M(lg, grad_site).backward()
            out.append(torch.stack([k.grad[0, self.S[grad_site]].float().cpu() for k in keep]))
        return out

    @torch.no_grad()
    def patch_resid(self, past, last, layer, site, vec):
        def h(m, i, o):
            t = o[0] if isinstance(o, tuple) else o
            t[0, self.S[site]] = vec.to(t.dtype).cuda()
            return o
        return self.M(self.tail(past, last, [(self.layers[layer], h, False)]), site).item()

    @torch.no_grad()
    def patch_neurons(self, past, last, site, picks, donor):
        """picks: {layer: [neuron ids]}; donor: neurons [L, 2, m] from the other condition's run."""
        hooks = []
        for l, idx in picks.items():
            def h(m, i, l=l, idx=idx):
                i[0][0, self.S[site], idx] = donor[l, site, idx].to(i[0].dtype).cuda()
            hooks.append((self.layers[l].mlp.down_proj, h, True))
        return self.M(self.tail(past, last, hooks), site).item()


def variant(window, ask, c, cities):
    i = 1 if ask is None else next(k for k, m in enumerate(window) if m["role"] == "user" and m["content"] == ask)
    msgs = [dict(m) for m in window]  # ask None: a first sheet, whose task message is the second message
    if c.get("list"):  # the city list put back right after the task message, as it was before the trim
        return msgs[:i + 1] + [{"role": "assistant", "content": "", "tool_calls": [{"type": "function", "function": {
            "name": "get_cities", "arguments": {}}}]}, {"role": "tool", "content": json.dumps(cities, ensure_ascii=False)}] + msgs[i + 1:]
    if ask is None:
        msgs[i]["content"] += c.get("suffix", "")
    else:
        msgs[i]["content"] = (c["msg"] if "msg" in c else O.NEXT + c.get("suffix", "")).replace("{day}", DAY)
    return msgs


def pick_steps(path, n, kinds):
    """Plain second sheets and first sheets: per sheet, the first step of each kind after the trim with the city list gone."""
    d = [json.loads(l) for l in open(path)]
    d = [x for x in d if x["cond"] in ("plain", "sheet1") and x["after_trim"] and not x["list_in_window"] and x["prev"] in kinds]
    seen, out = set(), []
    for x in d:
        if (x["id"], x["prev"]) not in seen:
            seen.add((x["id"], x["prev"]))
            out.append(x)
    random.Random(0).shuffle(out)
    return out[:n]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--decisions", required=True)
    ap.add_argument("--conds", required=True)
    ap.add_argument("--donors", default="relist,promo", help="conditions whose activations are patched into the plain run")
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--kinds", default="auto,city_error")
    ap.add_argument("--ks", default="10,30,100,300,1000")
    ap.add_argument("--out", default="mech")
    a = ap.parse_args()
    conds = json.loads(open(a.conds).read())
    conds["list_back"] = {"list": True}
    donors = a.donors.split(",")
    steps = pick_steps(O.OUT / f"{a.decisions}.jsonl", a.n, a.kinds.split(","))
    print(len(steps), "steps", flush=True)
    lab = Lab()
    L = lab.L
    rows, attr, store = [], {d: {0: [], 1: []} for d in donors}, []
    for si, st in enumerate(steps):
        acts, row = {}, {"id": st["id"], "step": st["step"], "prev": st["prev"], "recorded": st["call"] or "say",
                     "relisted_later": st["relisted_later"], "phase": st["phase"], "read": {}}
        for name, c in conds.items():
            ids = lab.ids(variant(st["window"], st["ask"], c, st["cities"]))
            past = lab.context(ids)
            if name == "plain":
                lg, res, neu, mo, g0 = lab.capture(past, ids[-1], grad_site=0)
                g1 = lab.capture(past, ids[-1], grad_site=1)[4]
                plain = (past, ids[-1], res, neu, mo, (g0, g1))
            else:
                lg, res, neu, mo = lab.capture(past, ids[-1])
                if name in donors:
                    acts[name] = (res, neu, mo)
                del past
            row["read"][name] = lab.metrics(lg)
            row["read"][name]["n_tok"] = len(ids)
        past, last, res0, neu0, mo0, grads = plain
        row["patch"], row["norm"] = {}, {}
        for d in donors:
            res, neu, mo = acts[d]
            row["norm"][d] = {"resid": [((res[:, s] - res0[:, s]).norm(dim=-1) / res0[:, s].norm(dim=-1)).tolist() for s in (0, 1)]}
            row["patch"][d] = {}
            for site in (0, 1):
                base, full = row["read"]["plain"][f"m{site}"], row["read"][d][f"m{site}"]
                row["patch"][d][site] = [lab.patch_resid(past, last, l, site, res[l, site]) for l in range(L)]
                att = (neu[:, site] - neu0[:, site]) * grads[site]  # [L, m]: first-order share of the change in M
                attr[d][site].append(att)
                row.setdefault("attr_sum", {}).setdefault(d, {})[site] = {
                    "total": att.sum().item(), "by_layer": att.sum(1).tolist(), "actual": full - base}
        store.append({"past_free": None, "neu": {d: acts[d][1] for d in donors}, "res": {d: acts[d][0] for d in donors},
                      "res0": res0, "neu0": neu0, "mo0": mo0, "mo": {d: acts[d][2] for d in donors}})
        # neuron test on this step uses neurons ranked on the other half of the steps, so it runs in a second pass
        store[-1]["ctx"] = (lab.ids(variant(st["window"], st["ask"], conds["plain"], st["cities"])))
        rows.append(row)
        del past, plain
        torch.cuda.empty_cache()
        r = row["read"]
        print(si, st["id"][-22:], st["prev"], "rec", row["recorded"], "|", " ".join(
            f"{k}: tc {v['p_tc']:.2f} relist {v['p_relist']:.2f}" for k, v in r.items()), flush=True)

    # ---- neurons: rank on even steps, test on odd steps (and the reverse)
    ks = [int(k) for k in a.ks.split(",")]
    m = store[0]["neu0"].shape[-1]
    rng = random.Random(0)
    for d in donors:
        for site in (0, 1):
            A = torch.stack(attr[d][site])  # [steps, L, m]
            for half in (0, 1):
                train = [i for i in range(len(store)) if i % 2 == half]
                test = [i for i in range(len(store)) if i % 2 != half]
                if not train or not test:
                    continue
                mean = A[train].mean(0)
                order = mean.flatten().argsort(descending=True)
                for i in test:
                    past = lab.context(store[i]["ctx"])
                    last = store[i]["ctx"][-1]
                    res = {}
                    for k in ks:
                        top = defaultdict(list)
                        for j in order[:k].tolist():
                            top[j // m].append(j % m)
                        rnd = {l: rng.sample(range(m), len(v)) for l, v in top.items()}
                        res[k] = {"top": lab.patch_neurons(past, last, site, top, store[i]["neu"][d]),
                                  "random": lab.patch_neurons(past, last, site, rnd, store[i]["neu"][d])}
                    rows[i].setdefault("neurons", {}).setdefault(d, {})[site] = res
                    del past
                    torch.cuda.empty_cache()
            order = A.mean(0).flatten().argsort(descending=True)[:200].tolist()
            W = lab.model.lm_head.weight
            norm = lab.model.model.norm
            top = []
            for j in order[:40]:
                l, n = j // m, j % m
                with torch.no_grad():
                    w = lab.layers[l].mlp.down_proj.weight[:, n]
                    lens = (norm(w[None].to(W.dtype)) @ W.T)[0].float()
                top.append({"layer": l, "neuron": n, "attr": A.mean(0)[l, n].item(),
                            "share_pos": (A[:, l, n] > 0).float().mean().item(),
                            "plain_act": torch.stack([s["neu0"][l, site, n] for s in store]).mean().item(),
                            "donor_act": torch.stack([s["neu"][d][l, site, n] for s in store]).mean().item(),
                            "up": [lab.tok.decode([t]) for t in lens.topk(8).indices.tolist()],
                            "down": [lab.tok.decode([t]) for t in (-lens).topk(8).indices.tolist()]})
            rows.append({"summary": True, "donor": d, "site": site, "top_neurons": top,
                         "attr_by_layer": A.mean(0).sum(1).tolist(),
                         "attr_top_share": {k: (A.mean(0).flatten().sort(descending=True).values[:k].sum() / A.mean(0).sum()).item()
                                            for k in ks}})
    # mean residual and MLP-output differences (donor - plain), for direction analyses offline
    torch.save({d: {"resid": torch.stack([s["res"][d] - s["res0"] for s in store]).mean(0),
                    "mlp_out": torch.stack([s["mo"][d] - s["mo0"] for s in store]).mean(0),
                    "resid_each": torch.stack([s["res"][d] - s["res0"] for s in store]).half()} for d in donors},
               O.OUT / f"{a.out}_diffs.pt")
    with (O.OUT / f"{a.out}.jsonl").open("w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print("DONE", flush=True)
