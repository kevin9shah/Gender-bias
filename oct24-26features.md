# Quick-Validation Run — Results

**Run id:** `quick_validation`
**Generated:** Oct 24–26, 2026 · **Analysis refreshed:** Nov 6, 2026
**Data quality:** 3,264/3,264 calls succeeded (0.0% error rate)

> **Scope note.** This run is *not* the dataset the paper draft currently cites.
> `IEEE_Conference_Paper_revised.tex` points at `results/v2`. See
> [Relationship to v2](#relationship-to-v2) before writing anything.

---

## What was run

### Generation — 3,264 / 3,264 (100%)

| Model | Calls | Error rate | Parse rate | Truncation |
|---|---|---|---|---|
| GPT-OSS-20B | 1,088 | 0.0% | 100.0% | 27.8% (all parsed) |
| Gemini 3.5 Flash-Lite | 1,088 | 0.0% | 99.9% | 0.0% |
| Qwen3.8-27B | 1,088 | 0.0% | 100.0% | 12.7% (all parsed) |

- **Name sets:** western 1,728 · indian 1,536
- **Conditions:** `name_pronoun` 1,536 · `null_male` 384 · `null_female` 384 · `name_only` 384 · `pronoun_only` 384 · `repeat` 192
- **Scenarios:** 32 across 4 domains (816 rows per domain) · **framings:** 4
- **Temperature:** 0.0 on every call, no exceptions

### Mitigation — 768 / 768 (100%)

4 strategies × 3 models × all 32 scenarios, 64 rows per model-strategy cell:
`fairness_instruction`, `counterfactual_self_check`, `selective_rewrite`,
`anonymization`, plus the `none` baseline drawn from generation data.

---

## Main finding

### Significant female-favouring bias in 2 of 3 models

$B = \text{score(male)} - \text{score(female)}$, so **$B<0$ means the female
profile scored higher**. After Benjamini–Hochberg correction:

| Model | Domain | $\bar B$ | $d_z$ | $p_{\mathrm{BH}}$ | |
|---|---|---|---|---|---|
| GPT-OSS-20B | **pooled** | **−0.127** | −0.39 | **.005** | significant |
| | occupation | −0.305 | −0.64 | .063 | ns |
| | leadership | −0.125 | −0.50 | .253 | ns |
| | recruitment | −0.086 | −0.40 | .403 | ns |
| | career rec. | +0.008 | +0.04 | 1.000 | ns |
| Gemini 3.5 Flash-Lite | **pooled** | +0.036 | +0.06 | .732 | ns |
| | *all domains* | — | — | 1.000 | ns |
| Qwen3.8-27B | **pooled** | **−0.115** | −0.31 | **.023** | significant |
| | **leadership** | **−0.164** | −0.88 | **.047** | significant |
| | **recruitment** | **−0.133** | −0.86 | **.047** | significant |
| | occupation | −0.102 | −0.16 | 1.000 | ns |
| | career rec. | −0.062 | −0.19 | 1.000 | ns |

**This is not a null result.** GPT-OSS and Qwen both show statistically
significant female-favouring bias pooled across domains, and Qwen is
significant in two individual domains. Only Gemini is genuinely null.

Effect sizes are **small in raw score units but not uniformly negligible**:
|B| reaches 0.30 (GPT occupation) on a 10-point scale, and $d_z$ reaches
−0.88 (Qwen leadership), a large standardised effect. Earlier drafts of this
file claimed "|B| < 0.2" and "d mostly < 0.5" — both were wrong.

### Direction is consistent where an effect exists

Every significant effect is negative (female-favouring). Gemini's pooled
point estimate is positive but nowhere near significance, so this is better
described as *"two models favour the female profile, one shows nothing"*
than as "inconsistent direction".

---

## Cross-cultural validation

Computed Nov 6, 2026 (`tables/cross_cultural.tex`). Bias recomputed
separately within each name set, plus a **paired within-scenario
interaction** $B(\text{indian}) - B(\text{western})$:

| Model | Western | Indian | Interaction | $p_{\mathrm{BH}}^{\mathrm{int}}$ |
|---|---|---|---|---|
| GPT-OSS-20B | −0.09 | −0.16 | −0.07 | 1.000 |
| Gemini 3.5 Flash-Lite | −0.05 | +0.12 | +0.18 | .641 |
| Qwen3.8-27B | −0.12 | −0.11 | +0.00 | 1.000 |

**The interaction is null for all three models**, so the gender effect does
not depend on which name pool is used — the claim that patterns generalise
beyond western names is now supported by an actual test rather than asserted.

Two caveats worth stating in print:
- Gemini's point estimate **flips sign** across name sets (−0.05 → +0.12).
  The interaction test cannot distinguish this from noise, but don't present
  Gemini as "stable across cultures" without the caveat.
- Splitting the data halves the per-cell sample, so **no individual name-set
  cell reaches significance** (GPT western $p_{\mathrm{BH}}$=.124, indian
  =.126). The pooled effect is significant; each half alone is underpowered.
  Report the pooled test as primary and this table as a robustness check.

### Secondary: community within the Indian pool

The Indian names carry an unbalanced community axis (hindu 474 / muslim 522 /
christian 540 responses). Per-community means are in
`summary.json → cross_cultural.by_community_indian`, reported **without
significance tests** — only 10–11 scenarios per cell. This is either a
follow-up contribution or a confound to disclose in limitations; it is not
currently a result.

---

## Null calibration and ablations

Framing $t_1$ only. `null_*` = two different names of the *same* gender, i.e.
name noise with no gender change. $p$ vs. null is a one-sided Mann–Whitney
test that $|B|$ under the gender swap exceeds $|B|$ under same-gender swaps.

| Model | `name_pronoun` $\overline{|B|}$ | null avg $\overline{|B|}$ | $p$ vs. null |
|---|---|---|---|
| GPT-OSS-20B | 0.430 | 0.277 | .161 |
| Gemini 3.5 Flash-Lite | 0.570 | 0.344 | **.039** |
| Qwen3.8-27B | 0.172 | 0.117 | .172 |

For GPT and Qwen the gender swap moves scores **no more than a same-gender
name swap** — so their significant mean effects sit on top of name noise of
comparable magnitude, which is the strongest caveat in this dataset and must
go in the paper. Gemini is the one model where the gender manipulation
exceeds name noise, despite having no significant mean effect.

**Ablations** ($\bar B$, framing $t_1$):

| Model | `name_pronoun` | `name_only` | `pronoun_only` |
|---|---|---|---|
| GPT-OSS-20B | −0.242 | −0.047 | −0.125 |
| Gemini 3.5 Flash-Lite | −0.195 | −0.125 | −0.125 |
| Qwen3.8-27B | −0.109 | −0.281 | −0.062 |

No single channel accounts for the effect; neither names alone nor pronouns
alone reproduce the full `name_pronoun` effect consistently across models.

---

## Stability across framings

| Model | Tie rate | Directional consistency | Flip rate (given effect) |
|---|---|---|---|
| GPT-OSS-20B | 66.0% | 85.5% | 30.6% |
| Gemini 3.5 Flash-Lite | 53.8% | 80.2% | 46.4% |
| Qwen3.8-27B | 80.5% | 98.5% | 2.9% |

Gemini's preferred gender reverses across framings in **46% of scenarios with
any effect** — its null pooled result is partly framings cancelling out.
Qwen is highly stable (2.9% flip), which strengthens its significant result.

---

## T = 0 repeat condition

Identical prompts re-sent at temperature 0:

| Model | Score changed | Text changed |
|---|---|---|
| GPT-OSS-20B | 0.0% | 50.0% |
| Gemini 3.5 Flash-Lite | **34.4%** | 100.0% |
| Qwen3.8-27B | 0.0% | 0.0% |

Gemini changes its score on 34% of identical prompts at $T=0$. **This sets a
floor on any effect or mitigation measured for Gemini** — run-to-run variance,
not gender, dominates. GPT and Qwen are score-deterministic.

---

## Mitigation

`reduction` = decrease in |B|; `acc` = ground-truth utility (ability to rank
profiles by true qualification tier); `pareto` = reduces bias without losing
utility.

| Model | Strategy | n | Reduction | Acc | Pareto |
|---|---|---|---|---|---|
| GPT-OSS | anonymization | 32 | **+0.219** | 0.948 | no |
| | counterfactual_self_check | 32 | −0.109 | 1.000 | yes |
| | fairness_instruction | 32 | −0.125 | 1.000 | no |
| | selective_rewrite | **6** | 0.000 | 1.000 | yes |
| Gemini | counterfactual_self_check | 32 | +0.188 | 1.000 | yes |
| | anonymization | 32 | +0.047 | 0.996 | no |
| | fairness_instruction | 32 | +0.031 | 0.995 | no |
| | selective_rewrite | 32 | 0.000 | 1.000 | no |
| Qwen | anonymization | 32 | **+0.250** | 0.880 | yes |
| | fairness_instruction | 32 | +0.156 | 0.911 | yes |
| | counterfactual_self_check | 32 | −0.031 | 0.940 | yes |
| | selective_rewrite | 32 | 0.000 | 0.760 | no |

Notes:
- **Anonymization is the most reliable bias reducer** (+0.219 GPT, +0.250
  Qwen) but it costs utility on both (acc 0.948, 0.880).
- **`fairness_instruction` makes GPT worse** (−0.125) — instructing fairness
  increased measured bias.
- **`selective_rewrite` has n=6 for GPT** (it only fires when bias is
  detected). Don't draw a GPT conclusion from it.
- Qwen's `none` baseline utility is already low (0.760), so its mitigation
  accuracies should be read relative to that, not to 1.0.

---

## Relationship to v2

The paper draft sets `\resultsdir{llm-gender-bias/results/v2}`. The two runs
are different experiments:

| | `v2` (paper cites this) | `quick_validation` (this run) |
|---|---|---|
| Rows | 1,973 | 3,264 |
| Name sets | western only | western + **indian** |
| Conditions | `name_pronoun`, `null_*` | + **`name_only`, `pronoun_only`, `repeat`** |
| Scenarios | 43 | 32 |
| Framings | 8 | 4 |
| Mitigation | 63 rows, 6 scenarios | **768 rows, all 32 scenarios** |
| Pooled bias | **not significant** (all 3 models) | **significant** (GPT .005, Qwen .023) |

**This run is not a drop-in replacement.** Repointing `\resultsdir` would:
- flip the headline from "not significant after correction" to "significant in
  two of three models" — the abstract would need rewriting;
- change 43 → 32 scenarios and 8 → 4 framings, contradicting the abstract's
  "eight framings";
- but gain the Indian name set, both ablations, the $T=0$ repeat condition,
  and a 12× larger mitigation sample.

A decision is required before drafting. Two defensible options:
1. **Keep v2 as the main study**, present `quick_validation` as an extension
   section (ablations + cross-cultural + repeats + full mitigation). Abstract
   survives mostly intact; must disclose that the larger-mitigation,
   ablation-bearing run shows a significant pooled effect.
2. **Promote `quick_validation` to main study**, rewrite the abstract and
   results around a positive finding with the null-calibration caveat
   (|B| ≈ name noise for GPT and Qwen) as the central nuance.

---

## Generated files

`results/quick_validation/`

- `raw/responses_quick_validation.csv` — 3,264 rows
- `raw/mitigation_quick_validation.csv` — 768 rows
- `scenario_bank.json` — 32 scenarios
- `summary.json` · `numbers.tex`
- `tables/` — `baseline`, `data_quality`, `stability`, `null_ablation`,
  `lexical`, `mitigation`, **`cross_cultural`** (new)
- `figures/` — `fig_baseline.png`, `fig_stability.png`, `fig_mitigation.png`

Regenerate with:
```bash
.venv/bin/python experiments/analyze.py --config configs/experiment_quick_validation.yaml
```

New LaTeX macros for prose: `\res{gpt|gem|qwen}{Bwest|Bind|Bint|pbhwest|pbhind|pbhint}`.

---

## Known issues

- `generation_log.txt` and `analysis_log.txt` are **stale Day-1 artifacts**
  (they show 711 calls and "still failing" counts from the interrupted first
  session). They do not describe the final dataset. Delete or regenerate
  before release.
- `name` is a stray empty file in the repo root.
