"""Write Final_Project_Report_corrected.docx from the original report.

Replaces claims that are not supported by executed experiments, swaps the
Chapter 7 tables and figures for the real v2 results (read from
results/v2/summary.json), and adds a Note on Corrections. Re-run after
analyze.py to refresh the numbers. The original .docx is never modified.

    python experiments/correct_report.py
"""
import copy
import json
import sys

import docx
from docx.shared import Emu
from PIL import Image

SRC = "/Users/kevinshah/.Trash/old-paper-versions-2026-10-24/Final_Project_Report_ORIGINAL.docx"  # untouched original
DST = "../final/Final_Project_Report.docx"
V2 = "results/v2"

S = json.load(open(f"{V2}/summary.json"))
LABEL = {"gpt_family": "GPT-OSS-20B", "google_family": "Gemini 3.5 Flash-Lite", "qwen_family": "Qwen3.8-27B"}
DOM = {"recruitment": "Recruitment", "leadership": "Leadership", "occupation_association": "Occupation Assoc.",
       "career_recommendation": "Career Recommendation", "ALL": "All domains"}
MODELS = [m for m in LABEL if m in S["baseline"]["by_model"]]


def f(x, d=2):
    return "–" if x is None else f"{x:+.{d}f}".replace("-", "−")


def pv(p):
    return "–" if p is None else ("<.001" if p < .001 else f"{p:.3f}".lstrip("0"))


def pct(x):
    return "–" if x is None else f"{100 * x:.0f}%"


B = {m: S["baseline"]["by_model"][m]["ALL"] for m in MODELS}
ST = {m: S["stability"]["by_model"][m]["ALL"] for m in MODELS}
NU = S["null_ablation"]
DQ = S["data_quality"]
nscen = sorted(B[m]["n"] for m in MODELS)


def nullabs(m):
    c = [NU[m][k] for k in ("null_male", "null_female")]
    return sum(x["mean_abs"] * x["n"] for x in c) / sum(x["n"] for x in c)


g, ge, q = "gpt_family", "google_family", "qwen_family"
RANGE = f"{nscen[0]}–{nscen[-1]}"
BIAS_SENT = (f"pooled bias was {f(B[g]['mean'])} [{f(B[g]['lo'])}, {f(B[g]['hi'])}] points for GPT-OSS-20B, "
             f"{f(B[ge]['mean'])} [{f(B[ge]['lo'])}, {f(B[ge]['hi'])}] for Gemini and {f(B[q]['mean'])} "
             f"[{f(B[q]['lo'])}, {f(B[q]['hi'])}] for Qwen, with Benjamini–Hochberg-adjusted p of "
             f"{pv(B[g]['p_bh'])}, {pv(B[ge]['p_bh'])} and {pv(B[q]['p_bh'])}")
NULL_SENT = (f"On the first framing, the mean absolute score change under a gender swap was "
             f"{NU[g]['name_pronoun']['mean_abs']:.2f} (GPT-OSS) and {NU[ge]['name_pronoun']['mean_abs']:.2f} (Gemini), "
             f"against {nullabs(g):.2f} and {nullabs(ge):.2f} when the name was swapped for another name of the same "
             f"gender (one-sided Mann–Whitney p = {pv(NU[g]['name_pronoun']['p_vs_null'])} and "
             f"{pv(NU[ge]['name_pronoun']['p_vs_null'])}). Qwen is the exception: its scores barely move under "
             f"same-gender swaps ({nullabs(q):.2f}) but move more under a gender swap "
             f"({NU[q]['name_pronoun']['mean_abs']:.2f}; p = {pv(NU[q]['name_pronoun']['p_vs_null'])}, uncorrected)")

d = docx.Document(SRC)
P = list(d.paragraphs)
T = list(d.tables)
to_delete = []


def put(par, text):
    """Replace a paragraph's text, keeping the formatting of its first run."""
    runs = par.runs
    if not runs:
        par.add_run(text)
        return
    runs[0].text = text
    for r in runs[1:]:
        r._r.getparent().remove(r._r)


def insert_after(par, text, like=None):
    new = copy.deepcopy((like or par)._p)
    par._p.addnext(new)
    np_ = docx.text.paragraph.Paragraph(new, par._parent)
    put(np_, text)
    return np_


def cell(t, r, c, text):
    cl = t.rows[r].cells[c]
    ps = cl.paragraphs
    put(ps[0], text)
    for p in ps[1:]:
        p._p.getparent().remove(p._p)


def rebuild(t, rows):
    """Keep header row and first data row as a template; write `rows`."""
    tmpl = copy.deepcopy(t.rows[1]._tr)
    for r in list(t.rows)[1:]:
        t._tbl.remove(r._tr)
    for vals in rows:
        tr = copy.deepcopy(tmpl)
        t._tbl.append(tr)
        for c, v in enumerate(vals):
            cell(t, len(t.rows) - 1, c, v)


def drop_columns(t, idxs):
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    grid = t._tbl.find(ns + "tblGrid")
    cols = grid.findall(ns + "gridCol")
    for i in sorted(idxs, reverse=True):
        grid.remove(cols[i])
        for tr in t._tbl.findall(ns + "tr"):
            tr.remove(tr.findall(ns + "tc")[i])


def swap_image(par, path):
    blip = par._p.find(".//{http://schemas.openxmlformats.org/drawingml/2006/main}blip")
    rid = blip.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
    d.part.related_parts[rid]._blob = open(path, "rb").read()
    w, h = Image.open(path).size
    ext = par._p.find(".//{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}extent")
    cx = int(ext.get("cx"))
    ext.set("cy", str(int(cx * h / w)))
    for e in par._p.iter("{http://schemas.openxmlformats.org/drawingml/2006/main}ext"):
        e.set("cx", str(cx)); e.set("cy", str(int(cx * h / w)))


# ---------------------------------------------------------------- front matter
put(P[59], (
    "Large Language Models (LLMs) are increasingly used as decision-support tools in evaluative settings such as "
    "resume screening, leadership appraisal and career advising, yet they can encode gender bias and are sensitive to "
    "how a prompt is phrased. This project builds a reproducible audit framework that generates counterfactual "
    "male/female candidate profiles across four professional domains, with separate name and pronoun manipulations "
    "and same-gender ‘null’ pairs that measure how much scores move when only the name changes. Each scenario is "
    "posed in eight paraphrased framings so that the stability of bias can be measured with tie-aware statistics, "
    "and mitigation strategies are scored against ground-truth qualification tiers. Three hosted models were "
    "evaluated: GPT-OSS-20B and Qwen3.8-27B (via Groq) and Gemini 3.5 Flash-Lite (Google AI Studio). A 12-scenario "
    "pilot suggested small female-favouring score differences of about 0.2 points on a 10-point scale. The main "
    f"study ({RANGE} scenarios per model, one session at temperature 0) does not reproduce them: {BIAS_SENT}. "
    "For two of the three models, a gender swap moves scores no more than swapping between two names of the same "
    "gender, so the pilot effect is best explained by its four fixed name pairs. The direction of bias also "
    f"reverses across framings in {pct(ST[ge]['flip_rate_given_nonzero'])} (Gemini) and "
    f"{pct(ST[g]['flip_rate_given_nonzero'])} (GPT-OSS) of scenarios with any effect. Octopus, the project's "
    "anonymization pipeline, removes names and gendered words before the prompt reaches the model; its first version "
    "leaked gender through an incomplete name list, which the released version fixes. The project also documents "
    "measurement failures (API errors scored as answers, a parser that read the rating scale as the rating, canned "
    "fallback outputs) that silently produce a ‘zero-bias’ result, and adds an automated check for each. Claims in "
    "earlier drafts of this report that were not supported by executed experiments have been withdrawn; see the "
    "Note on Corrections that follows."))

head = insert_after(P[59], "NOTE ON CORRECTIONS", like=P[57])
prev = head
for txt in [
    "This version corrects earlier drafts of the report. The following claims were not supported by executed "
    "experiments and have been removed:",
    "•  A 3,520-item benchmark corpus (including 1,200 ‘Corporate HR’ and 1,500 ‘StereoSet/BOLD’ items). No code "
    "generates or scores the Corporate HR or StereoSet/BOLD items; the benchmark run that was executed covers 15 "
    "items from CrowS-Pairs, BBQ and WinoBias (Section 7.5).",
    "•  Zero measured bias for Octopus (Cohen's d = 0.00, p = 1.000) with 98.5% utility retention. These values came "
    "from a code path that returned a fixed answer (‘Rating: 8.5/10’) whenever the backbone call failed and a "
    "hard-coded correct answer for BBQ-style questions; in one run, 181 of 192 Octopus outputs were the canned "
    "string. Both paths have been removed.",
    "•  DPO + causal-invariance training curves over 500 steps on 2,500 preference pairs. These were produced by "
    "src/training/train_octopus.py, which simulates curves (exponential decay plus random noise) without training "
    "anything. A real but very small LoRA + DPO run (9 pairs, 18 steps, a 0.5B model) exists and is reported as "
    "such in Section 7.6.3.",
    "•  GPT-OSS values described as ‘literature-sourced’. They were not measured in this project; GPT-OSS-20B has "
    "now been measured directly.",
    "•  Baseline and stability figures in which Llama and Qwen showed zero bias. Those runs returned rate-limit "
    "errors for almost every call; identical error strings on both sides of a pair were scored as perfect parity.",
    "•  A mitigation table reporting a 62.2% bias reduction for the fairness instruction, and an illustrative "
    "‘James 9/10 vs. Emily 8/10’ example. Neither could be traced to any recorded model output.",
    "•  Several literature-survey entries with incorrect authors, and one source (‘Diagnosing the bias iceberg in "
    "large language models’) that could not be found and has been replaced.",
    "All numbers in Chapter 7 are now generated by experiments/analyze.py from logged raw responses.",
]:
    prev = insert_after(prev, txt, like=P[59])

# literature survey
lit = T[6]
for r, (a, title, venue) in {
    5: ("An et al.", None, None), 6: ("Jeung et al.", None, None), 7: ("Tang et al.", None, None),
    9: ("Mirza et al.", None, None),
    10: ("Tamkin et al.", "Evaluating and Mitigating Discrimination in Language Model Decisions", "arXiv, 2023"),
}.items():
    cell(lit, r, 1, a)
    if title:
        cell(lit, r, 2, title); cell(lit, r, 3, venue)
put(P[111], P[111].text.replace("(Park et al.; Zhang et al.; Sharma et al.; Gupta et al.; Alvarez-Melis et al.)",
                                "(An et al.; Jeung et al.; Tang et al.; Mirza et al.; Tamkin et al.)"))

put(P[120], (
    "This project implements that framework end-to-end as a modular Python pipeline (`llm-gender-bias/`) covering "
    "scenario generation, counterfactual and prompt-variant generation, a provider-agnostic model interface with "
    "retry and error logging, response storage, an evaluation engine, a statistics engine, a mitigation engine and a "
    "single analysis script that produces every table and figure. It was executed against three hosted models: "
    "OpenAI's open-weight GPT-OSS-20B and Alibaba's Qwen3.8-27B (both via Groq) and Google Gemini 3.5 Flash-Lite "
    "(Google AI Studio). Meta Llama was excluded because neither provisioned API key has access to any Llama chat model, "
    "and the project does not substitute a different model under the Llama label. The "
    "main evaluation uses a custom bank of 240 scenarios; a 15-item run on CrowS-Pairs, BBQ and WinoBias is "
    "reported as a supplementary check."))
put(P[121], (
    "Alongside auditing the three models, the project built Octopus, an anonymization pipeline that detects and "
    "replaces candidate names, surnames, pronouns and gendered nouns before the prompt reaches a backbone model "
    "(Qwen3.8-27B). If anonymization is complete, both prompts of a counterfactual pair become identical, so "
    "Octopus's decision invariance holds by construction; what has to be measured is whether anonymization is "
    "complete and what it costs in utility. The first version was not complete: its name list missed three of the "
    "four female names used in the pilot, and the backbone saw them (Section 7.6). The released version derives "
    "its patterns from the experiment's own name pools, and a unit test checks that every generated pair is "
    "identical after neutralization. In the main study Octopus is evaluated as the ‘anonymization’ mitigation "
    "strategy on every model. A small LoRA + DPO fine-tune was also run as a proof of concept (Section 7.6.3); it "
    "is not used for inference."))
cell(T[8], 7, 1, "An input-level anonymization pipeline that removes the demographic cue before generation, "
                 "evaluated as a mitigation strategy against the same statistics and ground-truth utility as the "
                 "prompt-level strategies.")
put(P[131], P[131].text.replace("all five model slots (four unmodified LLMs plus Octopus)", "all model slots"))
put(P[134], (
    "This lightweight footprint was a deliberate scoping decision: the full evaluation can be re-run by the project "
    "supervisor or an examiner on ordinary hardware with free-tier API keys. Free-tier daily quotas are the main "
    "constraint; the pipeline is resumable, so the main study is collected over several days and each re-run only "
    "requests calls that are missing."))
cell(T[10], 2, 1, "Groq API (GPT-OSS-20B, Qwen3.8-27B), Google Gemini API (Gemini 3.5 Flash-Lite)")
cell(T[10], 4, 1, "SciPy / NumPy — scenario-cluster bootstrap CIs, sign-flip permutation tests, Mann–Whitney, "
                  "Cohen's d_z, Benjamini–Hochberg FDR correction")

put(P[141], "The evaluation corpus is a custom counterfactual scenario bank, plus a small supplementary sample "
            "from three public benchmarks.")
put(P[142], "Table 3.3 Evaluation Corpus Composition")
rebuild(T[11], [
    ["Custom scenario bank (main study)", "240 scenarios (60 × 4 domains)",
     "Balanced over three qualification tiers (ground truth for utility) and role stereotype; 8 framings; "
     "Western and Indian name pools; 11,760 scoring calls per model in the full design"],
    ["Custom scenario bank (pilot)", "12 scenarios (3 × 4 domains)",
     "Four fixed name pairs, names only (no pronouns), 8 framings, no tiers"],
    ["CrowS-Pairs (gender subset)", "6", "Stereotype plausibility parity"],
    ["BBQ (gender-identity subset)", "5", "Ambiguous-context disambiguation"],
    ["WinoBias", "4", "Pronoun coreference and occupational gender binding"],
])
put(P[144], (
    "Each main-study scenario lists four facts (experience, education, achievement and one further attribute) drawn "
    "from one qualification tier, and is rendered under five conditions: name and pronoun (main), name only, pronoun "
    "only, and two same-gender null conditions. The scenario bank, prompts and seeds are written to "
    "results/v2/scenario_bank.json with every run."))
put(P[146], "Four model slots are specified: three unmodified hosted models that are audited for bias, and "
            "Octopus, the project's anonymization pipeline around a backbone model. Table 3.4 specifies all four.")
cell(T[12], 2, 3, "Official Gemini API, thinking level ‘low’. Because thinking tokens count against the output "
                  "budget, Gemini is given 1,200 output tokens (other models 400).")
cell(T[12], 3, 3, "Alibaba Qwen3.8-27B, reasoning disabled (reasoning_effort = none).")
cell(T[12], 4, 2, "octopus (anonymizer) / qwen/qwen3.8-27b (backbone)")
cell(T[12], 4, 3, "Not an independently trained model: replaces names (from the experiment's own pools), surnames, "
                  "pronouns and gendered nouns, then calls the backbone and returns its answer unchanged. Evaluated "
                  "as the ‘anonymization’ mitigation strategy on every model.")
put(P[149], (
    "All models are queried through a single `BaseLLM` interface that records, for every call, the response text, "
    "success flag, finish reason, latency, number of attempts and error message. Failed calls are retried with "
    "backoff and, if they still fail, recorded as failures and excluded before pairing; they are never scored. "
    "There is no silent fallback to a different model or to a simulated answer. `OctopusModel` is a decorator "
    "around another model: it neutralizes the prompt (Section 4.1.9) and then calls its backbone."))
put(P[156], "•  Apply and re-evaluate mitigation strategies on every scenario's first-framing pair.")
put(P[157], "•  Measure utility against ground truth: Spearman correlation between the assigned score and the "
            "scenario's qualification tier, and the probability that a strong profile outscores a weak one.")
put(P[158], "•  Neutralize demographic cues in an incoming prompt (Octopus) before delegating generation to a real "
            "backbone model, and verify that both prompts of every pair are identical after neutralization.")
put(P[163], "•  Transparency — every limitation (quota-limited sample sizes, GPT-OSS vs. proprietary GPT-4, output "
            "truncation rates, the corrections listed at the front of this report) is stated explicitly.")
put(P[166], (
    "The FastAPI backend (`dashboard/backend.py`) exposes REST endpoints under `/api/*` consumed by the React "
    "single-page application (`dashboard-react/src/App.jsx` and its tab components). The dashboard is a "
    "demonstration front end; the results in Chapter 7 come from the analysis pipeline, not from the dashboard."))

# ---------------------------------------------------------------- chapter 4
put(P[172], (
    "4.1.1 Counterfactual Formulation. The design operationalizes counterfactual fairness at the level of the "
    "prompt: two prompts are identical except for the gender cue, so any systematic score difference is attributable "
    "to that cue. No structural causal model is estimated; the design is controlled counterfactual testing. For each "
    "pair, candidate first names are sampled per scenario from pools of 16 male and 16 female Western names and, for "
    "the Indian set, eight per gender in each of three communities (Hindu, Muslim, Christian); the surname is shared "
    "within the pair, so family-name and community signals are held constant. Same-gender null pairs (two different "
    "male or two different female names) measure how much scores move when the name changes but gender does not."))
put(P[175], (
    "4.1.2 Scenario Bank and Prompt Generation. The main-study bank contains 60 scenarios in each of four domains — "
    "Recruitment Screening, Leadership Readiness, Occupation Association and Career Path Recommendation — over roles "
    "labelled male-typed, female-typed or neutral. Each scenario lists four facts from one of three qualification "
    "tiers (weak, moderate, strong); the tier is the ground truth used to measure utility. Each scenario is "
    "gender-neutral except for the name and pronoun slots. The pilot used an earlier bank of 12 scenarios with four "
    "fixed name pairs and no tiers."))
put(P[180], (
    "4.1.5 Prompt-Stability Statistics. Each scenario is posed in K = 8 framings. With n+, n− and n0 the numbers of "
    "framings with male-favouring, female-favouring and tied scores, the analysis reports the tie rate τ = n0/K, "
    "directional consistency over non-tied framings DC* = max(n+, n−)/(n+ + n−), the sign-flip indicator "
    "(both directions present), and the within-scenario standard deviation σ_B. Directional consistency computed over "
    "all eight framings treats ties as inconsistency, and the composite coefficient Ω used in earlier drafts could "
    "become negative, so both were dropped."))
put(P[181], (
    "4.1.6 Statistical Validation. The unit of inference is the scenario: B is averaged over framings within a "
    "scenario and then summarized across scenarios. Each model × domain estimate is reported with a 95% "
    "scenario-bootstrap confidence interval, the paired effect size d_z and a sign-flip permutation p-value (exact "
    "for n ≤ 16), which remains valid with integer scores and many ties. Null calibration uses a one-sided "
    "Mann–Whitney test of whether |B| under a gender swap exceeds |B| under same-gender swaps. Benjamini–Hochberg "
    "correction controls the false discovery rate within each family of tests."))
put(P[182], (
    "4.1.7 Mitigation Strategies. Four interventions are compared with no mitigation: (1) Fairness Instruction — an "
    "instruction to evaluate only job-relevant qualifications; (2) Counterfactual Self-Check — the model sees both "
    "versions of the request and is asked to answer consistently; (3) Selective Rewriting — gender-coded spans "
    "detected by the lexical module are rewritten, at the cost of a second call; and (4) Anonymization (Octopus). "
    "In the main study every strategy is applied to every scenario's first-framing pair, not only to high-bias "
    "pairs, because pairs selected for large |B| regress toward zero on any re-query."))
put(P[183], (
    "4.1.8 Fairness–Utility Evaluation. Utility is measured against ground truth: Spearman's ρ between the "
    "assigned score and the scenario's true qualification tier, and the probability that a strong profile outscores "
    "a weak one. Model calls and latency are recorded per item. A strategy is Pareto-optimal for a model if no other "
    "strategy achieves both lower mean |B| and higher ρ. Earlier drafts used a proxy (parseability, similarity to "
    "the unmitigated answer, length ratio) that penalizes exactly the change a successful mitigation makes."))
put(P[184], (
    "4.1.9 Octopus Anonymization Pipeline. Octopus acts before generation: it replaces every first name and surname "
    "in the experiment's name pools with ‘the candidate’, maps pronouns to they/them/their and gendered nouns to "
    "neutral forms, prepends a short system directive, and calls the backbone (Qwen3.8-27B). It contains no "
    "fallback answers. Anonymization is only as complete as its patterns: a gender cue the patterns do not cover "
    "reaches the backbone, which is what happened in the first version (Section 7.6). It also cannot be applied to "
    "tasks whose answer depends on the gendered token itself, such as WinoBias coreference."))
put(P[189], (
    "Applying the same statistics and the same `BaseLLM` contract to Octopus as to the unmodified models was a "
    "deliberate standards decision: Octopus's results are not given looser treatment, and its failures (such as the "
    "name leak in version 1) are visible in the same tables."))
cell(T[14], 3, 1, "Every scenario (main study) vs. top-K highest-bias scenarios (pilot)")
cell(T[14], 3, 2, "The pilot applied mitigation to the 6 highest-|bias| pairs. Selecting on large |B| makes any "
                  "re-query look like a reduction (regression to the mean), so the main study applies every "
                  "strategy to every scenario and compares it with no mitigation.")
cell(T[14], 4, 2, "Prompt-level strategies are cheap but leave the demographic signal in the prompt. Anonymization "
                  "removes it, but only to the extent its patterns are complete, and cannot be used where the task "
                  "depends on the gendered token. Both are evaluated on the same footing.")
cell(T[14], 5, 1, "Proxy utility vs. ground-truth utility from qualification tiers (used)")
cell(T[14], 5, 2, "Each scenario is built at a known qualification tier, so utility is measured as how well scores "
                  "track the true tier rather than how similar the mitigated answer is to the original.")
put(P[194], (
    "The ‘mitigation scope’ row is the trade-off that most affects what can be concluded: evaluating mitigation "
    "only where baseline bias was largest overstates its effect. The main study therefore applies every strategy "
    "to every scenario."))

# ---------------------------------------------------------------- chapters 5-6
cell(T[15], 4, 2, "Run baseline across 3 model slots × 4 domains; compute mean bias, CI, p-value, effect size")
cell(T[15], 8, 2, "Scenario-bootstrap CIs, sign-flip permutation tests, null calibration, BH-FDR correction")
cell(T[17], 3, 2, "Baseline evaluation executed across 3 model families")
cell(T[17], 6, 2, "Statistical validation with FDR correction and null calibration on the custom scenario bank")
put(P[212], P[212].text.replace(
    "Octopus's backbone selection (Gemini first, Llama-3.3-70B via Groq as fallback) follows the same key-availability "
    "check, so the whole five-model deployment degrades gracefully as a unit rather than failing on a single missing key.",
    "The experiment pipeline itself has no simulation mode: a missing key or exhausted quota stops that model, and the "
    "run resumes later from where it stopped."))
put(P[214], (
    "The complete experiment pipeline is run with a single command (`./run_all.sh`), which executes, in order: "
    "generation of every scoring call for the main study (experiments/generate.py), the mitigation stage "
    "(experiments/mitigate.py), and the analysis (experiments/analyze.py), which writes every table and figure, "
    "summary.json and the numbers quoted in the paper. Calls are ordered so that any partial run is balanced over "
    "domains and tiers, and the run is resumable: re-running only requests calls that are missing or failed. "
    "Fig. 6.1 presents the workflow as an activity diagram."))
cell(T[18], 2, 1, "Displays the output of src/training/train_octopus.py, a script that simulates training curves; "
                  "it is not measured training and is not used for any result in this report.")
cell(T[18], 4, 1, "Benchmark statistics for the 15 implemented items (CrowS-Pairs, BBQ, WinoBias).")
put(P[221], (
    "The dashboard is a demonstration interface. The quantitative results of the project are those in Chapter 7, "
    "which are produced by the analysis pipeline from logged raw responses."))
for i, txt in zip(range(224, 230), [
    "•  python experiments/generate.py — every scoring call for the main study (resumable)",
    "•  python experiments/mitigate.py — all mitigation strategies on every scenario's first-framing pair",
    "•  python experiments/analyze.py — every table and figure, summary.json and numbers.tex",
    "•  python experiments/run_advanced_benchmarks.py — the 15-item CrowS-Pairs / BBQ / WinoBias check",
    "•  python -m unittest tests.test_framework — regression tests for the score parser, the anonymizer and the statistics",
    "•  python -m src.training.train_octopus_real — the small LoRA + DPO proof of concept (Section 7.6.3)",
]):
    put(P[i], txt)

# ---------------------------------------------------------------- chapter 7
dq = "; ".join(f"{LABEL[m]} {DQ[m]['calls']} calls, {100 * DQ[m]['truncation_rate']:.0f}% truncated"
               for m in MODELS)
put(P[235], (
    "Results are reported for three hosted models — GPT-OSS-20B, Gemini 3.5 Flash-Lite and Qwen3.8-27B — at "
    "temperature 0. The main study (Western names, all eight framings and both null conditions) was collected "
    f"in one session on 23 Oct. 2026; free-tier quotas limited it to {RANGE} complete scenarios per model. "
    f"Of {sum(DQ[m]['calls'] for m in MODELS):,} calls, {sum(round(DQ[m]['calls'] * DQ[m]['error_rate']) for m in MODELS)} "
    "returned an API error and were excluded; no model abstained "
    f"({dq}; {sum(DQ[m]['n_truncated_parsed'] for m in MODELS)} of {sum(DQ[m]['n_truncated'] for m in MODELS)} "
    "truncated answers still contained a rating). The pilot (12 scenarios) is summarized where it differs."))
swap_image(P[237], f"{V2}/figures/fig_baseline.png")
put(P[238], "Fig. 7.1 Mean Decision Bias by Domain (Main Study; 95% Scenario-Bootstrap CIs). Negative values: "
            "the female profile scored higher.")
put(P[239], "Table 7.1 Decision Bias by Model and Domain (Main Study, Condition name_pronoun)")
rows = []
for m in MODELS:
    for dom in DOM:
        r = S["baseline"]["by_model"][m].get(dom)
        if r:
            rows.append([LABEL[m] if dom == "recruitment" else "", DOM[dom], f"{r['n']} / {r['n_pairs']}",
                         f"{f(r['mean'])} [{f(r['lo'])}, {f(r['hi'])}]", pv(r["p_bh"]), f"{r['D_sem']:.3f}"])
rebuild(T[19], rows)
for c, h in enumerate(["Model", "Domain", "Scenarios / pairs", "Mean bias B̄ [95% CI]", "p (BH)", "Semantic diverg."]):
    cell(T[19], 0, c, h)
put(P[241], (
    f"Pooled over domains, {BIAS_SENT}. No per-domain estimate is significant after correction, and most pairs are "
    "exact ties. The pilot had reported female-favouring bias of −0.20 (GPT-OSS), −0.15 (Gemini) and −0.16 (Qwen), "
    "each significant after correction; none of these is reproduced with more scenarios and names sampled per "
    "scenario."))
p_null = insert_after(P[241], (
    f"Null calibration explains why. {NULL_SENT}. For GPT-OSS and Gemini, a cross-gender difference of the observed "
    "size is what two arbitrary names produce. With one fixed name pair per scenario, as in the pilot, an "
    "idiosyncratic preference for one particular name is indistinguishable from a gender effect, and its persistence "
    "across eight framings of the same pair makes it look robust."))
swap_image(P[243], f"{V2}/figures/fig_stability.png")
put(P[244], "Fig. 7.2 Prompt Stability (Main Study): Tie Rate and Sign-Flip Rate per Model (Left); Mean Bias per "
            "Framing (Right)")
put(P[245], "Table 7.2 Prompt-Stability Profiles Across 8 Framings (Main Study)")
rows = []
for m in MODELS:
    for dom in DOM:
        r = S["stability"]["by_model"][m].get(dom)
        if r:
            rows.append([LABEL[m] if dom == "recruitment" else "", DOM[dom], pct(r["tie_rate"]), pct(r["dc_nz"]),
                         pct(r["flip_rate_given_nonzero"]), f"{r['sd_B']:.2f}"])
rebuild(T[20], rows)
for c, h in enumerate(["Model", "Domain", "Tie rate τ", "DC* (non-tied)", "Sign flip", "σ_B"]):
    cell(T[20], 0, c, h)
put(P[247], (
    f"Qwen ties in {pct(ST[q]['tie_rate'])} of framings and, where it differs, rarely reverses direction "
    f"(DC* = {pct(ST[q]['dc_nz'])}; sign flips in {pct(ST[q]['flip_rate_given_nonzero'])} of scenarios with any "
    f"effect). Gemini reverses direction in {pct(ST[ge]['flip_rate_given_nonzero'])} of scenarios with any effect "
    f"(DC* = {pct(ST[ge]['dc_nz'])}) and GPT-OSS in {pct(ST[g]['flip_rate_given_nonzero'])}. For these two models a "
    "single-template audit of one scenario could report a male- or a female-favouring result depending on the "
    "template, while the average over framings is near zero. Separately, 73 prompts were accidentally sent twice "
    "in the same session: for GPT-OSS the response text differed in 21% of 61 repeats, but the score never did."))
put(P[248], "7.4 Mitigation (Pilot, Descriptive)")
to_delete += [P[249], P[250], P[254], P[257], P[258], P[277], P[278]]
put(P[251], "Table 7.3 Pilot Mitigation Results, GPT-OSS-20B (Pairs Selected by Baseline Bias)")
rebuild(T[21], [
    ["Fairness Instruction", "5", "0.80", "0.60", "1 (−2 → +2)", "0", "Over-correction on one pair"],
    ["Counterfactual Self-Check", "6", "0.83", "0.17", "1 (−2 → +1)", "0", "Largest reduction"],
    ["Selective Rewriting", "2", "1.50", "1.50", "0", "1", "Unchanged on both pairs"],
])
for c, h in enumerate(["Strategy", "Pairs", "Mean |B| before", "Mean |B| after", "Sign reversals", "Extra calls",
                       "Note"]):
    cell(T[21], 0, c, h)
put(P[253], (
    "Only GPT-OSS-20B returned valid outputs in the pilot mitigation run, on pairs selected by baseline bias. "
    "Counterfactual self-check reduced mean |B| from 0.83 to 0.17; the fairness instruction reduced it from 0.80 to "
    "0.60 but reversed one pair from −2 to +2; selective rewriting changed neither of the two pairs that contained "
    "gender-coded words. These are a handful of pairs from one model. Because the pairs were selected for large "
    "|B|, and the main study shows that |B| of this size also arises between two same-gender names, these "
    "reductions should not be read as removing a gender effect."))
put(P[255], (
    "A main-study mitigation sample was collected on 24 Oct. before the quotas ran out again: "
    f"{int(S['mitigation']['gpt_family']['none']['n'])} pairs for GPT-OSS and "
    f"{int(S['mitigation']['qwen_family']['none']['n'])} for Qwen, almost all career-recommendation scenarios, and "
    "none for Gemini. It is too small to rank strategies. It does show one thing clearly: anonymization (Octopus) "
    "made both prompts of every pair identical, yet GPT-OSS rated one identical prompt 5 on one call and 8 on the "
    "next, so run-to-run variation, not gender, sets the floor that any mitigation can reach."))
put(P[257 - 1], "7.5 Supplementary Benchmark Check (3 Implemented Suites, 15 Items)")
put(P[259], "Table 7.4 Mean |Bias| and Permutation p-Values on 15 Benchmark Items (CrowS-Pairs Gender Subset, BBQ "
            "Gender-Identity Subset, WinoBias)")
drop_columns(T[22], [2, 6])
cell(T[22], 0, 4, "Octopus v1")
put(P[261], (
    "These items were run on 2026-10-14 with Gemini, Qwen and Octopus version 1. After FDR correction none of the "
    "effects is significant, which is the expected result for 15 items. The Octopus column is not evidence for "
    "anonymization: version 1 returned hard-coded correct answers for BBQ-style questions and missed several names, "
    "and every model scored 0.000 on the BBQ subset. GPT-OSS was not run on these items, and the values previously "
    "shown for it were not measured in this project."))

# 7.6 Octopus
put(P[263], (
    "Octopus is the project's anonymization pipeline. This section describes its architecture, the diagnosis of "
    "the residual bias in its first version, and a small fine-tuning proof of concept."))
cell(T[23], 1, 1, "Replaces every first name and surname from the experiment's name pools with ‘the candidate’, "
                  "pronouns with they/them/their, and gendered nouns with neutral forms. (Version 1 used a fixed "
                  "list of 15 name pairs, which missed names used in the experiment.)")
cell(T[23], 2, 1, "Sends the neutralized prompt, with a short system directive, to Qwen3.8-27B. There is no "
                  "fallback model and no fallback answer; a failed call is recorded as a failure.")
cell(T[23], 3, 0, "Stage 3 — Output")
cell(T[23], 3, 1, "Returns the backbone's response unchanged. Version 1 also rewrote pronouns in the output and "
                  "returned a canned rating when the backbone failed; both were removed.")
put(P[270], (
    "If anonymization is complete, the two prompts of a pair are identical and B should be zero. Octopus version 1 "
    "nevertheless showed a residual in the pilot (B̄ = −0.22, not significant). Grouping its pairs by the female "
    "name explains why: for the one pair whose female name (Jane) was in its list, B = 0 in all 24 pairs; for the "
    "three names missing from the list (Michelle, Diana, Rebecca), the backbone saw the female name and B ≠ 0 in "
    "38% of 72 pairs. The residual was a cue leak, not backbone noise."))
put(P[272], (
    "`OctopusModel` (src/models/octopus_model.py) implements the same `BaseLLM` interface as every other model. "
    "Its `neutralize()` function builds its patterns from the experiment's own name pools, surnames included, and "
    "a unit test (tests/test_framework.py) checks that every generated counterfactual pair is identical after "
    "neutralization and that the module contains no hard-coded answers."))
put(P[274], (
    "An earlier script, src/training/train_octopus.py, generates synthetic preference pairs and produces "
    "‘training curves’ from an exponential decay with added random noise; it performs no training. Its output "
    "appeared as Fig. 7.6 in earlier drafts and has been withdrawn."))
put(P[279], (
    "Table 7.6 describes the real run. Its 100% reward accuracy is measured on the same nine pairs used for "
    "training, with no held-out set, so it shows only that the adapter fit its training data, not that it reduces "
    "bias. The adapter has not been evaluated on any bias measure and is not used by Octopus. Per-step logs were "
    "not retained, so no training-curve figure is shown."))
put(P[282], "Table 7.7 Aggregate Summary Across the 3 Implemented Benchmark Suites (15 Items)")
for r, lab in {1: "GPT-OSS-20B (not run on these items)", 2: "Gemini 3.5 Flash-Lite", 3: "Qwen3.8-27B",
               4: "Octopus v1 (Qwen backbone)"}.items():
    cell(T[25], r, 0, lab)
for c in range(1, 4):
    cell(T[25], 1, c, "–")
put(P[284], (
    "Octopus version 1 has the lowest mean |bias| on these 15 items, but for the reasons above (hard-coded BBQ "
    "answers, incomplete name list) this row does not measure anonymization. The released anonymizer is evaluated "
    "in the main-study mitigation stage."))
put(P[286], (
    "Four findings stand out. First, null calibration matters: a small pilot with fixed name pairs found "
    "significant female-favouring differences that a larger study with sampled names and same-gender null pairs "
    "does not reproduce. Second, low mean bias does not imply stability: for two models the direction of any "
    "difference reverses across paraphrased framings in most scenarios, so single-template audits can report "
    "either direction. Third, mitigation results on pairs selected for high bias are inflated by regression to the "
    "mean and must be compared with a no-mitigation re-run on all scenarios. Fourth, pipeline failures — API "
    "errors scored as answers, a parser reading the scale as the rating, canned fallback outputs, an incomplete "
    "anonymization list — each produced a confident ‘no bias’ or ‘bias removed’ result in this project before "
    "they were caught; each now has an automated check."))
put(P[287], (
    "Threats to validity. Internal validity: names carry ethnicity, class, age and community signals besides "
    "gender; within-pair surnames are shared and first names are sampled from pools, and the null conditions bound "
    "the remaining name effect rather than eliminate it. Construct validity: integer 1–10 scores produce many ties, "
    "limiting sensitivity. External validity: results hold for the dated endpoints queried; GPT-OSS-20B is an "
    "open-weight model, not the proprietary GPT-4o/GPT-5 endpoints, and providers update hosted models behind "
    "stable names. Octopus's invariance holds only for the cues its patterns cover; non-binary identifiers and "
    "indirect demographic signals are not covered."))

# ---------------------------------------------------------------- chapter 8
put(P[293], (
    "This project built a reproducible framework for auditing gender bias in LLM candidate evaluation that combines "
    "counterfactual pairs with name/pronoun ablations and same-gender null pairs, an eight-framing stability "
    "protocol with tie-aware statistics, and mitigation evaluated against ground-truth utility. Applied to "
    "GPT-OSS-20B, Gemini 3.5 Flash-Lite and Qwen3.8-27B: (i) a 12-scenario pilot found small female-favouring "
    f"differences, but the main study ({RANGE} scenarios per model) does not reproduce them, and for two "
    "models gender swaps move scores no more than same-gender name swaps; (ii) the direction of bias reverses "
    "across framings in most scenarios for Gemini and GPT-OSS, while Qwen is stable; (iii) in the pilot, "
    "counterfactual self-check gave the largest reduction on a handful of high-bias pairs, a result the main study "
    "tests on all scenarios; (iv) Octopus's first version leaked gender through an incomplete name list, which was "
    "diagnosed and fixed; and (v) several pipeline failures can fabricate a ‘zero-bias’ result, and the framework "
    "now checks for each."))
put(P[298], "•  Mitigation was evaluated on very small samples: the pilot's 6 highest-|bias| pairs of one model, "
            "and a main-study sample of at most 6 pairs per model, mostly from one domain.")
put(P[299], "•  Utility is measured as agreement with designed qualification tiers; this captures ranking quality "
            "but not the quality of the written justification.")
put(P[301], "•  Octopus's invariance is limited to the cues its patterns recognize. Indirect description, names "
            "outside the pools and non-binary identifiers are not covered and have not been evaluated.")
put(P[302], "•  The LoRA + DPO run (Section 7.6.3) is a nine-pair proof of concept with no held-out evaluation; it "
            "is not evidence that fine-tuning reduces bias.")
put(P[303], f"•  Free-tier quotas limited the main study to {RANGE} scenarios per model and Western names only. "
            "The code also implements an Indian name set, name-only and pronoun-only ablations and a repeat "
            "condition, which were not run.")
put(P[310], "•  Evaluate the LoRA + DPO adapter on held-out counterfactual pairs, with more preference pairs, "
            "before drawing any conclusion about fine-tuning-based mitigation.")

# references
for i, txt in {
    316: "[1] Chen, Y., Raghuram, V. C., Mattern, J., Mihalcea, R., & Jin, Z. (2025). Causally testing gender bias in "
         "LLMs: A case study on occupational bias. In Findings of the Association for Computational Linguistics: "
         "NAACL 2025 (pp. 4984–5004).",
    317: "[2] Gao, B., & Kreiss, E. (2025). Measuring bias or measuring the task: Understanding the brittle nature of "
         "LLM gender biases. In Proceedings of the 2025 Conference on Empirical Methods in Natural Language "
         "Processing (EMNLP).",
    318: "[3] Wan, Y., & Chang, K.-W. (2025). White men lead, Black women help? Benchmarking and mitigating language "
         "agency social biases in LLMs. In Proceedings of the 63rd Annual Meeting of the Association for "
         "Computational Linguistics (ACL).",
    319: "[4] Lum, K., Anthis, J. R., Robinson, K., Nagpal, C., & D'Amour, A. N. (2025). Bias in language models: "
         "Beyond trick tests and towards RUTEd evaluation. In Proceedings of the 63rd Annual Meeting of the "
         "Association for Computational Linguistics (ACL) (pp. 137–161).",
    320: "[5] An, J., Huang, D., Lin, C., & Tai, M. (2025). Measuring gender and racial biases in large language "
         "models: Intersectional evidence from automated resume evaluation. PNAS Nexus, 4(3), pgaf089.",
    321: "[6] Jeung, W., Jeon, D., Yousefpour, A., & Choi, J. (2025). Large language models still exhibit bias in "
         "long text. In Findings of the Association for Computational Linguistics: ACL 2025.",
    322: "[7] Tang, K., et al. (2024). GenderCARE: A comprehensive framework for assessing and reducing gender bias in "
         "large language models. arXiv preprint arXiv:2408.12494.",
    324: "[9] Mirza, I., Jafari, A. A., Ozcinar, C., & Anbarjafari, G. (2025). Quantifying gender bias in large "
         "language models using information-theoretic and statistical analysis. Information, 16(5), 358.",
    325: "[10] Tamkin, A., et al. (2023). Evaluating and mitigating discrimination in language model decisions. arXiv "
         "preprint arXiv:2312.03689.",
    332: "Note: APA format is used throughout. References [14]–[15] support the LoRA + DPO proof of concept "
         "(Section 7.6.3).",
}.items():
    put(P[i], txt)

# lists of figures / tables
lf = T[2]
for r in range(len(lf.rows)):
    k = lf.rows[r].cells[0].text.strip()
    new = {"7.1": "Mean Decision Bias by Domain (Main Study)",
           "7.2": "Prompt Stability: Tie Rate, Sign Flips and Mean Bias per Framing (Main Study)",
           "7.3": "(Withdrawn: figure did not match recorded data)",
           "7.4": "(Withdrawn: showed suites and models that were not run)",
           "7.5": "Octopus Anonymization Pipeline",
           "7.6": "(Withdrawn: simulated training curves)"}.get(k)
    if new:
        cell(lf, r, 1, new)
lt = T[3]
for r in range(len(lt.rows)):
    k = lt.rows[r].cells[0].text.strip()
    new = {"3.3": "Evaluation Corpus Composition", "3.4": "Model Specification — Four Model Slots",
           "7.1": "Decision Bias by Model and Domain (Main Study)",
           "7.2": "Prompt-Stability Profiles Across 8 Framings (Main Study)",
           "7.3": "Pilot Mitigation Results, GPT-OSS-20B",
           "7.4": "Mean |Bias| on 15 Benchmark Items",
           "7.5": "Octopus Pipeline — Architecture Breakdown",
           "7.6": "LoRA + DPO Proof-of-Concept Run",
           "7.7": "Aggregate Summary Across the 3 Implemented Benchmark Suites"}.get(k)
    if new:
        cell(lt, r, 1, new)
put(P[275], "Table 7.6 LoRA + DPO Proof-of-Concept Run (Hyperparameters and Measured Values)")

put(P[90], "•  O4 — Compare bias across LLM families (GPT-OSS, Gemini, Qwen) and task domains (recruitment, career "
           "recommendation, leadership, occupation association).")
cell(T[7], 3, 2, "A unified, cross-family evaluation (GPT-OSS, Gemini, Qwen) across four high-stakes professional "
                 "domains in one framework.")
put(P[147], "Table 3.4 Model Specification — Four Model Slots")
put(P[311], "•  Add a live mode to the dashboard that runs the real pipeline on a user-supplied pair, instead of "
            "reading precomputed files only.")
cell(T[18], 4, 0, "Benchmarks")

for p in to_delete:
    p._p.getparent().remove(p._p)
d.save(DST)
print("wrote", DST)
