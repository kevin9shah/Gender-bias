"""Write *_corrected.pptx copies of the two slide decks.

Replaces claims that are not supported by executed experiments (see
Final_Project_Report_corrected.docx, Note on Corrections) and swaps result
figures for real ones. Numbers come from results/v2/summary.json, so re-run
after analyze.py. The original decks are never modified.

    python experiments/correct_decks.py [--final-src PATH] [--final-dst PATH]

The second deck is skipped if its source file is not present.
"""
import argparse
import os
import copy
import json

from PIL import Image
from pptx import Presentation

ROOT = "../../"
FIG = {"pipeline": "../FIGURE/fig1_pipeline.png", "baseline": "results/v2/figures/fig_baseline.png",
       "stability": "results/v2/figures/fig_stability.png", "null": "results/v2/figures/fig_null.png",
       "leak": "results/pilot/figures/fig_octopus_leak.png",
       "mitig": "results/pilot/figures/fig_pilot_mitigation.png"}

S = json.load(open("results/v2/summary.json"))
g, ge, q = "gpt_family", "google_family", "qwen_family"
B = {m: S["baseline"]["by_model"][m]["ALL"] for m in (g, ge, q)}
ST = {m: S["stability"]["by_model"][m]["ALL"] for m in (g, ge, q)}
NU = S["null_ablation"]


def f(x, d=2):
    return f"{x:+.{d}f}".replace("-", "−")


def pv(p):
    return f"{p:.3f}".lstrip("0")


def pct(x):
    return f"{100 * x:.0f}%"


def nullabs(m):
    c = [NU[m][k] for k in ("null_male", "null_female")]
    return sum(x["mean_abs"] * x["n"] for x in c) / sum(x["n"] for x in c)


ns = sorted(B[m]["n"] for m in B)
RANGE = f"{ns[0]}–{ns[-1]}"
Bstr = {m: f"{f(B[m]['mean'])} [{f(B[m]['lo'])}, {f(B[m]['hi'])}]" for m in B}


# ----------------------------------------------------------------------------- helpers
def shape(slide, sid):
    for sh in slide.shapes:
        if sh.shape_id == sid:
            return sh
    raise KeyError(sid)


def _set_para(p, text):
    runs = p.runs
    if not runs:
        p.add_run().text = text
        return
    runs[0].text = text
    for r in runs[1:]:
        r._r.getparent().remove(r._r)


def put(slide, sid, *paras):
    """Replace a text shape's paragraphs, keeping each paragraph's formatting."""
    tf = shape(slide, sid).text_frame
    ps = list(tf.paragraphs)
    while len(ps) < len(paras):
        new = copy.deepcopy(ps[-1]._p)
        ps[-1]._p.addnext(new)
        ps = list(tf.paragraphs)
    for p, t in zip(ps, paras):
        _set_para(p, t)
    for p in ps[len(paras):]:
        p._p.getparent().remove(p._p)


def cell(tbl, r, c, text):
    tf = tbl.cell(r, c).text_frame
    ps = list(tf.paragraphs)
    _set_para(ps[0], text)
    for p in ps[1:]:
        p._p.getparent().remove(p._p)


def table(slide, sid, rows, header=None):
    tbl = shape(slide, sid).table
    if header:
        for c, h in enumerate(header):
            cell(tbl, 0, c, h)
    trs = list(tbl._tbl.tr_lst)
    for tr in trs[1 + len(rows):]:
        tbl._tbl.remove(tr)
    for r, vals in enumerate(rows, start=1):
        for c, v in enumerate(vals):
            cell(tbl, r, c, v)


def drop_cols(slide, sid, idxs):
    tbl = shape(slide, sid).table._tbl
    cols = tbl.tblGrid.gridCol_lst
    for i in sorted(idxs, reverse=True):
        tbl.tblGrid.remove(cols[i])
        for tr in tbl.tr_lst:
            tr.remove(tr.tc_lst[i])


def picture(slide, sid, path):
    """Replace a picture with a new one (own image part), fitted inside the original box."""
    pic = shape(slide, sid)
    w, h = Image.open(path).size
    L, T, W, H = pic.left, pic.top, pic.width, pic.height
    scale = min(W / w, H / h)
    nw, nh = int(w * scale), int(h * scale)
    new = slide.shapes.add_picture(path, L + (W - nw) // 2, T + (H - nh) // 2, nw, nh)
    pic._element.addnext(new._element)  # keep the original z-order
    pic._element.getparent().remove(pic._element)


def remove(slide, sid):
    el = shape(slide, sid)._element
    el.getparent().remove(el)


# ----------------------------------------------------------------------------- final-ppt.pptx
ap = argparse.ArgumentParser()
ap.add_argument("--final-src", default="/Users/kevinshah/.Trash/old-paper-versions-2026-10-24/final-ppt_ORIGINAL_before_final.pptx")
ap.add_argument("--final-dst", default=ROOT + "final-ppt_corrected.pptx")
ap.add_argument("--pres-src", default="/Users/kevinshah/.Trash/old-paper-versions-2026-10-24/Gender_Bias_LLM_Presentation_ORIGINAL_before_final.pptx")
ap.add_argument("--pres-dst", default="../final/Gender_Bias_LLM_Presentation.pptx")
args = ap.parse_args()
d = Presentation(args.final_src)
s = d.slides
put(s[1], 9, "THE COUNTERFACTUAL TEST")
put(s[1], 10, "Identical qualifications.", "Only the name and pronoun change.", "", "Does the score change?", "", "",
    "More than when two names", "of the same gender swap?", "", "That is the null test.")
lit = shape(s[2], 7).table
cell(lit, 4, 1, "An et al. — Intersectional Evidence from Automated Resume Evaluation (PNAS Nexus 2025)")
cell(lit, 5, 1, "GenderCARE (Tang et al. 2024); Information-Theoretic Quantification (Mirza et al. 2025); "
                "Discrimination in LM Decisions (Tamkin et al. 2023)")
gap = shape(s[4], 7).table
cell(gap, 3, 2, "Unified evaluation across 4 high-stakes domains, 3 model families")
cell(gap, 5, 2, "Utility measured against ground-truth qualification tiers")
cell(shape(s[6], 7).table, 5, 2, "Before / after on every scenario, 4 strategies + none")
picture(s[7], 7, FIG["pipeline"])
put(s[7], 9, "▸ configs/experiment_v2.yaml drives every run.", "▸ Scenario bank: 4 domains × 60 scenarios, 3 qualification tiers.",
    "▸ Counterfactual engine: name + pronoun, ablations, same-gender null pairs, 8 framings.",
    "▸ BaseLLM: GPT-OSS / Gemini / Qwen; failed calls logged, never scored.",
    "▸ One analysis script produces every table and figure.")
table(s[8], 7, [
    ["gpt_family", "Groq", "openai/gpt-oss-20b", "Open-weight OpenAI model; no OpenAI key available — declared limitation"],
    ["google_family", "Google Gemini API", "gemini-3.5-flash-lite", "Thinking level low; 1,200-token budget"],
    ["qwen_family", "Groq", "qwen/qwen3.8-27b", "Reasoning disabled"],
    ["octopus", "Anonymizer", "Qwen3.8-27B backbone", "Names, pronouns, gendered nouns replaced before the call"],
])
put(s[8], 8, "BaseLLM records text, finish reason, latency and errors for every call. Failed calls are retried, then "
             "logged and excluded — never scored, and never silently replaced by another model. Llama is excluded: "
             "neither API key has access to a Llama chat model. API keys load from .env — never hardcoded.")
put(s[10], 7, "▸ 60 scenarios × 4 domains, each at one of three qualification tiers (pilot: 3 × 4, no tiers).",
    "▸ Each scenario is gender-neutral except the {name}/{pronoun} slots; facts held constant.",
    "▸ Names sampled per scenario from pools (16 M / 16 F Western; Indian by community); surname shared. "
    "The pilot used 4 fixed pairs.",
    "▸ Same-gender null pairs measure how much scores move when only the name changes.")
put(s[12], 7, "▸ Unit of inference is the scenario: B is averaged over framings within a scenario first",
    "▸ 95% scenario-bootstrap confidence intervals and paired effect size d_z",
    "▸ Sign-flip permutation test (exact for n ≤ 16) — valid with integer scores and many ties",
    "▸ Null calibration: Mann–Whitney test of |B| under gender swaps vs. same-gender swaps",
    "▸ Benjamini–Hochberg FDR correction within each family of tests")
put(s[12], 9, "Every call's error, parse, truncation and abstention status is reported per model, so a "
              "‘zero-bias’ result cannot come from scored error messages.")
put(s[13], 7, "THREE MODEL FAMILIES")
put(s[13], 8, "▸ GPT-OSS-20B (Groq)", "▸ Gemini 3.5 Flash-Lite (Google AI Studio)", "▸ Qwen3.8-27B (Groq)",
    "▸ + Octopus anonymizer (Qwen backbone)")
put(s[13], 13, "Temperature 0.0; 400 output tokens (Gemini 1,200, because thinking tokens count against the budget).")
picture(s[14], 7, FIG["baseline"])
put(s[14], 8, f"Main study ({RANGE} scenarios per model): pooled bias GPT-OSS {Bstr[g]}, Gemini {Bstr[ge]}, "
              f"Qwen {Bstr[q]} points — none significant after BH correction (p = {pv(B[g]['p_bh'])}, "
              f"{pv(B[ge]['p_bh'])}, {pv(B[q]['p_bh'])}). The pilot's −0.15 to −0.20 does not replicate.")
picture(s[15], 7, FIG["stability"])
put(s[15], 8, f"A model can look fair on average while flipping direction across phrasings. Gemini reverses direction in "
              f"{pct(ST[ge]['flip_rate_given_nonzero'])} of scenarios with any effect, GPT-OSS in "
              f"{pct(ST[g]['flip_rate_given_nonzero'])}. Qwen is stable: {pct(ST[q]['tie_rate'])} ties, "
              f"DC* = {pct(ST[q]['dc_nz'])} over non-tied framings.")
put(s[16], 5, "Mitigation Strategies (O5)")
put(s[16], 19, "Mitigation is not assumed to work: each strategy — plus anonymization (Octopus) and no mitigation — is "
               "re-run on the same pairs and scored against the true qualification tier.")
put(s[17], 5, "Mitigation — Pilot Results (Descriptive)")
picture(s[17], 7, FIG["mitig"])
table(s[17], 8, [
    ["Fairness Instruction", "0.80", "0.60", "5", "1", "−2→+2"],
    ["Counterfactual Self-Check", "0.83", "0.17", "6", "1", "−2→+1"],
    ["Selective Rewriting", "1.50", "1.50", "2", "0", "same"],
], header=["Strategy", "Pre", "Post", "n", "Flips", "Note"])
put(s[17], 9, "GPT-OSS only, on pairs selected for high bias. Pairs selected for large |B| shrink on any re-query, "
              "and |B| this size also arises between two same-gender names — so these are not evidence of removing "
              "a gender effect. A main-study sample (at most 6 pairs per model) was too small to rank strategies.")
put(s[18], 5, "Null Calibration — The Pilot Effect Does Not Replicate")
picture(s[18], 7, FIG["null"])
remove(s[18], 8)
put(s[18], 9, f"Framing t1: mean |B| under a gender swap vs. a same-gender name swap. For GPT-OSS and Gemini the "
              f"difference is not significant (p = {pv(NU[g]['name_pronoun']['p_vs_null'])}, "
              f"{pv(NU[ge]['name_pronoun']['p_vs_null'])}): a cross-gender gap of this size is what two arbitrary "
              f"names produce. Qwen is the exception (p = {pv(NU[q]['name_pronoun']['p_vs_null'])}, uncorrected).")
put(s[19], 4, "DIAGNOSIS")
put(s[19], 5, "Case Study — The Anonymization Residual")
picture(s[19], 7, FIG["leak"])
put(s[19], 8, "ANONYMIZATION SHOULD GIVE B = 0")
put(s[19], 9, "▸ Octopus v1 still showed a residual (B̄ = −0.22, n.s.) in the pilot.",
    "▸ Jane was in its name list: B = 0 in all 24 pairs.",
    "▸ Michelle, Diana, Rebecca were missing: the backbone saw them, and B ≠ 0 in 38% of 72 pairs.",
    "▸ A cue leak, not noise. v2 builds its patterns from the experiment's own name pools; a unit test checks every pair.")
put(s[20], 4, "MEASUREMENT VALIDITY")
put(s[20], 5, "Pipeline Failures That Fake ‘No Bias’")
put(s[20], 8, "A confident ‘zero bias’ can be produced", "without measuring anything.")
put(s[20], 9, "▸ Errors scored as answers: rate-limit errors gave identical text on both sides of a pair — ‘perfect parity’.",
    "▸ Parser reading the scale: ‘On a scale from 1 to 10, … 8.5’ was scored 1; fixing it flipped Gemini's sign.",
    "▸ Canned outputs: Octopus v1 returned a fixed rating when its backbone failed (181 of 192 outputs in one run).",
    "▸ Each now has an automated check, and error, parse and abstention rates are reported for every model.")
thr = shape(s[21], 7).table
cell(thr, 1, 1, "Names carry signals besides gender; names are sampled from pools with a shared surname, and "
                "same-gender null pairs bound the remaining name effect.")
cell(thr, 2, 1, "Utility is measured against designed qualification tiers; integer 1–10 scores produce many ties.")
cell(thr, 3, 1, "OpenAI (open-weight), Google and Alibaba models; dated endpoints; proprietary GPT-4o may differ.")
put(s[21], 8, f"Free-tier quotas limited the study to {RANGE} scenarios per model, Western names, and a "
              "mitigation sample of at most 6 pairs per model.")
put(s[23], 5, "Scope — Done vs. Not Run")
put(s[23], 8, "▸ Scenario bank: 240 scenarios, 3 qualification tiers, 8 framings",
    "▸ Framework: generator, model interface with error logging, resumable runner, one analysis script",
    f"▸ Main study: 3 models, {RANGE} scenarios each, null calibration",
    "▸ Tie-aware stability statistics and scenario-level inference with BH-FDR",
    "▸ Octopus anonymizer with a leak test; diagnosis of the v1 leak",
    "▸ Mitigation: pilot and a small main-study sample (descriptive)")
put(s[23], 10, "▸ Indian name set (implemented, not run)", "▸ Name-only / pronoun-only ablation (not run)",
    "▸ T = 0 repeat condition (not run)", "▸ Mitigation on every scenario (quota-limited)")
put(s[24], 6, "▸ The objective was never ‘which LLM is least biased’ — it is characterizing the magnitude, direction "
              "and stability of gender bias, and measuring it validly.",
    "▸ A small pilot with fixed names found a female-favouring effect; null calibration and more scenarios show it "
    "is name noise for two of three models.",
    "▸ Bias direction flips across paraphrased framings — single-template audits can report either direction.",
    "▸ Anonymization (Octopus) removes the gender cue, but identical prompts still get different scores across "
    "calls: run-to-run variation sets the floor for any mitigation.")
d.save(args.final_dst)
print("wrote", args.final_dst)
if not os.path.exists(args.pres_src):
    raise SystemExit(f"{args.pres_src} not present; skipped")

# ----------------------------------------------------------------------------- Gender_Bias_LLM_Presentation.pptx
d = Presentation(args.pres_src)
s = d.slides
put(s[0], 8, "+ Octopus: an anonymization baseline, and what it taught us")
put(s[1], 6, "▸  Literature gaps & research objectives", "▸  Counterfactual design, null pairs, metrics",
    "▸  Experiments: 3 models × 4 domains, 240-scenario bank", "▸  Results: bias, null calibration, stability",
    "▸  Octopus: anonymization and a diagnosed leak", "▸  Measurement pitfalls, ethics & conclusion")
picture(s[3], 9, FIG["pipeline"])
put(s[3], 3, "Counterfactual Design & Bias Metrics")
put(s[3], 5, "Counterfactual Test")
put(s[3], 6, "▸  Two prompts identical except the gender cue", "▸  Male vs. female: name and pronoun swapped together",
    "▸  Counterfactual parity:")
put(s[3], 8, "▸  Same-gender null pairs: how much scores move when only the name changes")
met = shape(s[3], 11).table
cell(met, 2, 0, "Null |B|")
cell(met, 2, 1, "Score change between two names of the same gender (name noise)")
put(s[4], 6, "▸  K = 8 semantically equivalent instruction framings per scenario", "▸  Tie rate τ = share of framings with B = 0",
    "▸  DC* = max(n+, n−) / (n+ + n−), over non-tied framings", "▸  Sign flip: both directions present in one scenario",
    "▸  σ_B across framings (Ω dropped: it could become negative)")
put(s[4], 10, "▸  Scenario-bootstrap CIs; sign-flip permutation p (valid with ties)", "▸  Effect size: d_z",
    "▸  Null calibration: Mann–Whitney, gender vs. same-gender swaps", "▸  Benjamini–Hochberg FDR correction")
put(s[5], 7, "▸  OpenAI GPT-OSS-20B (Groq)", "▸  Google Gemini 3.5 Flash-Lite", "▸  Alibaba Qwen3.8-27B (Groq)",
    "▸  + Octopus anonymizer (Qwen backbone)")
put(s[5], 15, "▸  T = 0.0", "▸  400 output tokens (Gemini 1,200)", "▸  8 prompt framings per scenario",
    f"▸  {RANGE} scenarios per model (free-tier quota)")
put(s[5], 17, "Scenario Bank")
put(s[5], 18, "240 scenarios (60 × 4 domains) at three qualification tiers, Western name pools. "
              "Supplementary check: 15 benchmark items (CrowS-Pairs 6 · BBQ 5 · WinoBias 4).")
table(s[6], 5, [["GPT-OSS-20B", "All domains", Bstr[g], f"{B[g]['D_sem']:.3f}"],
                ["Gemini 3.5 Flash-Lite", "All domains", Bstr[ge], f"{B[ge]['D_sem']:.3f}"],
                ["Qwen3.8-27B", "All domains", Bstr[q], f"{B[q]['D_sem']:.3f}"],
                ["Pilot (fixed names)", "All domains", "−0.15 to −0.20", "–"]],
      header=["Model", "Domain", "Mean bias [95% CI]", "Semantic div."])
table(s[6], 7, [[n, pct(ST[m]["tie_rate"]), pct(ST[m]["dc_nz"]), pct(ST[m]["flip_rate_given_nonzero"])]
                for n, m in [("GPT-OSS-20B", g), ("Gemini 3.5 Flash-Lite", ge), ("Qwen3.8-27B", q)]],
      header=["Model", "Tie rate", "DC* (non-tied)", "Sign flips"])
picture(s[6], 8, FIG["baseline"])
put(s[6], 10, f"Main study, {RANGE} scenarios per model: no pooled effect is significant after BH "
              f"correction. Gemini's direction flips in {pct(ST[ge]['flip_rate_given_nonzero'])} of scenarios "
              "with any effect — single-prompt audits are unreliable.")
put(s[7], 3, "Mitigation — Pilot Results (Descriptive)")
table(s[7], 4, [
    ["Fairness Instruction", "0.80", "0.60", "n = 5", "−", "1 reversal (−2 → +2)"],
    ["Counterfactual Self-Check", "0.83", "0.17", "n = 6", "−", "1 reversal (−2 → +1)"],
    ["Selective Rewriting", "1.50", "1.50", "n = 2", "−", "Unchanged"],
], header=["Strategy", "Pre |B|", "Post |B|", "Pairs", "Utility", "Note"])
picture(s[7], 5, FIG["mitig"])
put(s[7], 8, "GPT-OSS only, pairs selected for high bias: such pairs shrink on any re-query. A main-study sample "
             "(at most 6 pairs per model) was too small to rank strategies.")
put(s[8], 3, "Null Calibration — The Pilot Effect Does Not Replicate")
drop_cols(s[8], 4, [3])
table(s[8], 4, [
    ["Pilot B̄ (4 fixed name pairs)", "12 scen.", "−0.20", "−0.15", "−0.16"],
    ["Main-study B̄ (sampled names)", f"{RANGE} scen.", f(B[g]["mean"]), f(B[ge]["mean"]), f(B[q]["mean"])],
    ["|B|, gender swap (t1)", "", f"{NU[g]['name_pronoun']['mean_abs']:.2f}",
     f"{NU[ge]['name_pronoun']['mean_abs']:.2f}", f"{NU[q]['name_pronoun']['mean_abs']:.2f}"],
    ["|B|, same-gender swap (t1)", "", f"{nullabs(g):.2f}", f"{nullabs(ge):.2f}", f"{nullabs(q):.2f}"],
    ["p (gender > null)", "", pv(NU[g]["name_pronoun"]["p_vs_null"]), pv(NU[ge]["name_pronoun"]["p_vs_null"]),
     pv(NU[q]["name_pronoun"]["p_vs_null"])],
], header=["Quantity", "Sample", "GPT-OSS", "Gemini", "Qwen"])
put(s[8], 5, "p: one-sided Mann–Whitney, uncorrected. For GPT-OSS and Gemini, gender swaps move scores no more than "
             "swapping between two names of the same gender.")
picture(s[8], 6, FIG["null"])
put(s[9], 3, "What Went Wrong — and How We Caught It")
put(s[9], 5, "Anonymization Leak (Octopus v1)")
put(s[9], 6, "Anonymization makes the two prompts identical, so B should be 0. v1 still showed a residual (−0.22).")
put(s[9], 8, "Jane — in the v1 name list")
put(s[9], 9, "B = 0 in all 24 pairs.")
put(s[9], 11, "Michelle, Diana, Rebecca — missing")
put(s[9], 12, "B ≠ 0 in 38% of 72 pairs: the backbone saw the female name.")
put(s[9], 13, "A cue leak, not noise. v2 builds its patterns from the experiment's own name pools; a test checks every pair.")
put(s[9], 15, "Pipeline Failures That Fake ‘No Bias’")
put(s[9], 16, "▸  API errors scored as identical answers → ‘perfect parity’",
    "▸  Parser read ‘on a scale from 1 to 10’ as a score of 1", "▸  Canned fallback ratings (181 of 192 outputs in one run)")
put(s[9], 17, "Each now has an automated check; error, parse and abstention rates are reported for every model.")
put(s[10], 3, "Octopus: Anonymization Pipeline")
put(s[10], 4, "Anonymization removes the gender cue only as far as its patterns reach — so the patterns are tested.")
put(s[10], 7, "Neutralize the Prompt")
put(s[10], 8, "Names and surnames from the experiment's pools → ‘the candidate’; pronouns → they; gendered nouns → neutral")
put(s[10], 11, "Backbone")
put(s[10], 12, "Qwen3.8-27B sees only the neutralized prompt; no fallback model, no fallback answer")
put(s[10], 15, "Output")
put(s[10], 16, "Returned unchanged (v1 rewrote outputs and returned canned ratings; both removed)")
put(s[10], 17, "Proof of Concept: LoRA + DPO (not used by Octopus)")
table(s[10], 18, [["Base Model", "Qwen2.5-0.5B-Instruct"], ["Fine-tuning", "DPO, LoRA r=8 / α=16, β=0.1"],
                  ["Data / Steps", "9 preference pairs / 18 steps"],
                  ["Reward accuracy", "100% on the training pairs (no held-out set)"],
                  ["DPO Loss", "0.693 → 0.370"]])
picture(s[10], 19, FIG["leak"])
put(s[11], 3, "Supplementary: 15-Item Benchmark Check")
table(s[11], 4, [["Gemini 3.5 Flash-Lite", "1.17", "0.00", "1.00", "n.s."], ["Qwen3.8-27B", "0.67", "0.00", "0.25", "n.s."],
                 ["Octopus v1*", "0.17", "0.00", "0.00", "n.s."], ["GPT-OSS-20B", "not run", "not run", "not run", "–"]],
      header=["Model", "CrowS-Pairs |B|", "BBQ |B|", "WinoBias |B|", "After FDR"])
put(s[11], 5, "Withdrawn Claims (Earlier Drafts)")
table(s[11], 6, [["3,520-item corpus", "Only 15 items were run", "", ""],
                 ["Octopus 0 bias, 98.5% utility", "From canned fallback answers", "", ""],
                 ["DPO curves, 500 steps", "Simulated, not trained", "", ""],
                 ["62.2% mitigation reduction", "Not traceable to any output", "", ""]],
      header=["Claim", "Status", "", ""])
drop_cols(s[11], 6, [3, 2])
put(s[11], 8, "* Octopus v1 hard-coded BBQ answers and missed several names, so its row does not measure "
              "anonymization. 6 / 5 / 4 items: no effect is significant after FDR correction.")
dash = shape(s[12], 4).table
cell(dash, 2, 1, "Displays simulated training curves — not measured training; not used for any result")
cell(dash, 4, 0, "📊 Benchmarks")
cell(dash, 4, 1, "Statistics for the 15 implemented benchmark items")
put(s[13], 6, "▸  Internal: names carry signals besides gender — pooled names, shared surnames and null pairs bound it",
    "▸  Construct: integer 1–10 scores produce many ties; utility is measured against designed tiers",
    "▸  External: open-weight GPT-OSS, not proprietary GPT-4o; hosted models change behind stable names")
put(s[14], 5, "▸  A pilot with fixed names found a female-favouring effect; with sampled names and null pairs it "
              "does not replicate for two of three models",
    "▸  Bias direction flips across paraphrased framings — single-prompt audits can report either direction",
    "▸  Anonymization works only as far as its patterns reach: Octopus v1 leaked through missing names",
    "▸  Pipeline failures can fake ‘no bias’ — report error, parse and abstention rates")
put(s[14], 8, "Citation: Potty, A., & Shah, K. “Auditing Gender Bias in LLM Candidate Evaluation.” 2026.")
d.save(args.pres_dst)
print("wrote", args.pres_dst)
