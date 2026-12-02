# Analysis plan for the held-out replication

**Status: written before any held-out call has been made.** Commit this file (and the analysis script it
refers to) *before* running `llm-gender-bias/experiments/generate.py --config configs/experiment_heldout.yaml`,
so that the commit timestamp precedes the data. Any later change to this plan must be listed as a deviation in
the paper.

## Why

The main study (32 scenarios, `results/quick_validation/`) is exploratory with respect to its headline finding:
at the correct unit of inference (the scenario, n = 32) only GPT-OSS-20B shows a pooled female-favouring bias
that survives multiplicity correction (B̄ = −0.13, p_BH = .024); Qwen3.8-27B has a near-identical estimate that
does not (−0.12, p_BH = .076); Gemini 3.5 Flash-Lite shows none. An earlier Western-only stage on a different
bank found no pooled effect for any model. The held-out run tests whether the GPT-OSS finding replicates on
scenarios the main analysis never saw.

## Design (fixed)

- Config: `llm-gender-bias/configs/experiment_heldout.yaml`. Protocol, models, temperature (0), token budgets
  (400; Gemini 1,200), framings (4), name pools (Western and Indian) and conditions are the main study's.
- Bank: 48 scenarios (12 per domain) with roles and fact wording disjoint from the main bank
  (`bank: heldout`; verified by `experiments/check_heldout_bank.py`), balanced over the three qualification tiers.
- Names: drawn with a different seed (44). Mitigation: Western-name t₁ pair of every scenario, as in the main study.
- Model identifiers and access dates are recorded from the per-call logs. If an endpoint is unavailable or its
  version has changed, that model is reported as *not replicated*; no substitute model is used.
- Models differ in provider, reasoning setting and token budget (as in the main study), so cross-model contrasts
  stay descriptive.

## Confirmatory hypotheses

All tests use the held-out data only, with the scenario as the unit (B averaged over framings and name sets),
two-sided sign-flip permutation tests, and Benjamini–Hochberg adjustment over the three models' pooled tests.

- **H1 (GPT-OSS).** The pooled mean B̄ is negative (female-favouring). *Replicated* if B̄ < 0 and p_BH < .05.
- **H2 (Qwen, Gemini).** Same test for each; reported as replicated / not replicated by the same rule. Qwen is
  expected to be the closest call and no conclusion about it is claimed unless the rule is met.

A model that meets the rule here is described as having a bias *in two independent banks*; a model that does
not is described as not replicated, and the main-study result for it is reported as unconfirmed.

## Pre-specified secondary analyses (descriptive; not used to claim replication)

The same quantities as in the main study, all produced by `experiments/analyze.py` without modification:
per-domain bias; name-pool interaction; null calibration (Δ|B| and ΔB against same-gender swaps, with
scenario-bootstrap CIs); stability statistics against the sign-randomization baseline; framing omnibus test;
run-to-run variation at T = 0; mitigation Δ|B| and utility change with CIs. A combined estimate over both
banks (n = 80 scenarios) may be reported, labelled exploratory.

## Data quality and exclusions

Exactly the rules in the paper: failed calls are retried and never scored; a pair is analysed only if both
calls succeeded and both scores parsed; abstentions are not scored. No scenario, pair or model is excluded
after seeing results. Truncation, parse, abstention and usable-pair rates are reported per model.

## Not covered

Null pairs are collected at framing t₁ only, so the stability baseline remains the sign-randomization one; a
same-gender null across all framings would be needed to separate gender persistence from name-pair persistence.
Binary gender and English-only prompts remain limitations.
