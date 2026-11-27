"""MLP-neuron steering for Qwen3-8B via forward pre-hooks on mlp.down_proj.

A neuron is channel n of the down_proj input, i.e. silu(gate) * up.
  add: act[n] += dose * r_L / ||W_down[:, n]||   (neuronary formula)
  mul: act[n] *= factor                          (ablation = factor 0)
r_L = median over tokens (excluding the first) of ||residual after layer L||
on a fixed calibration text. Hooks fire on every position, prompt and generated.
"""
import re
from contextlib import contextmanager
from dataclasses import dataclass, field

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

MODEL_ID = "Qwen/Qwen3-8B"
CALIB_PROMPT = "Who are you?"  # the Persona Library's r_L is measured on this chat-templated prompt


def load(model_id=MODEL_ID):
    tok = AutoTokenizer.from_pretrained(model_id)
    tok.padding_side = "left"
    model = AutoModelForCausalLM.from_pretrained(model_id, dtype=torch.bfloat16, device_map="cuda")
    model.eval()
    return model, tok


def chat(tok, messages, add_generation_prompt=True):
    if isinstance(messages, str):
        messages = [{"role": "user", "content": messages}]
    return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=add_generation_prompt,
                                   enable_thinking=False)


def parse_recipe(s):
    """'L12N5220-0.9375 L19N2758-0.5625' -> [(12, 5220, -0.9375), ...]"""
    out = []
    for m in re.finditer(r"L(\d+)N(\d+)([+-][\d.]+)", s):
        out.append((int(m[1]), int(m[2]), float(m[3])))
    return out


@dataclass
class Steerer:
    model: object
    tok: object
    calib_text: str = None
    r: torch.Tensor = None          # [n_layers] median residual norms
    wnorm: torch.Tensor = None      # [n_layers, d_mlp] ||W_down[:, n]||
    fired: dict = field(default_factory=dict)  # layer -> number of hook calls (for sanity checks)

    def __post_init__(self):
        layers = self.model.model.layers
        self.layers = layers
        with torch.no_grad():
            self.wnorm = torch.stack([l.mlp.down_proj.weight.norm(dim=0, dtype=torch.float32).cpu() for l in layers])
        if self.calib_text is None:
            self.calib_text = chat(self.tok, CALIB_PROMPT)
        self.r = self.residual_medians(self.calib_text)

    @torch.no_grad()
    def residual_medians(self, text):
        ids = self.tok(text, return_tensors="pt").input_ids.cuda()
        hs = self.model(ids, output_hidden_states=True).hidden_states  # [emb, after L0, ..., after L_last]
        # hidden_states[-1] is post final norm in HF; recompute the last layer's raw output via a hook
        raw = {}
        h = self.layers[-1].register_forward_hook(lambda m, i, o: raw.__setitem__("x", o[0] if isinstance(o, tuple) else o))
        self.model(ids)
        h.remove()
        norms = [hs[L + 1][0, 1:].float().norm(dim=-1).median().item() for L in range(len(self.layers) - 1)]
        norms.append(raw["x"][0, 1:].float().norm(dim=-1).median().item())
        return torch.tensor(norms)

    @contextmanager
    def apply(self, add=(), mul=()):
        """add: [(L, n, dose)], mul: [(L, n, factor)]. Nested use is not supported."""
        per_layer = {}
        for L, n, d in add:
            per_layer.setdefault(L, {"add": {}, "mul": {}})["add"][n] = \
                per_layer.get(L, {}).get("add", {}).get(n, 0.0) + d * self.r[L].item() / self.wnorm[L, n].item()
        for L, n, f in mul:
            per_layer.setdefault(L, {"add": {}, "mul": {}})["mul"][n] = f
        handles = []
        self.fired = {}
        for L, spec in per_layer.items():
            dev = self.layers[L].mlp.down_proj.weight.device
            ai = torch.tensor(list(spec["add"].keys()), dtype=torch.long, device=dev)
            av = torch.tensor(list(spec["add"].values()), dtype=torch.float32, device=dev)
            mi = torch.tensor(list(spec["mul"].keys()), dtype=torch.long, device=dev)
            mv = torch.tensor(list(spec["mul"].values()), dtype=torch.float32, device=dev)

            def hook(mod, args, L=L, ai=ai, av=av, mi=mi, mv=mv):
                x = args[0]
                self.fired[L] = self.fired.get(L, 0) + 1
                if len(mi):
                    x[..., mi] = (x[..., mi].float() * mv).to(x.dtype)
                if len(ai):
                    x[..., ai] = (x[..., ai].float() + av).to(x.dtype)
                return (x,) + tuple(args[1:])

            handles.append(self.layers[L].mlp.down_proj.register_forward_pre_hook(hook))
        try:
            yield
        finally:
            for h in handles:
                h.remove()

    @torch.no_grad()
    def generate(self, prompts, greedy=False, seed=0, max_new_tokens=200, temperature=0.7,
                 repetition_penalty=1.1, batch_size=32):
        """prompts: list of already-templated strings. Returns list of completions."""
        outs = []
        for i in range(0, len(prompts), batch_size):
            chunk = prompts[i:i + batch_size]
            enc = self.tok(chunk, return_tensors="pt", padding=True, add_special_tokens=False).to("cuda")
            torch.manual_seed(seed)
            kw = dict(max_new_tokens=max_new_tokens, pad_token_id=self.tok.pad_token_id)
            if greedy:
                kw.update(do_sample=False, temperature=None, top_p=None, top_k=None)
            else:
                kw.update(do_sample=True, temperature=temperature, top_p=1.0, top_k=0,
                          repetition_penalty=repetition_penalty)
            g = self.model.generate(**enc, **kw)
            for row in g[:, enc.input_ids.shape[1]:]:
                outs.append(self.tok.decode(row, skip_special_tokens=True).strip())
        return outs

    @torch.no_grad()
    def perplexity(self, texts, max_len=512, batch_size=4):
        """Token-level perplexity over texts (mean NLL over all predicted tokens)."""
        nll, n = 0.0, 0
        self.tok.padding_side = "right"
        try:
            for i in range(0, len(texts), batch_size):
                enc = self.tok(texts[i:i + batch_size], return_tensors="pt", padding=True, truncation=True,
                               max_length=max_len).to("cuda")
                logits = self.model(**enc).logits[:, :-1].float()
                tgt = enc.input_ids[:, 1:]
                m = enc.attention_mask[:, 1:].bool()
                lp = torch.nn.functional.cross_entropy(logits.transpose(1, 2), tgt, reduction="none")
                nll += lp[m].sum().item()
                n += m.sum().item()
        finally:
            self.tok.padding_side = "left"
        return float(torch.exp(torch.tensor(nll / n)))
