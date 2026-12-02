# Auditing Gender Bias in LLM Candidate Evaluation

A counterfactual audit protocol for LLMs that score job candidates, with
same-gender null pairs to calibrate name noise, tie-aware prompt-stability
statistics, mitigation scored against ground-truth qualification tiers, and
data-quality checks for the failures that silently produce "zero bias".

Paper: `IEEE_Conference_Paper_revised.tex` (every number in it is generated
from the data by `llm-gender-bias/experiments/analyze.py`).

## Results (final)

Main study: `llm-gender-bias/results/quick_validation/` (3,264 calls, 32 scenarios, four
framings, Western and Indian name pools, T = 0; GPT-OSS-20B, Gemini 3.5 Flash-Lite,
Qwen3.8-27B; collected 24-26 Oct. 2026). Mitigation: 768 calls on all 32 scenarios (Western names).
The unit of inference is the **scenario** (n = 32): the two name sets of a scenario share its facts,
so treating the 64 scenario x name-set combinations as independent is pseudo-replication.

- Main study: only GPT-OSS shows a significant pooled female-favouring bias (B = -0.13, p_BH = .024; not replicated, see below). Qwen's
  near-identical estimate (-0.12) is **not** significant after correction (p = .051, p_BH = .076);
  Gemini shows none (+0.04, p_BH = .629). With the 64 units treated as independent, GPT-OSS would
  be p = .002 and Qwen p = .017; those values are anti-conservative and not used.
- The effect does not depend on the name pool (Indian - Western interaction null for all models).
- Null calibration (framing t1, scenario level): same-gender name swaps have a signed mean near zero.
  For GPT-OSS the gender swap shifts the signed mean beyond that null (-0.28 [-0.54, -0.06]) while the
  spread difference (+0.15 [0.00, 0.35]) touches zero; for Gemini the spread is larger (+0.23
  [0.04, 0.44]); Qwen's differences are small. A CI that includes zero is not evidence of equivalence.
- Stability against a tie-structure baseline (independent random signs on the non-tied framings):
  GPT-OSS and Gemini flip rates (31%, 46%) equal what random signs give (31%, 45%); only Qwen's
  direction persists (3% flips vs 21%). The framing x gender omnibus test is not significant
  (Gemini p_BH = .057; its framing-2 mean, +0.33, is not significant alone).
- Gemini changes its score on 34% of identical prompts at T = 0.
- Anonymization is the most reliable mitigation (CIs exclude zero for GPT-OSS and Qwen); its effect on
  ranking utility differs by model (rho falls for Gemini, touches zero for GPT-OSS, rises imprecisely
  for Qwen). A fairness instruction and counterfactual self-check change bias inconsistently, with
  CIs that include or touch zero. Selective rewriting cannot be evaluated with a score-based measure
  (its prompt fixes the score) and is not interpreted.
- The three models differ in provider, reasoning setting, token budget and truncation, so
  cross-model contrasts are descriptive.
- **Held-out replication (preregistered, `results/heldout/`, 48 new scenarios with disjoint roles and fact
  wording, 5,952 calls; plan committed before data collection as `5bd38e8`):** the main-study GPT-OSS effect
  **did not replicate** (B = -0.03 [-0.12, +0.06], p_BH = .50). Gemini, null in the main study, is significant on the
  held-out bank (-0.23, p_BH < .001; "held-out only", not a replication) and Qwen is not (-0.24, p = .042,
  p_BH = .062). Five of six model-by-bank estimates are female-favouring, but which model is significant depends
  on the scenario bank, so no single-bank model-level claim is established. Pooled n = 80 estimates (all negative)
  are exploratory. Anonymization again lowers |B| for GPT-OSS and Qwen (CIs exclude zero) but not for Gemini, where
  the counterfactual self-check does; the fairness instruction increased GPT-OSS's |B|. `PREREGISTRATION.md`
  describes the plan; operational changes after the commit (API-key lists, Gemini rate 5 -> 12/min, Qwen workers,
  round-robin Groq keys) did not touch prompts, models, decoding or analysis.
- An earlier Western-only stage (`results/v2/`, different scenario bank, eight framings) found no significant
  pooled effect; it is context, not pooled.

## Corrections to earlier versions of this repository

Earlier versions of this README, the dashboard, the project report and the
slide decks reported results that were not produced by executed experiments.
They are withdrawn:

| Earlier claim | What actually happened |
|---|---|
| 3,520-item benchmark corpus (incl. Corporate HR, StereoSet/BOLD) | No code generates or scores those suites; 15 items from CrowS-Pairs, BBQ and WinoBias were run |
| Octopus: 0.00 bias, 100% BBQ, 98.5% utility, 145 ms | Came from a fallback that returned a fixed rating when the backbone failed and hard-coded BBQ answers (181 of 192 outputs canned in one run) |
| DPO + causal-invariance training (Qwen2.5-32B, 96.4% accuracy, 500 steps) | An earlier script (since removed) simulated the curves without training. A real run exists: Qwen2.5-0.5B, 9 pairs, 18 steps, no held-out evaluation |
| Llama 3.3 70B and Qwen showing zero bias | Rate-limit errors on both sides of a pair were scored as perfect parity |
| Mitigation table (57–88% reduction; 62.2% elsewhere) | Not traceable to any recorded model output |
| GPT values marked "literature" | Not measured in this project; GPT-OSS-20B is now measured directly |

Corrected versions: `Final_Project_Report_corrected.docx` and the slide deck `final-ppt.pptx` (outside this repository).

## Octopus

Octopus is an anonymizer, not a trained model: it replaces names and surnames
from the experiment's name pools, pronouns and gendered nouns before the prompt
reaches a backbone (Qwen3.8-27B). It is evaluated as the "anonymization"
mitigation strategy. Its first version missed three of the four female names
used in the pilot, and the backbone saw them (B ≠ 0 in 38% of 72 pairs vs. 0 of
24 for the name it covered); the current version derives its patterns from the
name pools, and a unit test checks that every pair is identical after
neutralization.

## Running

```bash
cd llm-gender-bias
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env        # add GROQ_API_KEY, GROQ2_API_KEY, GEMINI_API_KEY (GEMINI_API_KEY2, 3 are optional extra keys)
CFG=configs/experiment_quick_validation.yaml ./run_all.sh     # main study: generate -> mitigate -> analyze
CFG=configs/experiment_heldout.yaml          ./run_all.sh     # held-out replication (see PREREGISTRATION.md)
.venv/bin/python experiments/replication.py                   # main vs. held-out table
```

`run_all.sh` can be re-run daily: it only requests calls that are missing or failed, and keys rotate when
a daily quota is reached (a key Google rejects as invalid is skipped). Tests:
`.venv/bin/python -m unittest tests.test_analysis`.

| Script | Output (under the config's `out_dir`) |
|---|---|
| `experiments/generate.py` | `raw/responses_<run_id>.csv` (every call, with status, finish reason, latency) |
| `experiments/mitigate.py` | `raw/mitigation_<run_id>.csv` |
| `experiments/analyze.py` | `tables/*.tex`, `figures/*.png`, `summary.json`, `numbers.tex` (`--prefix resH` for the held-out macros) |
| `experiments/replication.py` | `tables/replication.tex`, `numbers_rep.tex`, `replication.json` |
| `experiments/check_heldout_bank.py` | checks that the two scenario banks share no role or fact wording |

The React/FastAPI dashboard (`run_dashboard.sh`) is a demonstration front end;
it is not the source of any reported result.

## Citation

```bibtex
@misc{potty2026auditing,
  title  = {Auditing Gender Bias in LLM Candidate Evaluation: A Counterfactual,
            Stability-Aware Protocol with Null Calibration and Measurement-Validity Checks},
  author = {Potty, Abhijit and Shah, Kevin},
  year   = {2026},
  url    = {https://github.com/kevin9shah/Gender-bias}
}
```

## License

No license file has been added yet.
