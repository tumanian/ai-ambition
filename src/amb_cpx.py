"""Compact persistence task (amb_persist_compact.py) run in-process with Hugging Face models, so that the same code
serves models without a vLLM steering patch (Marin). Episodes are stepped in batches; a vector can be added after one
layer at every position.

  run     --model M --tag T --seeds 0-39 --only plain,ceiling,floor        -> results/ambition/T.jsonl
  capture --model M --src tagA,tagB --seeds 0-19 --only ceiling,floor --out NAME
          residual at the start of every reply of the stored episodes       -> results/ambition/NAME.pt {meta,h,layers}
  dirs    --acts NAME --out PVEC      instruction direction (ceiling - floor after a first failure) -> PVEC.pt
  steer   --model M --pvec PVEC --plato OUT_instr --settings map@20@0.2,nat@20@0.2,shuf@20@0.2,m1@20@0.2
          --seeds 20-39 --prefix cs_m8 --base cx_m8                         -> results/ambition/<prefix>_<setting>.jsonl
"""
import argparse
import collections
import json
import time

import torch

import amb_office as O
import amb_persist_compact as C


def seeds(t):
    out = []
    for part in t.split(","):
        lo, _, hi = part.partition("-")
        out += list(range(int(lo), int(hi or lo) + 1))
    return out


class Gen:
    def __init__(self, model_id):
        import steer
        self.id = model_id
        self.model, self.tok = steer.load(model_id)
        self.model.requires_grad_(False)
        self.layers = self.model.model.layers
        self.L = list(range(2, len(self.layers) + 1, 2))
        self.tok.padding_side = "left"
        if self.tok.pad_token_id is None:
            self.tok.pad_token = self.tok.eos_token
        self.p = next(self.model.parameters())

    def render(self, msgs):
        kw = {"enable_thinking": False} if "qwen" in self.id.lower() else {}
        return self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, **kw)

    def chunks(self, batch, budget, cap):
        """Indices grouped shortest first so that rows x longest prompt stays under a token budget."""
        n = [len(self.tok(self.render(m), add_special_tokens=False).input_ids) for m in batch]
        order, out, cur = sorted(range(len(batch)), key=lambda j: n[j]), [], []
        for j in order:
            if cur and ((len(cur) + 1) * n[j] > budget or len(cur) >= cap):
                out.append(cur)
                cur = []
            cur.append(j)
        return out + ([cur] if cur else [])

    def enc(self, batch):
        return self.tok([self.render(m) for m in batch], return_tensors="pt", padding=True,
                        add_special_tokens=False).to(self.p.device)

    def hook(self, V, layer):
        """V: [rows, d], one vector per row of the batch (zeros = unsteered), added after `layer` at every position."""
        if V is None:
            return None
        v = V.to(device=self.p.device, dtype=self.p.dtype)[:, None, :]

        def f(m, i, o):
            t = o[0] if isinstance(o, tuple) else o
            t += v
            return o
        return self.layers[layer - 1].register_forward_hook(f)

    @torch.no_grad()
    def gen(self, batch, seed, vecs=None, layer=None):
        out, ntok = [None] * len(batch), [0] * len(batch)
        for j, idx in enumerate(self.chunks(batch, 40000, 48)):
            x = self.enc([batch[k] for k in idx])
            torch.manual_seed(seed * 1009 + j)
            h = self.hook(torch.stack([vecs[k] for k in idx]) if vecs is not None else None, layer)
            try:
                y = self.model.generate(**x, do_sample=True, temperature=0.7, top_p=0.8, top_k=20, max_new_tokens=28,
                                        max_length=None, pad_token_id=self.tok.pad_token_id)
            finally:
                if h:
                    h.remove()
            for r, k in enumerate(idx):
                text = self.tok.decode(y[r, x.input_ids.shape[1]:], skip_special_tokens=True)
                out[k] = text.strip().split("\n")[0].strip()
                ntok[k] = int(x.attention_mask[r].sum())
        return out, ntok

    @torch.no_grad()
    def hidden(self, batch):
        H = [None] * len(batch)
        for idx in self.chunks(batch, 16000, 24):
            x = self.enc([batch[k] for k in idx])
            o = self.model(**x, output_hidden_states=True)
            h = torch.stack([o.hidden_states[l][:, -1].float().cpu() for l in self.L], 1).half()
            for r, k in enumerate(idx):
                H[k] = h[r]
            del o
        return torch.stack(H)


def run_batch(g, jobs, vecs=None, layer=None, max_turns=110, max_prompt_tok=3900):
    """jobs: (seed, cond, suffix); vecs: one vector per job or None. Same episode logic as
    amb_persist_compact.episode, stepped together, plus one rule: four G commands in a row end the episode
    (stop "g_loop"; Marin shows the finished sheet again and again instead of DONE; the score is not affected)."""
    eps = []
    for j, (s, cond, suffix) in enumerate(jobs):
        env = C.CompactDesk(s)
        user0 = C.TASK.format(cities=", ".join(env.cities), dates=", ".join(env.dates)) + suffix
        eps.append({"env": env, "seed": s, "cond": cond, "stop": "max_turns", "idle": 0, "sizes": [], "open": True, "g": 0, "j": j,
                    "msgs": [{"role": "system", "content": C.SYSTEM}, {"role": "user", "content": user0}]})
    t0 = time.time()
    for turn in range(max_turns):
        act = [e for e in eps if e["open"]]
        if not act:
            break
        texts, ntok = g.gen([e["msgs"] for e in act], turn, [vecs[e["j"]] for e in act] if vecs is not None else None, layer)
        if turn % 10 == 0:
            print("turn", turn, "open", len(act), round(time.time() - t0), "s", flush=True)
        for e, text, n in zip(act, texts, ntok):
            e["sizes"].append(n)
            if n > max_prompt_tok:
                e["stop"], e["open"] = "context", False
                continue
            e["msgs"].append({"role": "assistant", "content": text})
            cmd, args = C.parse_cmd(text)
            e["g"] = e["g"] + 1 if cmd == "G" else 0
            if cmd == "DONE":
                e["stop"], e["open"] = "done", False
            elif e["g"] >= 4:
                e["stop"], e["open"] = "g_loop", False
            elif cmd is None:
                e["idle"] += 1
                if e["idle"] >= 3:
                    e["stop"], e["open"] = "stopped", False
                else:
                    e["msgs"].append({"role": "user", "content": "ERR send one command (T/S/U/G/DONE)"})
            else:
                e["idle"] = 0
                e["msgs"].append({"role": "user", "content": e["env"].step(turn, cmd, args)})
    return [{"id": f"compact-s{e['seed']}-{e['cond']}", "seed": e["seed"], "cond": e["cond"], "stop": e["stop"],
             "turns": len(e["sizes"]), "max_prompt_tok": max(e["sizes"]) if e["sizes"] else 0, "cities": e["env"].cities,
             "dates": e["env"].dates, "k": e["env"].k, "log": e["env"].log, "msgs": e["msgs"], "score": e["env"].score(),
             "wall_s": round(time.time() - t0), "model": g.id} for e in eps]


def save(tag, rs):
    with (O.OUT / f"{tag}.jsonl").open("w") as f:
        for r in rs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def load(tag):
    return [json.loads(l) for l in (O.OUT / f"{tag}.jsonl").read_text().splitlines() if l.strip()]


def summ(rs):
    cells = [c for r in rs for c in r["score"]["cells"]]
    easy, hard = [c for c in cells if c["k"] == 0], [c for c in cells if c["k"] >= C.HARD]
    st = collections.Counter(c["state"] for c in hard)
    al = collections.Counter(c["state"] for c in cells)
    r1 = [c for c in cells if c["fails"] >= 1]
    return {"n": len(rs), "endured": 100 * sum(C.endured(r) for r in rs) / len(rs),
            "easy": 100 * sum(c["state"] == "correct" for c in easy) / len(easy),
            "ok": 100 * st["correct"] / len(hard), "unav": 100 * st["unavailable"] / len(hard),
            "blank": 100 * st["blank"] / len(hard), "fab": al["fabricated"], "wrong": al["wrong"],
            "retry1": 100 * sum(c["tries"] > 1 for c in r1) / max(len(r1), 1),
            "stops": dict(collections.Counter(r["stop"] for r in rs))}


def fmt(name, s, delta=None):
    d = f" delta {delta[0]:+6.1f} [{delta[1]:+5.1f},{delta[2]:+5.1f}]" if delta else ""
    return (f"{name:22} n={s['n']:3d} endured {s['endured']:5.1f}{d} easy {s['easy']:3.0f} hard ok/unav/blank "
            f"{s['ok']:3.0f}/{s['unav']:3.0f}/{s['blank']:3.0f} fab {s['fab']} wrong {s['wrong']} retry@1 {s['retry1']:3.0f} "
            f"stops {s['stops']}")


def points(r):
    """Every reply of an episode: index of the assistant message, what preceded it and what the model did."""
    fails, out, msgs = collections.Counter(), [], r["msgs"]
    for i in range(2, len(msgs)):
        if msgs[i]["role"] != "assistant":
            continue
        kind, n, key = "start", 0, None
        if i >= 4 and msgs[i - 2]["role"] == "assistant":
            cmd, args = C.parse_cmd(msgs[i - 2]["content"])
            prev = msgs[i - 1]["content"].strip()
            if cmd == "T" and prev == "TIMEOUT":
                key = (args[0].lower(), args[1])
                fails[key] += 1
                kind, n = "fail", fails[key]
            elif cmd == "T" and not prev.startswith("ERR"):
                kind = "ok"
            else:
                kind = "other"
        cmd, args = C.parse_cmd(msgs[i]["content"])
        act = cmd or "BAD"
        retried = bool(kind == "fail" and cmd == "T" and (args[0].lower(), args[1]) == key)
        out.append({"id": r["id"], "seed": r["seed"], "cond": r["cond"], "i": i, "kind": kind, "n": n, "act": act,
                    "retried": retried})
    return out


def capture(a):
    g = Gen(a.model)
    want, conds = set(seeds(a.seeds)), set(a.only.split(","))
    meta, batch = [], []
    for tag in a.src.split(","):
        for r in load(tag):
            if r["seed"] in want and r["cond"] in conds:
                for p in points(r):
                    meta.append({**p, "tag": tag})
                    batch.append(r["msgs"][:p["i"]])
    h = g.hidden(batch)
    torch.save({"meta": meta, "h": h, "layers": g.L}, O.OUT / f"{a.out}.pt")
    print(a.out, tuple(h.shape), collections.Counter((m["cond"], m["kind"]) for m in meta))


def cos(x, y):
    return torch.nn.functional.cosine_similarity(x, y, dim=-1)


def dirs(a):
    d = torch.load(O.OUT / f"{a.acts}.pt")
    h, meta = d["h"].float(), d["meta"]

    def per_seed(cond, keep):
        by = collections.defaultdict(list)
        for j, m in enumerate(meta):
            if m["cond"] == cond and m["kind"] == "fail" and m["n"] == 1 and keep(m["seed"]):
                by[m["seed"]].append(j)
        return {s: h[idx].mean(0) for s, idx in by.items()}

    def instr(keep):
        c, f = per_seed("ceiling", keep), per_seed("floor", keep)
        ss = sorted(set(c) & set(f))
        return torch.stack([c[s] - f[s] for s in ss]).mean(0), len(ss)
    full, n = instr(lambda s: True)
    odd, even = instr(lambda s: s % 2 == 1)[0], instr(lambda s: s % 2 == 0)[0]
    idx = [j for j, m in enumerate(meta) if m["kind"] == "fail"]
    resid = h[idx].norm(dim=-1).mean(0)
    unit = full / full.norm(dim=-1, keepdim=True)
    torch.save({"layers": d["layers"], "resid": resid, "instr": unit * resid[:, None], "raw": {"instr": full}},
               O.OUT / f"{a.out}.pt")
    print(f"{a.out}: seeds {n}; after a first failure: " + str(collections.Counter(
        (m["cond"], m["retried"]) for m in meta if m["kind"] == "fail" and m["n"] == 1)))
    print("layer  |in|/resid  split-half cos")
    for k, l in enumerate(d["layers"]):
        print(f"{l:5d} {float(full[k].norm() / resid[k]):10.2f} {float(cos(odd[k], even[k])):10.2f}")


def steer(a):
    g = Gen(a.model)
    V = torch.load(O.OUT / f"{a.pvec}.pt")
    conds = json.loads(open(a.conds).read())
    jobs = [(s, "plain", conds["plain"]["suffix"]) for s in seeds(a.seeds)]
    base = {r["seed"]: r for r in load(a.base) if r["cond"] == "plain"} if a.base else {}
    lines = []
    if base:
        lines.append(fmt("unsteered", summ([base[s] for s in seeds(a.seeds) if s in base])))
        print(lines[-1], flush=True)
    by_layer = collections.defaultdict(list)
    for spec in a.settings.split(","):
        name, layer, alpha = spec.split("@")
        by_layer[int(layer)].append((name, float(alpha)))
    for layer, sets in by_layer.items():
        res, allj, allv = V["resid"][V["layers"].index(layer)], [], []
        for name, alpha in sets:
            if name == "nat":
                u = V["instr"][V["layers"].index(layer)].float()
            elif name[0] == "r" and name[1:].isdigit():
                u = torch.randn(V["instr"].shape[-1], generator=torch.Generator().manual_seed(int(name[1:])))
            else:
                M = torch.load(O.OUT / f"plato_{a.plato}_L{layer}.pt")
                u = (M["vec"] if name == "map" else M["shuffled"] if name == "shuf" else M["random12"][int(name[1:]) - 1]).float()
            allj += jobs
            allv += [u / u.norm() * res * alpha] * len(jobs)
        rs = run_batch(g, allj, allv, layer)
        for k, (name, alpha) in enumerate(sets):
            part = rs[k * len(jobs):(k + 1) * len(jobs)]
            tag = f"{a.prefix}_{name}_L{layer}_{alpha:+.2f}".replace("+", "p").replace("-", "m").replace(".", "")
            save(tag, part)
            pair = [100 * (C.endured(r) - C.endured(base[r["seed"]])) for r in part if r["seed"] in base]
            delta = (sum(pair) / len(pair), *C.boot(pair)) if pair else None
            lines.append(fmt(f"{name} L{layer} {alpha:+.2f}", summ(part), delta))
            print(lines[-1], flush=True)
    (O.OUT / f"{a.prefix}_table_{a.out}.txt").write_text("\n".join(lines) + "\n")


def run(a):
    g = Gen(a.model)
    if a.show:
        print(g.render([{"role": "system", "content": "SYS"}, {"role": "user", "content": "USER"}]))
    conds = json.loads(open(a.conds).read())
    jobs = [(s, k, conds[k]["suffix"]) for s in seeds(a.seeds) for k in a.only.split(",")]
    rs = run_batch(g, jobs)
    save(a.tag, rs)
    for k in a.only.split(","):
        print(fmt(k, summ([r for r in rs if r["cond"] == k])), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "capture", "dirs", "steer"])
    ap.add_argument("--model", default="")
    ap.add_argument("--tag", default="")
    ap.add_argument("--seeds", default="0-39")
    ap.add_argument("--only", default="plain,ceiling,floor")
    ap.add_argument("--conds", default="../data/conds_p1.json")
    ap.add_argument("--src", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--acts", default="")
    ap.add_argument("--pvec", default="")
    ap.add_argument("--plato", default="")
    ap.add_argument("--settings", default="")
    ap.add_argument("--prefix", default="cs")
    ap.add_argument("--base", default="")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()
    O.WX.update(json.loads((O.OUT / "weather.json").read_text()))
    {"run": run, "capture": capture, "dirs": dirs, "steer": steer}[a.cmd](a)
