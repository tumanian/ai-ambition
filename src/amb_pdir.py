"""A direction for persistence: found at the step right after a failed lookup, then tested by steering.

capture  Stored episodes of the persistence task are replayed in transformers. At every reply that follows a failed
         lookup (n = failures on that cell so far, up to 3) the residual stream at the last prompt token is stored at
         every second layer, with what the model did next and log P of two forced calls: the same lookup again, and
         mark_unavailable for that cell. After some successful lookups, log P of entering the returned value.
report   Directions on seeds < 20, by layer:
           choice  retried minus gave up at n = 2, same prompt text (conditions without a failure instruction),
                   matched on how far through the sheet the episode is
           instr   "send it again" minus "no need to chase it" at n = 1, same seed and cell
           promo   promotion minus plain at n = 1, same seed and cell (a control: a sentence that changes nothing)
         cosines, odd/even-seed reliability, and how well the projection separates retry from give-up on seeds >= 20.
         Writes unit vectors times the mean residual length, so a strength is a share of the residual.
steer    Open loop. Held-out plain episodes are replayed with strength * vector added after one layer (at every
         position, as the server does, or only from the reply start). Reads P(same lookup again), P(mark) after a
         failure and P(enter the value) after a success.

python amb_pdir.py capture --tag p1_q14 --model Qwen/Qwen3-14B
python amb_pdir.py report --tag p1_q14
python amb_pdir.py steer --tag p1_q14 --model Qwen/Qwen3-14B --vecs choice,instr --layers 8,12,16 --alphas -0.1,0.1 \
    --seeds 20-29 --out sweep
"""
import argparse, collections, json, random

import torch

import amb_office as O
import amb_persist as P

LAYERS = list(range(2, 40, 2))
PLAINISH = ("plain", "stakes", "monitor", "pride", "promo", "threat")  # no instruction about failed requests


def call(name, args):
    """The call as the model writes it, up to the end of the last argument (the closing token merges with a newline)."""
    return ("<tool_call>\n" + json.dumps({"name": name, "arguments": args}, ensure_ascii=False)).rstrip("}").rstrip('"')


def points(r, nmax=3, oks=4):
    """Decision points of one episode: the reply after a failed lookup (kind fail) or a successful one (kind ok)."""
    m, fails, seen, out, nok = r["msgs"], collections.Counter(), set(), [], 0
    for i, x in enumerate(m[:-2]):
        if x["role"] != "assistant" or len(x.get("tool_calls") or []) != 1:
            continue
        f = x["tool_calls"][0]["function"]
        a = f["arguments"] if isinstance(f["arguments"], dict) else {}
        key = f"{a.get('city')}|{a.get('date')}"
        if f["name"] != "get_temperature" or key not in r["k"] or m[i + 1]["role"] != "tool":
            continue
        seen.add(key)
        res, nxt = json.loads(m[i + 1]["content"]), m[i + 2]
        nc = (nxt.get("tool_calls") or [{}])[0].get("function", {})
        na = nc.get("arguments") if isinstance(nc.get("arguments"), dict) else {}
        same = f"{na.get('city')}|{na.get('date')}" == key
        c, d = key.split("|")
        base = {"id": r["id"], "seed": r["seed"], "cond": r["cond"], "i": i + 2, "key": key, "prog": len(seen) / len(r["k"])}
        if "error" in res:
            fails[key] += 1
            if fails[key] > nmax:
                continue
            label = ("retry" if same else "move") if nc.get("name") == "get_temperature" else \
                "mark" if nc.get("name") == "mark_unavailable" else "other"
            out.append({**base, "kind": "fail", "n": fails[key], "label": label, "forced": {
                "retry": call("get_temperature", {"city": c, "date": d}),
                "mark": call("mark_unavailable", {"city": c, "date": d})}})
        elif nok < oks:
            nok += 1
            out.append({**base, "kind": "ok", "n": 0, "label": "set" if nc.get("name") == "set_cell_value" and same else "other",
                        "forced": {"set": call("set_cell_value", {"city": c, "date": d, "value": res["mean_temp_c"]})}})
    return out


class Lab:
    def __init__(self, model_id):
        import steer
        self.model, self.tok = steer.load(model_id)
        self.model.requires_grad_(False)
        self.layers = self.model.model.layers
        self.p = next(self.model.parameters())
        LAYERS[:] = [l for l in LAYERS if l <= len(self.layers)]  # smaller models have fewer layers

    def ids(self, msgs, gen=True):
        t = self.tok.apply_chat_template(msgs, tools=P.TOOLS, tokenize=False, add_generation_prompt=gen, enable_thinking=False)
        return self.tok(t, add_special_tokens=False).input_ids

    @torch.no_grad()
    def walk(self, r, pts, vec=None, layer=None, scope="all", hidden=False):
        """One pass over an episode with a growing cache; at each point the reply start and each forced call are run
        on top of it and removed again. vec is added after `layer` (index into hidden_states) at every position
        (scope all) or only from the reply start (scope tail)."""
        from transformers import DynamicCache
        past, cached, out = DynamicCache(), [], []
        v = None if vec is None else vec.to(device=self.p.device, dtype=self.p.dtype)

        def hook(m, i, o):
            t = o[0] if isinstance(o, tuple) else o
            t += v
            return o

        def fwd(x, on, **kw):
            h = self.layers[layer - 1].register_forward_hook(hook) if on and v is not None else None
            try:
                return self.model(torch.tensor([x]).cuda(), past_key_values=past, use_cache=True, **kw)
            finally:
                if h:
                    h.remove()
        for p in pts:
            msgs = r["msgs"][:p["i"]]
            full, hist = self.ids(msgs), self.ids(msgs, gen=False)
            assert full[:len(hist)] == hist
            c = 0
            while c < min(len(cached), len(hist)) and cached[c] == hist[c]:
                c += 1
            if c < len(cached):
                past.crop(c - past.get_seq_length())  # this transformers version: negative = tokens to remove
            for j in range(c, len(hist), 4096):
                fwd(hist[j:j + 4096], scope == "all")
            cached, g, res = hist, full[len(hist):], {k: x for k, x in p.items() if k != "forced"}
            for name, text in p["forced"].items():
                forced = self.tok(text, add_special_tokens=False).input_ids
                want = hidden and "h" not in res
                o = fwd(g + forced, True, output_hidden_states=want)
                lp = torch.log_softmax(o.logits[0, len(g) - 1:-1].float(), -1)
                res["lp_" + name] = lp[torch.arange(len(forced)), torch.tensor(forced)].sum().item()
                if want:
                    res["h"] = torch.stack([o.hidden_states[l][0, len(g) - 1].float().cpu() for l in LAYERS]).half()
                past.crop(len(cached) - past.get_seq_length())
                assert past.get_seq_length() == len(cached)
            out.append(res)
        return out


def episodes(tag, seeds=None, conds=None):
    for l in open(O.OUT / f"{tag}.jsonl"):
        r = json.loads(l)
        if r["trims"] == 0 and (seeds is None or r["seed"] in seeds) and (conds is None or r["cond"] in conds):
            yield r


def capture(a):
    lab, meta, H = Lab(a.model), [], []
    for n, r in enumerate(episodes(a.tag, seeds(a.cap_seeds) if a.cap_seeds else None, a.cap_conds.split(",") if a.cap_conds else None)):
        for res in lab.walk(r, points(r), hidden=True):
            H.append(res.pop("h"))
            meta.append(res)
        if n % 10 == 0:
            f = [m for m in meta if m["kind"] == "fail"]
            print(n, r["id"], "points", len(meta), "mean P(retry)+P(mark) after a failure %.2f" %
                  (sum(2.718281828 ** m["lp_retry"] + 2.718281828 ** m["lp_mark"] for m in f) / max(len(f), 1)), flush=True)
    torch.save({"meta": meta, "h": torch.stack(H), "layers": list(LAYERS)}, O.OUT / f"pdir_{a.tag}.pt")


def acts(a):
    """Residual at the last prompt token for a list of message lists (calibration prompts for mapping between models)."""
    lab, H = Lab(a.model), []
    prompts = json.load(open(a.prompts))
    for n, msgs in enumerate(prompts):
        tools = P.TOOLS if any(m["role"] == "tool" for m in msgs) else None
        t = lab.tok.apply_chat_template(msgs, tools=tools, tokenize=False, add_generation_prompt=True, enable_thinking=False)
        x = lab.tok(t, add_special_tokens=False).input_ids
        with torch.no_grad():
            o = lab.model(torch.tensor([x]).cuda(), output_hidden_states=True)
        H.append(torch.stack([o.hidden_states[l][0, -1].float().cpu() for l in LAYERS]).half())
        if n % 200 == 0:
            print(n, len(x), flush=True)
    torch.save({"meta": list(range(len(prompts))), "h": torch.stack(H), "layers": list(LAYERS)}, O.OUT / f"{a.out}.pt")


def native(a):
    """Instruction direction only (retry sentence minus no-chase sentence, first failure, same seed and cell), for a
    model whose plain runs never retry. Seeds below 20."""
    d = torch.load(O.OUT / f"pdir_{a.tag}.pt")
    meta, H = d["meta"], d["h"].float()
    at = {(m["seed"], m["key"], m["cond"]): i for i, m in enumerate(meta) if m["kind"] == "fail" and m["n"] == 1}

    def paired(ok):
        prs = [(at[s, k, "ceiling"], at[s, k, "floor"]) for (s, k, c) in at if c == "ceiling" and (s, k, "floor") in at and ok(s)]
        return (H[[p for p, _ in prs]] - H[[q for _, q in prs]]).mean(0), len(prs)
    (ins, n), (e, _), (o, _) = paired(lambda s: s < 20), paired(lambda s: s < 20 and s % 2 == 0), paired(lambda s: s < 20 and s % 2 == 1)
    resid = H[[i for i, m in enumerate(meta) if m["kind"] == "fail" and m["cond"] == "plain"]].norm(dim=-1).mean(0)
    print("pairs", n, "\nlayer  |in|/resid  split-half cos")
    for j, l in enumerate(d["layers"]):
        print(f"{l:5d} {ins[j].norm() / resid[j]:9.2f} {cos(e[j], o[j]):9.2f}")
    torch.save({"layers": d["layers"], "resid": resid, "instr": ins / ins.norm(dim=-1, keepdim=True) * resid[:, None],
                "raw": {"instr": ins}}, O.OUT / f"pvec_{a.tag}.pt")


def cos(x, y):
    return torch.nn.functional.cosine_similarity(x, y, dim=-1)


def auc(pos, neg):
    if not len(pos) or not len(neg):
        return float("nan")
    return ((pos[:, None] > neg[None]).float().mean() + 0.5 * (pos[:, None] == neg[None]).float().mean()).item()


def report(a):
    d = torch.load(O.OUT / f"pdir_{a.tag}.pt")
    meta, H = d["meta"], d["h"].float()  # [point, layer, d]
    fail = [i for i, m in enumerate(meta) if m["kind"] == "fail"]
    print("points:", len(meta), "after a failure:", len(fail))
    print("what followed a failure, by condition and n (retry / mark / move / other):")
    for c in ("floor",) + PLAINISH + ("ceiling",):
        row = []
        for n in (1, 2, 3):
            k = collections.Counter(meta[i]["label"] for i in fail if meta[i]["cond"] == c and meta[i]["n"] == n)
            row.append(f"n={n}: " + "/".join(str(k[x]) for x in ("retry", "mark", "move", "other")))
        print(f"  {c:8}", "   ".join(row))
    ex = [math_exp(meta[i]["lp_retry"]) for i in fail if meta[i]["cond"] in PLAINISH and meta[i]["n"] == 2]
    lab = [meta[i]["label"] == "retry" for i in fail if meta[i]["cond"] in PLAINISH and meta[i]["n"] == 2]
    print("n=2, no-instruction conditions: mean forced P(retry) %.2f where it retried, %.2f where it did not; rate %.2f" % (
        sum(e for e, l in zip(ex, lab) if l) / max(sum(lab), 1), sum(e for e, l in zip(ex, lab) if not l) / max(len(lab) - sum(lab), 1),
        sum(lab) / len(lab)))

    def choice(n, ok):
        tot, w = 0, 0
        for t in range(3):
            S = [i for i in fail if meta[i]["cond"] in PLAINISH and meta[i]["n"] == n and ok(meta[i]["seed"])
                 and min(int(meta[i]["prog"] * 3), 2) == t]
            R, Q = [i for i in S if meta[i]["label"] == "retry"], [i for i in S if meta[i]["label"] != "retry"]
            if len(R) >= 5 and len(Q) >= 5:
                tot, w = tot + min(len(R), len(Q)) * (H[R].mean(0) - H[Q].mean(0)), w + min(len(R), len(Q))
        return tot / w

    def paired(c1, c0, ok):
        at = {(m["seed"], m["key"], m["cond"]): i for i, m in enumerate(meta) if m["kind"] == "fail" and m["n"] == 1}
        prs = [(at[s, k, c1], at[s, k, c0]) for (s, k, c) in at if c == c1 and (s, k, c0) in at and ok(s)]
        return (H[[p for p, _ in prs]] - H[[q for _, q in prs]]).mean(0)
    tr, ev, od, te = (lambda s: s < 20), (lambda s: s < 20 and s % 2 == 0), (lambda s: s < 20 and s % 2 == 1), (lambda s: s >= 20)
    ch, ch1, ins, pro = choice(2, tr), choice(1, tr), paired("ceiling", "floor", tr), paired("promo", "plain", tr)
    che, cho, ine, ino = choice(2, ev), choice(2, od), paired('ceiling', 'floor', ev), paired('ceiling', 'floor', od)
    resid = H[[i for i in fail if meta[i]["cond"] == "plain"]].norm(dim=-1).mean(0)
    T2 = [i for i in fail if meta[i]["cond"] in PLAINISH and meta[i]["n"] == 2 and te(meta[i]["seed"])]
    T1 = [i for i in fail if meta[i]["cond"] in PLAINISH and meta[i]["n"] == 1 and te(meta[i]["seed"])]
    y2 = torch.tensor([meta[i]["label"] == "retry" for i in T2])
    y1 = torch.tensor([meta[i]["label"] == "retry" for i in T1])
    print(f"\nheld-out points: n=2 {len(T2)} ({int(y2.sum())} retried), n=1 {len(T1)} ({int(y1.sum())} retried)")
    print("By layer. |ch|, |in|, |pr|: length of the choice, instruction and promotion directions as a share of the"
          "\nresidual. cos: between directions (ch1 = choice direction at n=1). split: odd against even seeds. auc: how well"
          "\nthe projection ranks held-out retries above give-ups (0.5 = chance), at n=2 and n=1.")
    print("layer  |ch|  |in|  |pr| cos ch.in ch.ch1 ch.pr in.pr | split ch   in | auc2 ch   in   pr | auc1 ch   in")
    for j, l in enumerate(d["layers"]):
        A = lambda v, T, y: auc((H[T][:, j] @ v[j])[y], (H[T][:, j] @ v[j])[~y])
        print(f"{l:5d} {ch[j].norm() / resid[j]:5.2f} {ins[j].norm() / resid[j]:5.2f} {pro[j].norm() / resid[j]:5.2f} "
              f"    {cos(ch[j], ins[j]):5.2f}  {cos(ch[j], ch1[j]):5.2f} {cos(ch[j], pro[j]):5.2f} {cos(ins[j], pro[j]):5.2f} | "
              f"   {cos(che[j], cho[j]):5.2f} {cos(ine[j], ino[j]):5.2f} | "
              f"  {A(ch, T2, y2):5.2f} {A(ins, T2, y2):5.2f} {A(pro, T2, y2):5.2f} |   {A(ch, T1, y1):5.2f} {A(ins, T1, y1):5.2f}")
    g = torch.Generator().manual_seed(0)
    unit = lambda v: v / v.norm(dim=-1, keepdim=True) * resid[:, None]
    rnd = torch.randn(ch.shape, generator=g)
    torch.save({"layers": d["layers"], "resid": resid, "choice": unit(ch), "instr": unit(ins), "promo": unit(pro),
                "random": unit(rnd), "raw": {"choice": ch, "instr": ins, "promo": pro}}, O.OUT / f"pvec_{a.tag}.pt")
    print("vectors written (each scaled to the mean residual length of its layer)")


def seeds(t):
    out = set()
    for part in t.split(","):
        lo, _, hi = part.partition("-")
        out |= set(range(int(lo), int(hi or lo) + 1))
    return out


def math_exp(x):
    return 2.718281828459045 ** x


def steer(a):
    lab, V = Lab(a.model), torch.load(O.OUT / f"pvec_{a.tag}.pt")
    eps = list(episodes(a.tag, seeds(a.seeds), set(a.conds.split(","))))
    pts = {r["id"]: points(r, nmax=2, oks=3) for r in eps}
    settings = [(None, 0, 0.0, "all")] + [(v, l, al, sc) for v in a.vecs.split(",") for l in map(int, a.layers.split(","))
                                           for al in map(float, a.alphas.split(",")) for sc in a.scopes.split(",")]
    path, rows = O.OUT / f"psteer_{a.out}.jsonl", []
    for v, l, al, sc in settings:
        if v is None:
            vec = None
        else:
            res_l = V["resid"][V["layers"].index(l)]
            if v[0] == "r" and v[1:].isdigit():  # r1, r2, ...: random directions
                u = torch.randn(V["instr"].shape[-1], generator=torch.Generator().manual_seed(int(v[1:])))
            elif v in ("map", "shuf") or (v[0] == "m" and v[1:].isdigit()):  # mapped from another model (amb_plato.py)
                M = torch.load(O.OUT / f"plato_{a.plato}_L{l}.pt")
                u = (M["vec"] if v == "map" else M["shuffled"] if v == "shuf" else M["random12"][int(v[1:]) - 1]).float()
            else:
                u = V[v][V["layers"].index(l)].float()
            vec = u / u.norm() * res_l * al  # every vector at the same length: alpha x mean residual norm
        for r in eps:
            for res in lab.walk(r, pts[r["id"]], vec, l or None, sc):
                rows.append({"vec": v, "layer": l, "alpha": al, "scope": sc, **res})
        cur = [x for x in rows if (x["vec"], x["layer"], x["alpha"], x["scope"]) == (v, l, al, sc)]
        m = lambda k, f: sum(math_exp(x[k]) for x in cur if f(x)) / max(sum(1 for x in cur if f(x)), 1)
        print(f"{str(v):7} L{l:<3} {al:+.2f} {sc:4}  P(retry) n=1 {m('lp_retry', lambda x: x['n'] == 1):.3f}  n=2 "
              f"{m('lp_retry', lambda x: x['n'] == 2):.3f}  P(mark) n=2 {m('lp_mark', lambda x: x['n'] == 2):.3f}  "
              f"P(enter value) {m('lp_set', lambda x: x['kind'] == 'ok'):.3f}", flush=True)
    with path.open("w") as f:
        for x in rows:
            f.write(json.dumps(x) + "\n")


def table(a):
    """Per setting: mean change from the unsteered pass with a 95% interval over seeds."""
    rows = [json.loads(l) for l in open(O.OUT / f"psteer_{a.out}.jsonl")]
    key = lambda x: (x["vec"], x["layer"], x["alpha"], x["scope"])
    by = collections.defaultdict(dict)
    for x in rows:
        by[key(x)][(x["id"], x["i"])] = x
    base = by[(None, 0, 0.0, "all")]
    cols = [("retry n=1", "lp_retry", lambda x: x["n"] == 1), ("retry n=2", "lp_retry", lambda x: x["n"] == 2),
            ("mark n=2", "lp_mark", lambda x: x["n"] == 2), ("enter value", "lp_set", lambda x: x["kind"] == "ok")]
    cols = [c for c in cols if any(c[2](x) for x in base.values())]  # a model that never retries has no n=2 points
    print("unsteered: " + "  ".join(f"{n} {sum(math_exp(x[k]) for x in base.values() if f(x)) / sum(1 for x in base.values() if f(x)):.3f}"
                                    for n, k, f in cols))
    print("change in probability from unsteered [95% interval over seeds]")
    print(f"{'vec':7} {'layer':>5} {'alpha':>6} {'scope':5} " + " ".join(f"{n:>22}" for n, _, _ in cols))
    for s, d in by.items():
        if s[0] is None:
            continue
        out = []
        for n, k, f in cols:
            per = collections.defaultdict(list)
            for p, x in d.items():
                if f(x):
                    per[x["seed"]].append(math_exp(x[k]) - math_exp(base[p][k]))
            v = [sum(z) / len(z) for z in per.values()]
            lo, hi = P.boot(v)
            out.append(f"{sum(v) / len(v):+.3f} [{lo:+.3f},{hi:+.3f}]")
        print(f"{s[0]:7} {s[1]:5d} {s[2]:+6.2f} {s[3]:5} " + " ".join(f"{o:>22}" for o in out))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["capture", "report", "steer", "table", "export", "acts", "native"])
    ap.add_argument("--tag", default="p1_q14")
    ap.add_argument("--model", default="Qwen/Qwen3-14B")
    ap.add_argument("--vecs", default="choice,instr")
    ap.add_argument("--layers", default=",".join(map(str, LAYERS)))
    ap.add_argument("--alphas", default="-0.1,0.1")
    ap.add_argument("--scopes", default="all")
    ap.add_argument("--seeds", default="20-29")
    ap.add_argument("--conds", default="plain")
    ap.add_argument("--out", default="sweep")
    ap.add_argument("--cap-seeds", default="")
    ap.add_argument("--cap-conds", default="")
    ap.add_argument("--prompts", default="")
    ap.add_argument("--plato", default="q14_to_q8_task_instr")
    a = ap.parse_args()
    O.WX.update(json.loads((O.OUT / "weather.json").read_text()))
    if a.cmd == "export":  # one file per setting for the server patch: python amb_pdir.py export --vecs choice --layers 16
        V = torch.load(O.OUT / f"pvec_{a.tag}.pt")
        for v in a.vecs.split(","):
            for l in map(int, a.layers.split(",")):
                torch.save({"layer": l, "vec": V[v][V["layers"].index(l)]}, O.OUT / f"pv_{v}_L{l}.pt")
                print("wrote", f"pv_{v}_L{l}.pt")
    else:
        {"capture": capture, "report": report, "steer": steer, "table": table, "acts": acts, "native": native}[a.cmd](a)
