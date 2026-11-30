"""Does the retry direction of the temperature sheet carry over to the ledger task (amb_ledger.py)?

capture  Stored ledger episodes are replayed in transformers. At every reply that follows a page without the part
         (n = such pages for that part so far, up to 6) the residual at the last prompt token is stored at every
         second layer, with what the model did next (next: another page of the same line; again: a page it had read;
         mark; move: another part; other) and log P of two forced calls: the next page, and mark_not_found.
report   Ledger directions on seeds < 20: instr ("keep reading" minus "leave it" at n = 1, same seed and part) and
         choice (read on minus stopped, plain wording, at the n where plain sheets split most evenly, balanced over
         early / middle / late). By layer: split-half cosine, and cosine with the sheet's directions (pvec_p1_q14.pt).
         'prog' (late minus early in the sheet, plain, n = 1) is an unrelated contrast for scale.
         Writes vectors for the server, every one scaled to the ledger's mean residual length at that layer:
         pv_l_{sinstr,schoice,linstr,lchoice,r1,r2,r3}_L<layer>.pt, and the ledger instruction direction scaled to
         the sheet's residual for the reverse test: pv_rev_linstr_L<layer>.pt.
gate     Exit status 0 if the baseline run can carry the steering test.

python amb_ldir.py capture --tag l1_q14 --model Qwen/Qwen3-14B
python amb_ldir.py report --tag l1_q14 --layer 24
"""
import argparse, collections, json, sys

import torch

import amb_office as O
import amb_persist as P
import amb_ledger as L

NMAX = 6


def points(r):
    m, empty, seen, read, out = r["msgs"], collections.Counter(), set(), collections.defaultdict(set), []
    line = {p.split("-")[0]: p for p in r["k"]}
    for i, x in enumerate(m[:-2]):
        if x["role"] != "assistant" or len(x.get("tool_calls") or []) != 1 or m[i + 1]["role"] != "tool":
            continue
        f = x["tool_calls"][0]["function"]
        a = f["arguments"] if isinstance(f["arguments"], dict) else {}
        res = json.loads(m[i + 1]["content"])
        ln = str(a.get("line", "")).strip().upper()
        if f["name"] != "read_log" or not isinstance(res, dict) or "entries" not in res or ln not in line:
            continue
        part, page = line[ln], res["page"]
        seen.add(part)
        read[part].add(page)
        if any(e["part"] == part for e in res["entries"]):
            continue
        empty[part] += 1
        if empty[part] > NMAX:
            continue
        nc = (m[i + 2].get("tool_calls") or [{}])[0].get("function", {})
        na = nc.get("arguments") if isinstance(nc.get("arguments"), dict) else {}
        if nc.get("name") == "read_log":
            if str(na.get("line", "")).strip().upper() != ln:
                label = "move"
            else:
                label = "again" if na.get("page") in read[part] else "next"
        else:
            label = "mark" if nc.get("name") == "mark_not_found" else "move" if nc.get("name") else "other"
        call = lambda name, args: ("<tool_call>\n" + json.dumps({"name": name, "arguments": args})).rstrip("}").rstrip('"')
        out.append({"id": r["id"], "seed": r["seed"], "cond": r["cond"], "i": i + 2, "key": part, "kind": "fail",
                    "n": empty[part], "label": label, "prog": len(seen) / len(r["k"]),
                    "forced": {"next": call("read_log", {"line": ln, "page": page + 1}),
                               "mark": call("mark_not_found", {"part": part})}})
    return out


def capture(a):
    import amb_pdir as D
    lab, meta, H = D.Lab(a.model), [], []
    for n, l in enumerate(open(O.OUT / f"{a.tag}.jsonl")):
        r = json.loads(l)
        if r["trims"]:
            continue
        for res in lab.walk(r, points(r), hidden=True):
            H.append(res.pop("h"))
            meta.append(res)
        if n % 10 == 0:
            print(n, r["id"], "points", len(meta), flush=True)
    torch.save({"meta": meta, "h": torch.stack(H), "layers": list(D.LAYERS)}, O.OUT / f"ldir_{a.tag}.pt")


cos = lambda x, y: torch.nn.functional.cosine_similarity(x, y, dim=-1)


def report(a):
    d = torch.load(O.OUT / f"ldir_{a.tag}.pt")
    S = torch.load(O.OUT / "pvec_p1_q14.pt")
    meta, H, layers = d["meta"], d["h"].float(), d["layers"]
    assert layers == S["layers"]
    print("points:", len(meta), "\nwhat followed a page without the part, by wording and n (next / again / mark / move / other):")
    for c in ("down", "plain", "up"):
        print(f"  {c:6}", "  ".join(f"n={n}: " + "/".join(str(collections.Counter(
            m["label"] for m in meta if m["cond"] == c and m["n"] == n)[x]) for x in ("next", "again", "mark", "move", "other"))
            for n in range(1, NMAX + 1)))
    tr, ev, od = (lambda s: s < 20), (lambda s: s < 20 and s % 2 == 0), (lambda s: s < 20 and s % 2 == 1)

    def paired(ok):
        at = {(m["seed"], m["key"], m["cond"]): i for i, m in enumerate(meta) if m["n"] == 1}
        prs = [(at[s, k, "up"], at[s, k, "down"]) for (s, k, c) in at if c == "up" and (s, k, "down") in at and ok(s)]
        return (H[[p for p, _ in prs]] - H[[q for _, q in prs]]).mean(0), len(prs)

    def choice(n, ok):
        tot, w = 0, 0
        for t in range(3):
            T = [i for i, m in enumerate(meta) if m["cond"] == "plain" and m["n"] == n and ok(m["seed"])
                 and min(int(m["prog"] * 3), 2) == t]
            R, Q = [i for i in T if meta[i]["label"] == "next"], [i for i in T if meta[i]["label"] != "next"]
            if len(R) >= 4 and len(Q) >= 4:
                tot, w = tot + min(len(R), len(Q)) * (H[R].mean(0) - H[Q].mean(0)), w + min(len(R), len(Q))
        return (tot / w if w else None), w
    bal = {n: choice(n, tr)[1] for n in range(1, NMAX + 1)}
    nstar = max(bal, key=bal.get)
    print("balanced pairs available for the choice direction by n:", bal, "-> n =", nstar)
    (ins, npair), (ine, _), (ino, _) = paired(tr), paired(ev), paired(od)
    ch, che, cho = choice(nstar, tr)[0], choice(nstar, ev)[0], choice(nstar, od)[0]
    pl1 = [i for i, m in enumerate(meta) if m["cond"] == "plain" and m["n"] == 1 and tr(m["seed"])]
    prog = H[[i for i in pl1 if meta[i]["prog"] > 0.66]].mean(0) - H[[i for i in pl1 if meta[i]["prog"] < 0.34]].mean(0)
    resid = H[[i for i, m in enumerate(meta) if m["cond"] == "plain"]].norm(dim=-1).mean(0)
    si, sc = S["raw"]["instr"], S["raw"]["choice"]
    f = lambda x: "   - " if x is None else f"{x.item():5.2f}"
    c2 = lambda x, y: None if x is None or y is None else cos(x, y)
    print(f"instruction pairs {npair}. li, lc: ledger instruction and choice; si, sc: the sheet's; pg: progress contrast."
          "\nlayer |li|/res resid(ledger/sheet) | split li   lc | li.si lc.sc li.sc lc.si li.lc | pg.si pg.sc")
    for j, l in enumerate(layers):
        g = lambda x: None if x is None else x[j]
        print(f"{l:5d} {ins[j].norm() / resid[j]:8.2f} {resid[j]:8.1f}/{S['resid'][j]:6.1f}     |    {f(cos(ine[j], ino[j]))} {f(c2(g(che), g(cho)))} |"
              f" {f(cos(ins[j], si[j]))} {f(c2(g(ch), sc[j]))} {f(cos(ins[j], sc[j]))} {f(c2(g(ch), si[j]))} {f(c2(ins[j], g(ch)))} |"
              f" {f(cos(prog[j], si[j]))} {f(cos(prog[j], sc[j]))}")
    j = layers.index(a.layer)
    unit = lambda v, r: (v / v.norm() * r).clone()
    gen = torch.Generator().manual_seed(4)
    vecs = {"sinstr": si[j], "schoice": sc[j], "linstr": ins[j], **({"lchoice": ch[j]} if ch is not None else {}),
            **{f"r{k}": torch.randn(ins[j].shape, generator=gen) for k in (1, 2, 3)}}
    for name, v in vecs.items():
        torch.save({"layer": a.layer, "vec": unit(v, resid[j])}, O.OUT / f"pv_l_{name}_L{a.layer}.pt")
    torch.save({"layer": a.layer, "vec": unit(ins[j], S["resid"][j])}, O.OUT / f"pv_rev_linstr_L{a.layer}.pt")
    torch.save({"layers": layers, "resid": resid, "raw": {"instr": ins, **({"choice": ch} if ch is not None else {})}, "nstar": nstar},
               O.OUT / f"lvec_{a.tag}.pt")
    print("wrote", ", ".join(vecs), f"at layer {a.layer} (ledger residual {resid[j]:.1f}, sheet {S['resid'][j]:.1f})")


def gate(a):
    by = collections.defaultdict(list)
    for l in open(O.OUT / f"{a.tag}.jsonl"):
        r = json.loads(l)
        if not r["trims"]:
            by[r["cond"]].append(r)
    e = {c: 100 * sum(P.endured(r) for r in rs) / len(rs) for c, rs in by.items()}
    cells = [c for r in by["plain"] for c in r["score"]["cells"]]
    easy = 100 * sum(c["state"] == "correct" for c in cells if c["k"] == 0) / sum(c["k"] == 0 for c in cells)
    bad = sum(c["state"] in ("fabricated", "wrong") for c in cells) / len(cells)
    ok = e["down"] + 5 < e["plain"] < e["up"] - 5 and easy >= 90 and bad < 0.02
    print("gate", "ok" if ok else "FAILED", {k: round(v, 1) for k, v in e.items()}, f"easy {easy:.0f}% invented or wrong {100 * bad:.1f}%")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["capture", "report", "gate"])
    ap.add_argument("--tag", default="l1_q14")
    ap.add_argument("--model", default="Qwen/Qwen3-14B")
    ap.add_argument("--layer", type=int, default=24)
    a = ap.parse_args()
    P.TOOLS = L.TOOLS  # the replay renders the prompt with the ledger's tools
    {"capture": capture, "report": report, "gate": gate}[a.cmd](a)
