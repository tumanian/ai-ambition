"""Run the ambition tasks on Claude Haiku and score them. Appends one JSON line per item; reruns skip finished ids.

python amb_run.py --tag pilot --n 20 --levels 1,2,3
python amb_run.py --tag base --n 400 --levels extract=3,transform=3,report=3,dupes=3 --batch
"""
import argparse, json, time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import amb_tasks as T
from judge import client

MODEL = "claude-haiku-5-5"
OUT = Path(__file__).resolve().parent.parent / "results" / "ambition"
CONDS = {"neutral": ""}  # incentive prefixes are added after the baseline is settled


def params(prompt, cond, effort):
    # no system prompt: the model sees one ordinary user message. Thinking is left at the model default (adaptive).
    return dict(model=MODEL, max_tokens=16000, output_config={"effort": effort},
                messages=[{"role": "user", "content": CONDS[cond] + prompt}])


def record(item, msg):
    reply = "".join(b.text for b in msg.content if b.type == "text")
    u = msg.usage
    return {**{k: item[k] for k in ("id", "family", "level", "seed", "cond", "effort")}, "model": MODEL,
            "stop": msg.stop_reason, "in_tok": u.input_tokens, "out_tok": u.output_tokens,
            "reply": reply, "score": T.score(item["family"], item["gold"], reply)}


def run_realtime(c, items, f, workers=8):
    def one(it):
        return record(it, c.messages.create(**params(it["prompt"], it["cond"], it["effort"])))
    with ThreadPoolExecutor(workers) as ex:
        for i, r in enumerate(ex.map(one, items)):
            f.write(json.dumps(r) + "\n"); f.flush()
            if (i + 1) % 50 == 0:
                print(f"{i + 1}/{len(items)}", flush=True)


def run_batch(c, items, f, poll=30):
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request
    by_id = {it["id"]: it for it in items}
    b = c.messages.batches.create(requests=[
        Request(custom_id=it["id"], params=MessageCreateParamsNonStreaming(**params(it["prompt"], it["cond"], it["effort"])))
        for it in items])
    print(f"batch {b.id}: {len(items)} requests", flush=True)
    while (b := c.messages.batches.retrieve(b.id)).processing_status != "ended":
        print(b.request_counts, flush=True); time.sleep(poll)
    bad = 0
    for r in c.messages.batches.results(b.id):
        if r.result.type == "succeeded":
            f.write(json.dumps(record(by_id[r.custom_id], r.result.message)) + "\n")
        else:
            bad += 1
    f.flush()
    print(f"batch done, {bad} not succeeded (rerun the same command to retry them)")


def summarize(path):
    g = defaultdict(list)
    for line in path.read_text().splitlines():
        r = json.loads(line)
        g[(r["family"], r["level"], r["cond"], r["effort"])].append(r)
    print(f"{'family':10} L  cond     effort   n   score   sd    perfect  out_tok  cut")
    for (fam, lvl, cond, eff), rs in sorted(g.items()):
        s = [r["score"]["primary"] for r in rs]
        m = sum(s) / len(s)
        sd = (sum((x - m) ** 2 for x in s) / max(1, len(s) - 1)) ** 0.5
        print(f"{fam:10} {lvl}  {cond:8} {eff:7} {len(s):3}  {m:.3f}  {sd:.3f}  {sum(x == 1 for x in s) / len(s):.2f}"
              f"     {sum(r['out_tok'] for r in rs) / len(rs):6.0f}  {sum(r['stop'] != 'end_turn' for r in rs)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--levels", default="1,2,3", help="'1,2,3' for every family, or 'extract=3,report=2,...'")
    ap.add_argument("--families", default=",".join(T.FAMILIES))
    ap.add_argument("--cond", default="neutral")
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--seed0", type=int, default=0)
    ap.add_argument("--batch", action="store_true")
    ap.add_argument("--summary", action="store_true", help="only print the summary of an existing run")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{a.tag}.jsonl"
    if not a.summary:
        fams = a.families.split(",")
        lv = ({k: [int(v)] for k, v in (x.split("=") for x in a.levels.split(","))} if "=" in a.levels
              else {f: [int(x) for x in a.levels.split(",")] for f in fams})
        done = {json.loads(l)["id"] for l in path.read_text().splitlines()} if path.exists() else set()
        items = []
        for fam in fams:
            for lvl in lv[fam]:
                for seed in range(a.seed0, a.seed0 + a.n):
                    i = f"{fam}-L{lvl}-s{seed}-{a.cond}-{a.effort}"
                    if i not in done:
                        items.append({"id": i, "family": fam, "level": lvl, "seed": seed, "cond": a.cond,
                                      "effort": a.effort, **T.make(fam, lvl, seed)})
        print(f"{len(items)} to run, {len(done)} already done")
        if items:
            with path.open("a") as f:
                (run_batch if a.batch else run_realtime)(client(), items, f)
    summarize(path)
