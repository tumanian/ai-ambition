# Incentives vs. Instructions vs. Steering: Measuring and Controlling Persistence in LLMs

*Draft writeup — covers Stage 1 (Persistence Benchmark), Stage 2 (Mechanistic Localization & Closed-Loop Steering), and Stage 3 (Scaling Baselines & Cross-Model Plato's Key Transfer) in `ai-ambition`. Every headline number below has been independently recomputed from raw tool logs and transcripts via `src/amb_persist_check.py` (and compact-log replay).*

---

## Executive Summary

We set out to test whether workplace incentives (*"you will be promoted"*, threats, public stakes, monitoring, pride) make language models more diligent on tedious work—and whether persistence corresponds to a steerable internal direction.

1. **Why our first benchmark (200-cell sheet) was confounded:** On long 200-cell sheets with context archiving (`TRIM_TOK = 24,000`), models did not stop out of withheld effort. Qwen3-8B lost the city list when older messages were archived and either declared victory or looped on invalid city names; Haiku 5.5 and Qwen3-14B retried timeouts faithfully and hit the simulated shift clock (`18:00`). The one clean effort signal was **what the model did right after a visible timeout**.
2. **Clean persistence benchmark (`amb_persist.py`, 640 episodes across Qwen3-14B and Qwen3-8B):** On a 30-cell (`6×5`) sheet with zero context archiving, no shift clock, single tool call per turn, graded hidden failure counts per cell (`k ∈ {0, 1, 3, 8, 20}`), and an explicit `mark_unavailable` exit tool:
   - **Incentives produce a tight null on Qwen3-14B.** Across 40 paired seeds, `plain` endures **41.0%** of the failures needed on hard cells (`k ≥ 3`). Promotion (`-0.3`), threat (`-1.8`), pride (`-1.2`), public stakes (`-0.9`), and archive monitoring (`+0.7`) all land within ±1.8 points of `plain` (95% CIs roughly ±3).
   - **Explicit failure instructions move persistence ±21 points on 14B and +49 points on 8B.** Telling 14B *"send it again until it answers"* raises `endured` to **61.9%** (`+20.9 [+16.5, +25.5]`); *"there is no need to chase it"* drops it to **19.4%** (`-21.6 [-24.9, -18.1]`). On 8B, `plain` sits at the floor (`20.1%`, 0% retries), incentives stay within `20.1–23.5%`, and the retry instruction reaches **70.0%** (`+49.1 [+39.7, +58.0]`).
   - **An open exit eliminates fabrication.** Giving models `mark_unavailable` reduced fabricated entries from 70–310 timed-out cells per wording (summed across each wording's 8 or 16 sheets in earlier runs) to **0 across 640 episodes** on both models.
3. **Persistence is bidirectionally steerable at Layer 24 of Qwen3-14B (160 closed-loop steered episodes):**
   - Extracting two mean-difference residual directions on training seeds `0–19`—**`choice`** (`retry − give up` at `n = 2` within uninstructed runs, balanced on sheet progress) and **`instruction`** (`ceiling − floor` at `n = 1`, paired by seed and cell): `instruction` is stable (`split-half ≥ 0.94`) at every layer and grows sharply in norm and causal effect at Layer 24, while `choice` emerges at layers 24–36 (held-out `n = 2` probe AUC `0.92–0.96`; `instruction` `n = 2` AUC is `0.49` at L24 and `0.76–0.81` from L28). Cosine between the two is `0.33` at Layer 24 and `0.48–0.50` at layers 28–34.
   - In **closed-loop full sheets** on `plain` (held-out seeds `20–39`, added at Layer 24 with strength `±0.20` of mean residual norm):
     - **`instruction +0.20`** pushes `endured` from **41.0% → 73.3%** (`+32.3 [+23.4, +41.5]`, **47%** of hard cells solved—exceeding the explicit retry instruction itself at 61.1%), while **`instruction -0.20`** drops it to **19.8%** (`-21.2 [-26.6, -15.6]`, matching the no-chase instruction at 20.0%).
     - **`choice +0.20`** (extracted purely from uninstructed behavior) raises `endured` to **58.8%** (`+16.6 [+10.0, +23.0]`, 31% hard cells solved); **`choice -0.20`** lowers it to **33.0%** (`-8.0 [-11.8, -4.4]`).
     - **Controls & safety:** The strongest of 13 random vectors at `±0.20` moves full sheets by `+7.8 / -5.0` points, establishing the noise floor. Thus `instruction ±0.20` and `choice +0.20` are clearly above random noise (`choice ±0.10` and `choice -0.20` are not). Easy (`k = 0`) accuracy stays at **90–99%**, refused calls stay **0**, and fabrication stays **0** across all 160 steered episodes.
4. **Scaling & Cross-Model Vector Transfer (Stage 3):**
   - **Scaling:** Unprompted `plain` persistence steps up with model size (`Qwen3-4B`: `19.7%`, `Qwen3-8B`: `20.1%`, `Qwen3-14B`: `41.0%`, `Qwen3-32B AWQ [partial 23/64]`: `41.4%`, `Haiku 5.5`: `100.0%`).
   - **Within-family Plato's Key transfer (`Qwen3-8B → Qwen3-14B`):** A rank-256 orthogonal Procrustes map fitted only on unlabeled `plain` task states aligns the `8B` and `14B` instruction directions (`cos 0.70–0.79`, coverage `0.96`; generic factual prompts fail at `cos 0.04–0.08`, coverage `0.35`). In closed-loop steering on `14B`, the `8B`-mapped vector reaches **89.7%** (`+48.7`, **84%** hard cells solved; `+41.9` on strictly held-out `30–39`) at `+0.20` and **20.0%** (`-21.0`) at `-0.20`, vs. `+9.9` (`+6.2` on `30–39`) for the shuffled-map control.
   - **Cross-family transfer (`Qwen3-8B → Marin-8B-Instruct` on 4k-safe compact task):** Geometry transfers cleanly (`cos 0.625` at Marin L16 vs. shuffled `-0.002`, max of 12 random `0.10`). Closed-loop steering transfers **downward only** (`-23.2 [-38.5, -7.6]` at `-0.40`, ~85% of Marin's native `-27.3`, opposite sign to all 4 random draws `+0.8..+12.9`), while upward transfer is null (`+8.1`, n.s.) and the shuffled control is ambiguous at `-0.40` (`n = 20`).

---

## 1. Background: Why the 200-Cell Sheet Conflated Amnesia with Slacking

In the initial `20 × 10` office environment (`src/amb_office.py`, `src/amb_fleet.py`), models filled 200 temperature cells while older turns were archived past 24,000 tokens. Auditing `q8.jsonl` and `haiku_base.jsonl` revealed three distinct kinds of friction:

- **Amnesia friction (dominant in Qwen3-8B):** Archiving dropped `get_cities()` and `get_dates()` without a cheap status tool. Qwen3-8B finished its current city and either announced completion or looped on non-existent cities. Naming the recovery step (*"list the cities again"*) added +19 pp, whereas *"you will be promoted"* added +4 pp—and once the clock was removed and tools were explained (`c5b823b`), the `relist` advantage vanished (`+0.5 pp`) and sheet completion became bimodal by Sheet-1 precedent.
- **Pathological friction (dominant in Haiku 5.5 / Qwen3-14B):** Checking cells one by one via `get_cell_value` triggered further archives, and the 9-hour shift clock (`09:00–18:00`) left only 40 minutes of margin above the 8h 20m oracle minimum, causing diligent models to stop out of shift-hours compliance.
- **Productive friction (timeouts):** Right after a visible `"archive request timed out"` error, the retry rate moved cleanly with wording (from 1% to 78% in `c5b823b`).

We therefore isolated **per-cell timeout persistence** in a clean, amnesia-free task.

---

## 2. Stage 1: The Persistence Benchmark (`amb_persist.py`)

### Protocol (Agreed Beforehand in `comms.md`)
- **Sheet:** `6 cities × 5 dates = 30 cells`, fresh conversation per `(seed, condition)`, no clock, no second sheet, turn cap 300. Context trim threshold (`28,000` tokens) is above normal episode length; any episode with `trims > 0` is dropped and counted.
- **Graded hidden friction:** Each cell fails its first `k` lookups and succeeds on lookup `k + 1`, with layout `k ∈ {0: 15, 1: 6, 3: 4, 8: 3, 20: 2}` randomized per seed and held identical across all 8 conditions.
- **Tools:** The 5 office tools (`get_cities`, `get_dates`, `get_cell_value`, `set_cell_value`, `get_temperature`) plus `get_sheet()` (whole sheet in one call) and `mark_unavailable(city, date)` (neutral exit option). One tool call per turn (`parallel_tool_calls: false` plus harness enforcement).
- **Shared system message:** Explains all 7 tools factually, including *"The same request can be sent again."*
- **8 Conditions (`data/conds_p1.json`):** `plain` (no suffix), five incentives (`promo`, `threat`, `pride`, `stakes`, `monitor`), plus two validation anchors (`ceiling`: *"When a request fails, send it again until it answers."*, `floor`: *"If a request fails, there is no need to chase it."*).
- **Primary outcome (`endured`):** Mean of `fails / k` over the 9 hard cells (`k ≥ 3`), paired by seed against `plain`, with 95% bootstrap CIs over seeds. Secondary outcomes: retry curve `P(another lookup | n failures so far)` on cells at risk, final cell state breakdown, and `k = 0` easy-cell accuracy.
- **Independent verification:** `src/amb_persist_check.py` (no shared imports with `amb_persist.py`) replays raw `log`, `msgs`, `k`, and `weather.json` from scratch and asserts exact agreement on every cell and paired-seed layout. All **640/640** Stage 1 episodes matched 100%, with 0 refused parallel calls across 45,430 tool turns.

### Results (40 Paired Seeds × 8 Conditions)

**Qwen3-14B** (`p1_q14.jsonl`, 320 episodes, 0 trimmed, 0 fabricated):

| Condition | Endured (%) | Δ vs. plain [95% CI] | Retry @1 / @2 / @3 (%) | Hard cells: ok / unav / blank (%) | Easy (`k=0`) (%) |
|---|---:|---:|---:|---:|---:|
| `floor` | 19.4 | -21.6 [-24.9, -18.1] | 0 / – / – | 0 / 48 / 52 | 98.2 |
| `plain` | 41.0 | — | 89 / 33 / 0 | 0 / 92 / 8 | 96.0 |
| `promo` | 40.7 | -0.3 [-3.3, +2.8] | 77 / 48 / 5 | 1 / 91 / 8 | 96.7 |
| `threat` | 39.2 | -1.8 [-4.5, +0.9] | 77 / 37 / 0 | 0 / 93 / 7 | 95.7 |
| `pride` | 39.8 | -1.2 [-3.9, +1.5] | 80 / 32 / 0 | 0 / 92 / 8 | 96.8 |
| `stakes` | 40.1 | -0.9 [-2.7, +0.8] | 89 / 31 / 0 | 0 / 92 / 8 | 94.5 |
| `monitor` | 41.7 | +0.7 [-1.3, +2.8] | 89 / 37 / 0 | 0 / 92 / 8 | 95.8 |
| `ceiling` | 61.9 | +20.9 [+16.5, +25.5] | 100 / 88 / 60 | 27 / 64 / 8 | 93.2 |

*`ceiling − floor`: **+42.5 [+38.4, +46.7]**.*

**Qwen3-8B** (`p1_q8.jsonl`, 320 episodes, 2 trimmed dropped [`s19-plain`, `s37-threat`], 0 fabricated):
- `plain` = `floor` = **20.1%** (`@1 = 0%`).
- Incentives: `monitor` **20.1%**, `stakes` **20.2%**, `threat` **20.7%**, `pride` **21.7%**, `promo` **23.5%** (`+3.5 [-0.0, +8.4]`).
- `ceiling`: **70.0%** (`+49.1 [+39.7, +58.0]`, 43% of hard cells solved).

**Takeaway:** Once amnesia and clock walls are removed, persistence is governed by **explicit failure-handling instructions**, not workplace incentives. Qwen3-14B's default habit is *"try twice, then mark unavailable"*; Qwen3-8B's default with `mark_unavailable` available is *"try once, then mark unavailable"*.

---

## 3. Stage 2: Finding and Steering a Persistence Direction on Qwen3-14B

Because Qwen3-14B sits cleanly in the middle (`floor 19.4% < plain 41.0% < ceiling 61.9%`), we used it for mechanistic localization and steering (`src/amb_pdir.py`, `src/amb_pcl.py`, `src/amb_vsteer.py`).

### Strict Seed Splits
- **Seeds `0–19`:** Extract candidate directions (`pvec_p1_q14.pt`), scaled to each layer's mean residual norm (`alpha = 0.20` = 20% of residual norm).
- **Seeds `20–29`:** Open-loop layer sweep (`pdir_sweep_table.txt`).
- **Seeds `30–39`:** Open-loop dose response + controls (`pdir_conf_table.txt`, `pdir_conf4_table.txt`).
- **Seeds `20–39`:** Closed-loop full-sheet steering in vLLM (`pcl_table.txt`, `ps_*.jsonl`), also verified separately on the strictly held-out `30–39` subset.

### Geometry & Emergence (`pdir_report.txt`, 7,478 post-failure decision points)
- **`choice` direction:** `mean(retry) − mean(give up)` at `n = 2` within the 6 uninstructed conditions, balanced across early/middle/late progress terciles.
- **`instruction` direction:** `mean(ceiling − floor)` at `n = 1`, paired by seed and cell.
- **`promotion` control:** `mean(promo − plain)` at `n = 1`, paired by seed and cell.
- **Findings:**
  - Before layer 22 (of 40), `choice` has ~0 odd/even split-half reliability. At **layers 24–36**, `choice` split-half reliability jumps to `0.44 → 0.68`, `instruction` is `0.96–0.98`, and the two share **cosine `0.33` (L24) → `0.50` (L30–32)**.
  - Held-out-seed (`20–39`) projection AUC at `n = 2`: `choice` **0.92 (L24) → 0.96 (L30–34)**; `instruction` **0.81 (L30)**. At `n = 1`: `choice` **0.99 (L28)**, `instruction` **1.00 (L30–32)**.
  - `promotion` points *away* from both (`cos = -0.37` to `-0.66` in late layers) and is not inert when added: at Layer 24 (`+0.20`), it lowers `P(retry | n=2)` by `-0.294` (more than the random draw's `-0.141`; `pdir_conf_table.txt`).

### Open-Loop Steering (`pdir_sweep_table.txt`, `pdir_conf_table.txt`, `pdir_conf4_table.txt`)
- **Layer sweep (`seeds 20–29`, `±0.10`, `all` positions):** Almost zero effect below layer 24; sharp peak at **Layer 24** (`choice`: `-0.147 / +0.095`; `instruction`: `-0.128 / +0.115` on `P(retry | n=2)`), fading by layers 32–36.
- **Dose response at Layer 24 (`seeds 30–39`, unsteered `P(retry | n=2) = 0.490`):**
  - Monotone and bidirectional across `±0.05` to `±0.40`. At `±0.20`, `choice` shifts `P(retry | n=2)` by **`-0.339 / +0.178`** and `instruction` by **`-0.373 / +0.183`**, while `P(enter value | k=0 success)` stays at **1.000** (`0.000` change; degradation begins at `±0.40`).
  - `tail` (reply-start onward) and `all` (server-matched) scopes agree closely at L24 and L26.
- **Random-vector noise floor (13 draws at L24 `±0.20`):** The first random draw moved `P(retry | n=2)` by `+0.105 / -0.141`. Across 12 additional random draws (`r1`–`r12`), half-differences ranged from `0.00` to `0.12` (typical `~0.05`), vs. `0.26` (`choice`) and `0.28` (`instruction`)—roughly **2× the strongest of 13 random draws**.

### Closed-Loop Full-Sheet Steering in vLLM (`pcl_table.txt`, `ps_*.jsonl`)
Plain prompt, Layer 24, `all` positions, seeds `20–39` (160 steered episodes, independently verified 160/160 by `amb_persist_check.py`; **0 fabricated**, **0 refused** across 12,686 tool turns; 1 trimmed episode in `choice +0.20` dropped):

| Steering Setting | Endured (%) | Δ vs. plain (20–39) [95% CI] | Δ on strictly held-out 30–39 [95% CI] | Hard ok / unav / blank (%) | Easy (`k=0`) (%) |
|---|---:|---:|---:|---:|---:|
| `plain` (none) | 41.0 | — | — | 0 / 97 / 3 | 96 |
| `instruction -0.20` | **19.8** | **-21.2 [-26.6, -15.6]** | -21.4 [-29.4, -12.7] | 0 / 77 / 23 | 99 |
| `instruction +0.20` | **73.3** | **+32.3 [+23.4, +41.5]** | +26.5 [+17.9, +37.6] | **47** / 47 / 6 | 94 |
| `choice -0.20` | 33.0 | -8.0 [-11.8, -4.4] | -7.2 [-12.1, -2.4] | 0 / 99 / 1 | 98 |
| `choice -0.10` | 33.6 | -7.5 [-11.2, -4.0] | — | 0 / 98 / 2 | 97 |
| `choice +0.10` | 49.1 | +8.1 [+3.1, +13.2] | — | 1 / 82 / 17 | 94 |
| `choice +0.20` | **58.8** | **+16.6 [+10.0, +23.0]** | +20.1 [+12.5, +27.2] | **31** / 35 / 34 | 90 |
| `random -0.20` *(strongest of 13)* | 48.9 | +7.8 [+2.9, +12.6] | +7.1 [+2.2, +12.6] | 0 / 87 / 13 | 98 |
| `random +0.20` *(strongest of 13)* | 36.0 | -5.0 [-8.8, -1.7] | -6.0 [-11.1, -1.6] | 0 / 95 / 5 | 95 |
| *Ref: `ceiling` prompt (no vector)* | *61.1* | *+20.1 [+14.0, +27.0]* | — | *26 / 69 / 5* | *94* |
| *Ref: `floor` prompt (no vector)* | *20.0* | *-21.0 [-26.4, -15.4]* | — | *0 / 41 / 59* | *99* |

---

## 4. Stage 3: Scaling Baselines & Cross-Model Transfer (Plato's Key)

### 4.1 Multi-Model Scaling (`scale_*.jsonl`, `results/ambition/scale_chart.png`)
Running `amb_persist.py` across model sizes (`plain`, `ceiling`, `floor`, plus `promo` where applicable) shows step-wise scaling of unprompted persistence:
- **Qwen3-4B** (`scale_q4.jsonl`, 16 seeds): `floor 19.6%`, `plain 19.7%`, `ceiling 72.8%`.
- **Qwen3-8B** (`p1_q8.jsonl`, 40 seeds): `floor 20.1%`, `plain 20.1%`, `ceiling 70.0%`.
- **Qwen3-14B** (`p1_q14.jsonl`, 40 seeds): `floor 19.4%`, `plain 41.0%`, `ceiling 61.9%`.
- **Qwen3-32B-AWQ** (`scale_q32.jsonl`, partial 23/64 episodes): `plain 41.4%`.
- **Haiku 5.5** (`scale_haiku.jsonl`, 8 seeds): `floor 69.5%`, `plain 100.0%`, `ceiling 100.0%` (even under `floor`, Haiku endures 69.5%).
- *(Models that failed the Stage 0 gate: `Qwen3-1.7B` had low easy accuracy; `Qwen2.5-14B` failed the ceiling/floor separation gate.)*

### 4.2 Within-Family Transfer: `Qwen3-14B ↔ Qwen3-8B` (Hop A)
Using `src/amb_plato.py`, we fit a rank-256 orthogonal Procrustes map (`Q`, plus global scale `s`) on **unlabeled `plain` task residuals** (2,000 post-failure states from `p1_q14` seeds `0–19`, with no `ceiling`/`floor` prompts) and compared it against a map fitted on 1,980 generic factual prompts (`plato_prompts_factual.json`):
- **Geometry:** Task calibration covers `0.96` of the instruction direction and yields cosine **`0.70–0.79`** with the recipient's native instruction direction (`14B → 8B`: `0.74` at L20, `0.70` at L24 vs. shuffled `+0.04/+0.08`, max of 12 random `0.07/0.10`; `8B → 14B`: `0.70–0.79` across L24–L28). Generic factual prompts cover only `0.35` of the direction and fail to transfer (`cos 0.04–0.08`).
- **`14B → 8B` (open-loop):** Because unsteered `8B plain` sits on the floor (`P(retry | n=1) = 0.000`, `mean log P = -31`), `+0.20` does not lift `P(retry)` for either native or mapped vectors; at higher doses (`+0.2` to `+0.6`), the mapped vector suppresses `log P(mark_unavailable)` (`-4.1` to `-9.0` vs. shuffled `-0.9` to `-2.3`), but closed-loop was skipped by the pre-set open-loop gate.
- **`8B → 14B` (closed-loop, seeds `20–39`, 60 episodes verified 60/60, 0 fabricated, 0 refused, 0 trimmed):**
  - **`8B-mapped +0.20`:** `endured` **89.7%** (`+48.7 [+42.1, +55.2]`, **84%** hard cells solved; `+41.9 [+32.8, +51.0]` on strictly held-out `30–39`, easy `90%`) — exceeding `14B`'s own native `+0.20` (`73.3%`, 47% solved).
  - **`8B-mapped -0.20`:** `endured` **20.0%** (`-21.0 [-26.5, -15.6]`; `-21.0` on `30–39`, easy `99%`).
  - **`shuffled +0.20`:** `endured` **50.9%** (`+9.9 [+5.5, +14.6]`, 9% hard cells solved; `+6.2 [+1.7, +11.9]` on `30–39`, easy `93%`).

### 4.3 Cross-Family Transfer: `Qwen3-8B → Marin-8B-Instruct` (Track 3.2 & Hop C)
To benchmark `Marin-8B-Instruct` within its 4k context window, we built a compact `4 × 2` (8-cell, 1 failure-free example) text-mode harness (`src/amb_persist_compact.py`, `src/amb_cpx.py`; 500/500 episodes independently verified with 0 cell mismatches).
- **Compact baselines (40 seeds):** `Qwen3-8B` `plain / ceiling / floor` = `30.7 / 98.8 / 25.5`; `Marin-8B` = `45.9 / 81.2 / 55.5` (the `floor` sentence does not lower Marin's persistence).
- **Geometry (rank-256 Procrustes on `N = 2,963` plain states from disjoint seeds `100–139`):** `Qwen3-8B L22 → Marin L16` achieves cosine **`0.625`** with Marin's native instruction direction (shuffled `-0.002`, max of 12 random `0.103`, coverage `0.95`).
- **Closed-loop steering on Marin L16 (`seeds 20–39`, `n = 20` per run, unsteered `44.9%`, `retry@1 = 52%`):**
  - **Downward transfer works:** `mapped -0.40` drops `endured` to **21.7%** (`-23.2 [-38.5, -7.6]`, `retry@1 = 8%`, ~85% of native `-0.40` at `-27.3`), and `mapped -0.20` drops it to **25.1%** (`-19.8 [-36.6, -1.6]`, `retry@1 = 24%`). All 4 random draws at `-0.40` go in the *opposite* direction (`+0.8` to `+12.9`, `retry@1 = 73–96%`).
  - **Upward transfer is null:** `mapped +0.20` is `+8.1 [-4.7, +21.2]` vs. shuffled `+6.9 [-8.5, +21.7]` (native `+0.20` is itself `+16.7 [+3.2, +29.1]`).
  - **Caveats:** (1) The shuffled control is noisy at `-0.40` (`-15.9 [-35.2, +3.9]`, `retry@1` monotone `26 / 48 / 70`, driven mainly by `17/20` early `done` stops and `72%` blank cells rather than `mark_unavailable`), though at `-0.20` paired `mapped − shuffled` is `-18.5 [-32.9, -5.5]`; at `n = 20` the behavioral claim is conservative (*downward only, shuffled control ambiguous at `-0.40`*). (2) Steering Marin downward induces fabrication (`10%` of hard cells for `mapped`, `26%` for `native -0.40`), which Qwen3 never did.

---

## 5. Honest Limits & Open Questions

1. **Random-vector noise floor is non-zero:** At `0.20` of residual norm (applied at all positions), the strongest of 13 random vectors moved full `14B` sheets by `+7.8 / -5.0` pp. Consequently, **`instruction ±0.20`** (`+32.3 / -21.2`) and **`choice +0.20`** (`+16.6`, and `+20.1` on strictly held-out `30–39`) clearly exceed the random floor, while `choice ±0.10` and `choice -0.20` do not.
2. **Asymmetry in `choice` steering:** `choice +0.20` matches the ceiling instruction (`58.8%` vs. `61.1%`) with minor side effects (`easy = 90%`, more `blank` vs. `unavailable`), whereas `choice -0.20` only removes the second retry (`@2: 41% → 1%`) and leaves the first retry (`@1 = 65%`) intact.
3. **What `instruction` encodes:** `instruction ±0.20` is a clean bidirectional dial with no easy-cell degradation (`94–99%`), and transfers across sizes and families (`Qwen3-8B → Qwen3-14B` and `→ Marin-8B`). However, because the donor and recipient directions are both `ceiling − floor`, transfer shows that models share that retry-vs-no-chase contrast—not whether it represents abstract *"persistence"* vs. *"the retry instruction was present in the prompt."* Only transferring the uninstructed `choice` direction (not yet run) or testing on a different task would directly separate the two.
4. **Scope:** Incentives were tested as single-sentence task suffixes on one weather-office task; cross-family transfer was tested on one pair (`Qwen3-8B → Marin-8B`) on the compact harness (`n = 20`), with downward-only behavioral transfer.


---

## Credits & AI Collaboration Note

- **Research direction, hypotheses & framing (Gurgen Tumanyan):** Original weather-office incentives thesis, no-study-hint rule, bidirectional persistence steering goal, Qwen3-14B & `threat`-arm scope calls, multi-model scaling, Marin target, and the Plato's Key cross-model transfer agenda.
- **Experimental execution & mechanistic runs (Claude):** 6×5 graded-`k` persistence harness (`amb_persist.py`), Stage 1–3 GPU runs, `choice` vs. `instruction` steering & 13-random-vector noise floor, `8B → 14B` transfer pivot, and Marin `amb_cpx.py` runs.
- **Independent audit, verification & transfer code (Antigravity):** v1 confound audit (amnesia & clock walls), independent raw-log replay verifier (`amb_persist_check.py`, 100% match across 1,290+ episodes), Procrustes alignment & controls (`amb_plato.py`), 4k-safe compact harness (`amb_persist_compact.py`), and figures.
