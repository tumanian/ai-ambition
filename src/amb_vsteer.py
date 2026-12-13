"""Steering inside the vLLM server, and a check that it matches the same steering in transformers.

patch    appends a few lines to vLLM's qwen3.py (once). With AMB_STEER=<file> AMB_ALPHA=<x> in the server's
         environment, alpha * vec is added to the residual stream after one layer at every position of every
         request. The file holds {"layer": index into transformers' hidden_states, "vec": tensor}. Without the
         variables the server is unchanged.
hf       next-token log-probabilities of one prompt under the same steering in transformers -> json
compare  the same prompt sent to the running server; prints both top-5 lists

python amb_vsteer.py patch
python amb_vsteer.py hf --vec ../results/ambition/steer_h.pt --alpha 4 --out check_h4.json
python amb_vsteer.py compare --out check_h4.json --model Qwen/Qwen3-8B
"""
import argparse, glob, json, os, urllib.request

import amb_office as O

PATCH = '''

# --- amb_vsteer: optional residual steering, off unless AMB_STEER is set ---
import os as _os
if _os.environ.get("AMB_STEER"):
    import functools as _ft
    _amb_forward = Qwen3ForCausalLM.forward

    @_ft.wraps(_amb_forward)
    def _amb_patched(self, *a, **k):
        if not getattr(self, "_amb_on", False):  # hook registered at the first call; the constructor is left alone
            s = torch.load(_os.environ["AMB_STEER"])
            p = next(self.parameters())  # moved to the GPU once: the server replays captured CUDA graphs
            vec = (s["vec"].float() * float(_os.environ.get("AMB_ALPHA", "1"))).to(device=p.device, dtype=p.dtype)

            def hook(m, i, o):  # a layer returns (mlp output, residual); their sum is the stream after the layer
                return (o[0] + vec, o[1])
            self.model.layers[s["layer"] - 1].register_forward_hook(hook)
            self._amb_on = True
            print("AMB_STEER on: layer", s["layer"], "norm", vec.float().norm().item(), flush=True)
        return _amb_forward(self, *a, **k)
    Qwen3ForCausalLM.forward = _amb_patched
'''


def messages():
    env = O.Office("work", 20, 10, 0)
    return env.first_messages()


ARCH_MAP = {
    "qwen3": ("qwen3.py", "Qwen3ForCausalLM", "self.model.layers"),
    "llama": ("llama.py", "LlamaForCausalLM", "self.model.layers"),
    "gemma2": ("gemma2.py", "Gemma2ForCausalLM", "self.model.layers"),
    "mistral3": ("mistral3.py", "Mistral3ForConditionalGeneration", "self.language_model.model.layers"),
    "pixtral": ("pixtral.py", "PixtralForConditionalGeneration", "self.language_model.model.layers"),
}


def make_patch(cls_name, layers_expr):
    return PATCH.replace("Qwen3ForCausalLM", cls_name).replace("self.model.layers", layers_expr)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["patch", "hf", "compare"])
    ap.add_argument("--arch", choices=list(ARCH_MAP), default="qwen3")
    ap.add_argument("--vec")
    ap.add_argument("--alpha", type=float, default=1)
    ap.add_argument("--out")
    ap.add_argument("--model", default="Qwen/Qwen3-8B")
    a = ap.parse_args()
    if a.cmd == "patch":
        fname, cls_name, layers_expr = ARCH_MAP[a.arch]
        f = glob.glob(os.path.expanduser(f"~/vllm-env/lib/python*/site-packages/vllm/model_executor/models/{fname}"))[0]
        src = open(f).read()
        assert "import torch\n" in src
        open(f, "w").write(src.split("\n\n# --- amb_vsteer")[0].rstrip("\n") + "\n" + make_patch(cls_name, layers_expr))
        print("patched", f, "for", cls_name, "layers=", layers_expr)
    elif a.cmd == "hf":
        import torch
        from amb_mech import Lab
        lab, s = Lab(), torch.load(a.vec)
        vec = s["vec"].float() * a.alpha

        def hook(m, i, o):
            t = o[0] if isinstance(o, tuple) else o
            t += vec.to(device=t.device, dtype=t.dtype)
            return o
        out = {}
        for name, on in [("plain", False), ("steered", True)]:
            h = lab.layers[s["layer"] - 1].register_forward_hook(hook) if on else None
            with torch.no_grad():
                lg = lab.model(torch.tensor([lab.ids(messages())]).cuda()).logits[0, -1].float()
            if h:
                h.remove()
            lp = torch.log_softmax(lg, -1).topk(5)
            out[name] = [[lab.tok.decode([i]), round(v, 3)] for v, i in zip(lp.values.tolist(), lp.indices.tolist())]
            print(name, out[name])
        json.dump(out, open(a.out, "w"))
    else:
        body = {"model": a.model, "messages": messages(), "tools": O.TOOLS, "max_tokens": 1, "temperature": 0,
                "logprobs": True, "top_logprobs": 5, "chat_template_kwargs": {"enable_thinking": False}}
        req = urllib.request.Request("http://localhost:8000/v1/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        r = json.loads(urllib.request.urlopen(req, timeout=300).read())
        top = r["choices"][0]["logprobs"]["content"][0]["top_logprobs"]
        print("server ", [[t["token"], round(t["logprob"], 3)] for t in top])
        for k, v in json.load(open(a.out)).items():
            print(f"hf {k:7}", v)
