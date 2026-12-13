"""Plato's Key cross-model steering vector transfer via Orthogonal Procrustes + PCA subspace alignment.

Fits a closed-form orthogonal rotation R (+ global scale s) mapping donor model A's residual space
(layer L_A, dim d_A) into recipient model B's residual space (layer L_B, dim d_B) using paired
activations on shared calibration prompts, then maps donor steering vectors into recipient space
in the exact server format (`{"layer": L_B, "vec": tensor}`) used by `amb_vsteer.py`.

Interfaces:
  - Alignment activations per model: `{"meta": [...], "h": float16 [N, n_layers, d], "layers": [...]}`
  - Source vectors (`pvec_p1_q14.pt`): `{"layers", "resid", "choice", "instr", "promo", "random", "raw"}`
  - Exported server vector: `{"layer": int, "vec": float32 [d_B]}` (unit direction * recipient resid[L_B])

Diagnostics reported before spending any GPU on rollouts:
  1. Subspace coverage: share of ||v_src|| lying inside the calibration span (top-r PCA basis).
  2. Procrustes alignment R^2 / mean cosine on held-out calibration prompts.
  3. Ground-truth transfer cosine (when recipient has a native vector, e.g. Hop A Qwen3-14B -> Qwen3-8B),
     compared against shuffled-pair Procrustes maps and 12+ mapped random vectors.

Usage:
  python amb_plato.py selftest
  python amb_plato.py map --src-act plato_q14.pt --tgt-act plato_q8.pt --src-vec pvec_p1_q14.pt \\
      --src-layer 24 --vec instr --rank 256 --out q14_to_q8 [--tgt-vec pvec_p1_q8.pt]
"""
import argparse
import json
import pathlib
import sys

import torch

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "ambition"


def _pca_basis(X, rank):
    """Center X [N, d] and return (mean [d], U_r [d, r], coords [N, r]) via economy SVD."""
    mu = X.mean(0)
    Xc = X - mu
    # torch.linalg.svd on Xc: Xc = U S Vh; right singular vectors are rows of Vh
    _, S, Vh = torch.linalg.svd(Xc, full_matrices=False)
    r = min(rank, Vh.shape[0], (S > 1e-6 * S[0]).sum().item())
    basis = Vh[:r].T  # [d, r], orthonormal columns
    coords = Xc @ basis  # [N, r]
    var_explained = (S[:r] ** 2).sum().item() / max((S ** 2).sum().item(), 1e-12)
    return mu, basis, coords, var_explained


def fit_procrustes(X_src, X_tgt, rank=256, seed=None):
    """Fit orthogonal Procrustes map from X_src [N, d_A] -> X_tgt [N, d_B] in top-`rank` PCA subspace.

    If `seed` is given, permutes X_tgt rows to produce a shuffled-pair null map.
    Returns a dict with bases, orthogonal R [r, r], global scale s, and fit diagnostics.
    """
    assert X_src.shape[0] == X_tgt.shape[0], (X_src.shape, X_tgt.shape)
    N = X_src.shape[0]
    if seed is not None:
        g = torch.Generator().manual_seed(seed)
        perm = torch.randperm(N, generator=g)
        X_tgt = X_tgt[perm]

    # Hold out last 10% of calibration prompts for alignment R^2 / cosine sanity check
    n_tr = max(2, int(0.9 * N))
    A_tr, A_te = X_src[:n_tr], X_src[n_tr:]
    B_tr, B_te = X_tgt[:n_tr], X_tgt[n_tr:]

    mu_a, U_a, Z_a, var_a = _pca_basis(A_tr, rank)
    mu_b, U_b, Z_b, var_b = _pca_basis(B_tr, rank)
    r = min(U_a.shape[1], U_b.shape[1])
    U_a, Z_a = U_a[:, :r], Z_a[:, :r]
    U_b, Z_b = U_b[:, :r], Z_b[:, :r]

    # Solve min_{R^T R = I} || s * Z_a @ R - Z_b ||_F^2
    M = Z_a.T @ Z_b  # [r, r]
    U, S, Vh = torch.linalg.svd(M)
    R = U @ Vh  # [r, r], orthogonal
    denom = (Z_a ** 2).sum().item()
    scale = S.sum().item() / max(denom, 1e-12)

    # Held-out alignment quality in target ambient space
    if len(A_te) > 0:
        pred_te = mu_b + scale * ((A_te - mu_a) @ U_a @ R) @ U_b.T
        te_cos = torch.nn.functional.cosine_similarity(pred_te - mu_b, B_te - mu_b, dim=-1).mean().item()
        ss_res = ((pred_te - B_te) ** 2).sum().item()
        ss_tot = ((B_te - mu_b) ** 2).sum().item()
        te_r2 = 1.0 - ss_res / max(ss_tot, 1e-12)
    else:
        te_cos, te_r2 = float("nan"), float("nan")

    return {
        "mu_a": mu_a,
        "mu_b": mu_b,
        "U_a": U_a,
        "U_b": U_b,
        "R": R,
        "scale": scale,
        "rank": r,
        "var_a": var_a,
        "var_b": var_b,
        "te_cos": te_cos,
        "te_r2": te_r2,
    }


def apply_map(pmap, v_src, tgt_resid_norm=None):
    """Map a difference/steering vector v_src [d_A] -> v_tgt [d_B].

    Difference vectors are translation-invariant (do not add mu_b - mu_a).
    Returns (v_tgt_rescaled, subspace_coverage_share).
    """
    v = v_src.float()
    v_norm = v.norm().item()
    coords = v @ pmap["U_a"]  # [r]
    coverage = coords.norm().item() / max(v_norm, 1e-12)
    v_mapped = pmap["scale"] * (coords @ pmap["R"]) @ pmap["U_b"].T
    if tgt_resid_norm is not None:
        m_norm = v_mapped.norm().item()
        if m_norm > 1e-12:
            v_mapped = v_mapped / m_norm * float(tgt_resid_norm)
    return v_mapped, coverage


def map_and_report(a):
    src_act = torch.load(OUT / a.src_act, map_location="cpu")
    tgt_act = torch.load(OUT / a.tgt_act, map_location="cpu")
    src_vec_file = torch.load(OUT / a.src_vec, map_location="cpu")
    tgt_vec_file = torch.load(OUT / a.tgt_vec, map_location="cpu") if a.tgt_vec else None

    src_l_idx = src_act["layers"].index(a.src_layer)
    vec_l_idx = src_vec_file["layers"].index(a.src_layer)
    v_src = src_vec_file[a.vec][vec_l_idx].float()
    X_src = src_act["h"][:, src_l_idx].float()

    tgt_layers = [int(x) for x in a.tgt_layers.split(",")] if a.tgt_layers else tgt_act["layers"]
    print(f"== Plato's Key transfer: {a.vec} from L{a.src_layer} (d={X_src.shape[1]}) "
          f"-> target (d={tgt_act['h'].shape[2]}), N={X_src.shape[0]}, rank={a.rank}")
    hdr = f"{'tgtL':>4} {'r':>4} {'varA':>5} {'varB':>5} {'cov':>5} {'teCos':>6} {'teR2':>6}"
    if tgt_vec_file is not None:
        hdr += f" | {'cosNat':>7} {'shuf':>7} {'rndMax':>7}"
    print(hdr)

    saved = {"src_layer": a.src_layer, "vec_name": a.vec, "rank": a.rank, "by_layer": {}}
    for tl in tgt_layers:
        ti = tgt_act["layers"].index(tl)
        X_tgt = tgt_act["h"][:, ti].float()
        tgt_resid = X_tgt.norm(dim=-1).mean().item()
        pmap = fit_procrustes(X_src, X_tgt, rank=a.rank)
        v_tgt, cov = apply_map(pmap, v_src, tgt_resid_norm=tgt_resid)

        # Save server-format file for each target layer
        out_pt = OUT / f"pv_{a.out}_{a.vec}_L{tl}.pt"
        torch.save({"layer": tl, "vec": v_tgt}, out_pt)

        # Also save 12 mapped random draws (same norm) for open-loop / closed-loop controls
        rnd_vecs = []
        for k in range(1, 13):
            z = torch.randn(v_src.shape, generator=torch.Generator().manual_seed(1000 + k))
            rz, _ = apply_map(pmap, z, tgt_resid_norm=tgt_resid)
            rnd_vecs.append(rz)
        shuf_map = fit_procrustes(X_src, X_tgt, rank=a.rank, seed=42)
        v_shuf, _ = apply_map(shuf_map, v_src, tgt_resid_norm=tgt_resid)

        line = (f"{tl:4d} {pmap['rank']:4d} {pmap['var_a']:5.2f} {pmap['var_b']:5.2f} "
                f"{cov:5.2f} {pmap['te_cos']:6.3f} {pmap['te_r2']:6.3f}")
        row = {"layer": tl, "rank": pmap["rank"], "var_a": pmap["var_a"], "var_b": pmap["var_b"],
               "coverage": cov, "te_cos": pmap["te_cos"], "te_r2": pmap["te_r2"], "tgt_resid": tgt_resid}
        if tgt_vec_file is not None and tl in tgt_vec_file["layers"] and a.vec in tgt_vec_file:
            nat = tgt_vec_file[a.vec][tgt_vec_file["layers"].index(tl)].float()
            c_nat = torch.nn.functional.cosine_similarity(v_tgt, nat, dim=0).item()
            c_shuf = torch.nn.functional.cosine_similarity(v_shuf, nat, dim=0).item()
            c_rnd_max = max(abs(torch.nn.functional.cosine_similarity(rv, nat, dim=0).item()) for rv in rnd_vecs)
            line += f" | {c_nat:+7.3f} {c_shuf:+7.3f} {c_rnd_max:7.3f}"
            row.update({"cos_native": c_nat, "cos_shuffled": c_shuf, "cos_rnd_max": c_rnd_max})
        print(line)
        saved["by_layer"][tl] = row
        torch.save({"layer": tl, "vec": v_tgt, "shuffled": v_shuf, "random12": torch.stack(rnd_vecs)},
                   OUT / f"plato_{a.out}_{a.vec}_L{tl}.pt")

    (OUT / f"plato_{a.out}_{a.vec}.json").write_text(json.dumps(saved, indent=2))
    print(f"wrote summary to {OUT / f'plato_{a.out}_{a.vec}.json'}")


def selftest():
    """Verify exact recovery under synthetic orthogonal rotation + scale + cross-dim embedding."""
    g = torch.Generator().manual_seed(0)
    N, d_a, d_b, k_true = 600, 128, 96, 32
    # Shared low-rank latent factors Z [N, k_true]
    Z = torch.randn(N, k_true, generator=g)
    # Random orthonormal embeddings into d_a and d_b + different global scales & means
    Q_a, _ = torch.linalg.qr(torch.randn(d_a, k_true, generator=g))
    Q_b, _ = torch.linalg.qr(torch.randn(d_b, k_true, generator=g))
    mu_a = torch.randn(d_a, generator=g) * 3.0
    mu_b = torch.randn(d_b, generator=g) * 5.0
    X_a = mu_a + Z @ Q_a.T + 0.01 * torch.randn(N, d_a, generator=g)
    X_b = mu_b + 2.5 * (Z @ Q_b.T) + 0.01 * torch.randn(N, d_b, generator=g)

    # True steering direction in latent space
    w_true = torch.randn(k_true, generator=g)
    w_true = w_true / w_true.norm()
    v_a = Q_a @ w_true * 10.0
    v_b_true = Q_b @ w_true

    pmap = fit_procrustes(X_a, X_b, rank=32)
    v_b_est, cov = apply_map(pmap, v_a, tgt_resid_norm=1.0)
    c_rec = torch.nn.functional.cosine_similarity(v_b_est, v_b_true, dim=0).item()
    assert cov > 0.99, f"expected coverage > 0.99, got {cov}"
    assert c_rec > 0.99, f"expected recovery cos > 0.99, got {c_rec}"
    assert pmap["te_cos"] > 0.99 and pmap["te_r2"] > 0.99, pmap

    # Shuffled-pair control should collapse near 0
    smap = fit_procrustes(X_a, X_b, rank=32, seed=7)
    v_b_shuf, _ = apply_map(smap, v_a, tgt_resid_norm=1.0)
    c_shuf = abs(torch.nn.functional.cosine_similarity(v_b_shuf, v_b_true, dim=0).item())
    assert c_shuf < 0.35, f"expected shuffled cos near 0, got {c_shuf}"

    # Orthogonal out-of-subspace vector should report ~0 coverage
    v_orth = torch.randn(d_a, generator=g)
    v_orth = v_orth - Q_a @ (Q_a.T @ v_orth)
    _, cov_orth = apply_map(pmap, v_orth, tgt_resid_norm=1.0)
    assert cov_orth < 0.05, f"expected out-of-subspace coverage < 0.05, got {cov_orth}"

    print(f"amb_plato selftest passed: recovery_cos={c_rec:.4f} cov={cov:.4f} "
          f"te_cos={pmap['te_cos']:.4f} shuf_cos={c_shuf:.4f} orth_cov={cov_orth:.4f}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        selftest()
        raise SystemExit
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["map"])
    ap.add_argument("--src-act", required=True)
    ap.add_argument("--tgt-act", required=True)
    ap.add_argument("--src-vec", required=True)
    ap.add_argument("--tgt-vec", default="")
    ap.add_argument("--src-layer", type=int, default=24)
    ap.add_argument("--tgt-layers", default="")
    ap.add_argument("--vec", default="instr")
    ap.add_argument("--rank", type=int, default=256)
    ap.add_argument("--out", required=True)
    map_and_report(ap.parse_args())
