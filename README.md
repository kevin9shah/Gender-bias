# Auditing Gender Bias in LLM Candidate Evaluation

A counterfactual audit protocol for LLMs that score job candidates, with
same-gender null pairs to calibrate name noise, tie-aware prompt-stability
statistics, mitigation scored against ground-truth qualification tiers, and
data-quality checks for the failures that silently produce "zero bias".

Paper: `IEEE_Conference_Paper_revised.tex` (every number in it is generated
from the data by `llm-gender-bias/experiments/analyze.py`).

## Results (final)

Collected at T = 0 on 23–24 Oct. 2026 until free-tier quotas ran out:
GPT-OSS-20B, Gemini 3.5 Flash-Lite and Qwen3.8-27B, 20–43 complete scenarios
per model (Western names, eight framings, same-gender null pairs), plus a small
mitigation sample (at most 6 pairs per model). Results: `llm-gender-bias/results/v2/`.

- No pooled gender effect is significant after Benjamini–Hochberg correction.
- For GPT-OSS and Gemini, a gender swap moves scores no more than swapping
  between two names of the same gender. An earlier 12-scenario pilot with four
  fixed name pairs had reported small female-favouring effects; they do not
  replicate. Qwen's gender-swap differences exceed its null (p = .014, uncorrected).
- The direction of any difference reverses across paraphrased framings in most
  scenarios for Gemini and GPT-OSS; Qwen is stable.
- Anonymization (Octopus) makes the two prompts of a pair identical, yet GPT-OSS
  scored one identical prompt 5 and 8 on two calls: run-to-run variation, not
  gender, sets the floor for any mitigation. The mitigation sample is too small to
  rank strategies.

Implemented but not run (quota): an Indian name set, name-only / pronoun-only
ablations, a T = 0 repeat condition, and mitigation on every scenario.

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
cp .env.example .env        # add GROQ_API_KEY, GROQ2_API_KEY, GEMINI_API_KEY
./run_all.sh                # generate -> mitigate -> analyze; resumable
```

`run_all.sh` can be re-run daily: it only requests calls that are missing or
failed. Configuration: `configs/experiment_v2.yaml`. Tests:
`.venv/bin/python -m unittest tests.test_framework`.

| Script | Output |
|---|---|
| `experiments/generate.py` | `results/v2/raw/responses_v2.csv` (every call, with status, finish reason, latency) |
| `experiments/mitigate.py` | `results/v2/raw/mitigation_v2.csv` |
| `experiments/analyze.py` | `results/v2/tables/*.tex`, `figures/*.png`, `summary.json`, `numbers.tex` |
| `experiments/correct_report.py`, `correct_decks.py` | Regenerate the corrected report and decks from `summary.json` |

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
