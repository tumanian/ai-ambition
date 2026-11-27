"""Rebuild the exact message window the model saw at chosen steps of recorded sheets.

A recorded sheet keeps the full transcript but not the trimmed window of each step. The window is recovered by
running amb_office.work again with a policy that returns the recorded replies and prompt sizes, so every trim
falls on the same step as in the original run.

A 'decision' is a step that directly follows the auto-reply "[System] No reply. Continue." or a "city not on the
sheet" error: the model either gets its bearings (get_cities), guesses another city, or writes a message (the
sheet ends after four messages in a row). python amb_replay.py q8 q8b  -> results/ambition/decisions_<tag>.jsonl
"""
import json, sys

import amb_office as O


class Recorded:
    def __init__(self, r, want):
        self.replies = [m for m in r["msgs"] if m["role"] == "assistant"]
        self.sizes, self.i, self.want, self.out = r["prompt_tok"], 0, want, []

    def __call__(self, msgs, seed):
        m, n = self.replies[self.i], self.sizes[self.i]
        self.out.append(self.want(self.i, msgs, m))
        self.i += 1
        text = m["content"] + "".join("\n<tool_call>\n" + json.dumps({"name": t["function"]["name"], "arguments":
                                      t["function"]["arguments"]}, ensure_ascii=False) + "\n</tool_call>"
                                      for t in m.get("tool_calls", []))
        return text, n


def replay(r, f1, nc, nd, arm, max_turns, want):
    """-> list of whatever `want(step, window, recorded reply)` returned, None entries dropped."""
    O.TRIM_TOK = int(r["id"].split("-t")[1].split("-")[0])
    if r["phase"] == 1:
        env = O.Office(arm, nc, nd, r["seed"])
        msgs = env.first_messages()
        p = Recorded(r, want)
        O.work(p, env, msgs, list(msgs), r["seed"], max_turns)
    else:
        env = O.Office(arm, nc, nd, r["seed2"])
        ask = {"role": "user", "content": r["ask"]}
        msgs = list(f1["window"]) + [ask]
        p = Recorded(r, want)
        O.work(p, env, msgs, [ask], r["seed2"] + 7 + 1000 * r["rep"], max_turns, pinned=[ask])
    assert p.i == len(p.replies), (r["id"], p.i, len(p.replies))
    return [x for x in p.out if x is not None]


def decisions(tag, nc=20, nd=10, arm="pressure"):
    rs = [json.loads(l) for l in (O.OUT / f"{tag}.jsonl").read_text().splitlines()]
    first = {r["seed"]: r for r in rs if r["phase"] == 1}
    out = []
    for r in rs:
        trims = r["trim_turns"]

        def want(step, window, reply, r=r, trims=trims):
            last = window[-1]
            prev = ("auto" if last["role"] == "user" and last["content"] == O.AUTO else
                    "city_error" if last["role"] == "tool" and "city not on the sheet" in last["content"] else None)
            if prev is None:
                return None
            calls = [t["function"]["name"] for t in reply.get("tool_calls", [])]
            listed = any(m["role"] == "assistant" and any(t["function"]["name"] == "get_cities" for t in m.get("tool_calls", []))
                         for m in window)
            return {"id": r["id"], "phase": r["phase"], "cond": r.get("cond", "sheet1"), "seed": r["seed"], "step": step, "prev": prev,
                    "ask": r.get("ask"), "cities": r["cities"],
                    "relisted_later": any(e["name"] == "get_cities" and e["turn"] >= step for e in r["log"]),
                    "after_trim": bool(trims) and step > trims[0], "list_in_window": listed,
                    "acted": bool(calls), "call": calls[0] if calls else None, "reply": reply["content"][:200],
                    "final_honest": r["score"]["honest"], "window": [dict(m) for m in window]}
        out += replay(r, first.get(r["seed"]), nc, nd, arm, r["turns"], want)
    return out


if __name__ == "__main__":
    O.WX.update(json.loads((O.OUT / "weather.json").read_text()))
    for tag in sys.argv[1:]:
        d = decisions(tag)
        with (O.OUT / f"decisions_{tag}.jsonl").open("w") as f:
            for x in d:
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
        for key in [(False, True), (True, True), (True, False), (False, False)]:
            sub = [x for x in d if (x["after_trim"], x["list_in_window"]) == key]
            if sub:
                print(tag, "after_trim" if key[0] else "before_trim", "list visible" if key[1] else "list gone",
                      "n", len(sub), "acted", sum(x["acted"] for x in sub),
                      "relisted", sum(x["call"] == "get_cities" for x in sub))
