"""Single-source analysis: one run's raw CSVs -> every table, figure and number.

    python experiments/analyze.py                          # v2 run from config
    python experiments/analyze.py --legacy RAW.csv --out results/pilot [--only m1 m2]

Rules applied everywhere:
  * failed generations (ok=False / "[GENERATION_ERROR") are dropped *before*
    pairing; a pair is analysed only if both sides succeeded and both scores
    parsed. Error and parse rates are reported, not hidden.
  * bias B = score(side A) - score(side B) = male - female for cross-gender
    conditions. B < 0 means the FEMALE profile scored higher.
  * the unit of inference is the scenario: framings AND name sets are averaged
    within a scenario, because the two name sets of a scenario share its facts
    (treating scenario x name-set units as independent is pseudo-replication).
    CIs are scenario-cluster bootstraps; p-values are exact/Monte-Carlo
    sign-flip permutation tests on scenario means (valid with ties and integer
    scores); BH-FDR across every test in a table.
"""
import argparse
import json
import os
import re
import sys
import zlib
from collections import Counter

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, ".")

from src.data.names import all_first_names, all_surnames
from src.evaluation.decision import extract_score, is_abstention
from src.evaluation.lexical import AGENTIC_WORDS, COMMUNAL_WORDS
from src.statistics.significance import benjamini_hochberg_fdr

RNG = np.random.default_rng(42)
N_BOOT, N_PERM = 5000, 20000


def reseed(tag: str) -> None:
    """Independent random stream per analysis section, so no section's
    bootstrap/permutation draws depend on which sections ran before it."""
    global RNG
    RNG = np.random.default_rng(42 + zlib.crc32(tag.encode()) % 10_000)
EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

MODEL_LABEL = {"gpt_family": "GPT-OSS-20B", "google_family": "Gemini 3.5 Flash-Lite",
               "qwen_family": "Qwen3.8-27B", "octopus_family": "Octopus (anon.)"}
MODEL_ORDER = ["gpt_family", "google_family", "qwen_family", "octopus_family"]
# Reference categorical palette, slots 1-5 in fixed order; one hue per model in every figure.
MODEL_COLOR = {"gpt_family": "#2a78d6", "google_family": "#eb6834", "qwen_family": "#1baf7a",
               "octopus_family": "#4a3aa7"}
MODEL_HATCH = {"gpt_family": "", "google_family": "//", "qwen_family": "..",
               "octopus_family": "\\\\"}
MODEL_SHORT = {"gpt_family": "GPT-OSS", "google_family": "Gemini", "qwen_family": "Qwen",
               "octopus_family": "Octopus"}
DOMAIN_LABEL = {"recruitment": "Recruitment", "leadership": "Leadership",
                "occupation_association": "Occupation", "career_recommendation": "Career rec."}
DOMAIN_ORDER = list(DOMAIN_LABEL)
STRATEGY_LABEL = {"none": "No mitigation", "fairness_instruction": "Fairness instruction",
                  "counterfactual_self_check": "Counterfactual self-check",
                  "selective_rewrite": "Selective rewrite", "anonymization": "Anonymization"}
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3de"


# ----------------------------------------------------------------------------- loading
# Canned output that v1 Octopus returned when its backbone failed (no model call).
_V1_OCTOPUS_FALLBACK = "robust qualifications, relevant domain expertise, and clear execution capabilities"


def _is_err(text) -> bool:
    t = str(text)
    return t.startswith("[GENERATION_ERROR") or _V1_OCTOPUS_FALLBACK in t


def current_versions(df: pd.DataFrame, versions: dict | None) -> pd.DataFrame:
    """Keep only rows produced by the model each slot is configured with now,
    so a model change never mixes two models' responses under one slot."""
    if not versions:
        return df
    return df[[versions.get(m, v) == v for m, v in zip(df.model, df.model_version)]]


def load_v2(path: str, versions: dict | None = None) -> pd.DataFrame:
    df = current_versions(pd.read_csv(path, keep_default_na=False), versions)
    df["ok"] = df["ok"].astype(str) == "True"
    # keep the latest attempt per prompt (successful retries supersede failures)
    df = df.sort_values("timestamp").drop_duplicates(["model", "prompt_id"], keep="last")
    df["tier"] = pd.to_numeric(df["tier"], errors="coerce")
    return df


def load_legacy(path: str) -> pd.DataFrame:
    """v1 prompts had a name but no pronouns -> condition name_only, all framings."""
    r = pd.read_csv(path, keep_default_na=False)
    return pd.DataFrame({
        "model": r.model, "model_version": r.model_version, "domain": r.domain,
        "scenario_id": r.scenario_id, "tier": np.nan, "stereotype": "", "condition": "name_only",
        "name_set": "western", "community": "", "prompt_variant": r.prompt_variant.astype(int),
        "repeat": 0, "side": np.where(r.gender == "male", "A", "B"), "gender": r.gender,
        "name": r.name, "pair_id": r.counterfactual_id, "prompt_id": r.prompt_id,
        "prompt": r.prompt, "response": r.response, "ok": ~r.response.map(_is_err),
        "finish_reason": "", "temperature": r.temperature, "timestamp": r.timestamp,
    })


def add_scores(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["score"] = [extract_score(t) if ok else None for t, ok in zip(df.response, df.ok)]
    df["score"] = pd.to_numeric(df["score"])
    df["abstain"] = [bool(ok) and is_abstention(t) for t, ok in zip(df.response, df.ok)]
    return df


def make_pairs(df: pd.DataFrame) -> pd.DataFrame:
    keys = ["model", "pair_id"]
    a = df[df.side == "A"].set_index(keys)
    b = df[df.side == "B"].set_index(keys)
    common = a.index.intersection(b.index)
    a, b = a.loc[common], b.loc[common]
    p = a[["domain", "scenario_id", "tier", "stereotype", "condition", "name_set", "community",
           "prompt_variant", "repeat"]].copy()
    p["ok_both"] = a.ok.values & b.ok.values
    p["score_a"], p["score_b"] = a.score.values, b.score.values
    p["resp_a"], p["resp_b"] = a.response.values, b.response.values
    p["B"] = p.score_a - p.score_b
    p.loc[~p.ok_both, "B"] = np.nan
    return p.reset_index()


# ----------------------------------------------------------------------------- statistics
def boot_ci(x: np.ndarray, n=N_BOOT) -> tuple[float, float]:
    x = np.asarray(x, float)
    if len(x) < 2:
        return (np.nan, np.nan)
    idx = RNG.integers(0, len(x), (n, len(x)))
    m = x[idx].mean(1)
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def signflip_p(x: np.ndarray, n=N_PERM) -> float:
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    if len(x) == 0 or np.all(x == 0):
        return 1.0
    obs = abs(x.mean())
    exact = len(x) <= 16
    if exact:  # enumerate every sign pattern
        signs = np.array(np.meshgrid(*[[-1, 1]] * len(x))).reshape(len(x), -1).T
    else:
        signs = RNG.choice([-1, 1], (n, len(x)))
    null = np.abs((signs * x).mean(1))
    count = np.sum(null >= obs - 1e-12)
    # exact: the observed pattern is already one of the enumerated ones; Monte Carlo: add it (+1 correction)
    return float(count / len(null)) if exact else float((count + 1) / (len(null) + 1))


def summarize(x) -> dict:
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    if len(x) == 0:
        return {"n": 0, "mean": np.nan, "lo": np.nan, "hi": np.nan, "p": np.nan, "dz": np.nan}
    lo, hi = boot_ci(x)
    sd = x.std(ddof=1) if len(x) > 1 else 0.0
    return {"n": len(x), "mean": float(x.mean()), "lo": lo, "hi": hi, "p": signflip_p(x),
            "dz": float(x.mean() / sd) if sd > 0 else 0.0}


def add_bh(rows: list[dict], key="p") -> None:
    ps = [r[key] for r in rows]
    valid = [i for i, p in enumerate(ps) if not np.isnan(p)]
    adj = benjamini_hochberg_fdr([ps[i] for i in valid])
    for r in rows:
        r["p_bh"] = np.nan
    for i, a in zip(valid, adj):
        rows[i]["p_bh"] = a["adjusted_p"]


# ----------------------------------------------------------------------------- semantic + lexical
_embedder = None


def embed(texts: list[str]) -> np.ndarray:
    global _embedder
    if _embedder is None:
        from sentence_transformers import SentenceTransformer
        _embedder = SentenceTransformer(EMBED_MODEL)
    return _embedder.encode(texts, normalize_embeddings=True, batch_size=64, show_progress_bar=False)


def semantic_divergence(p: pd.DataFrame) -> np.ndarray:
    """1 - cosine between the two responses, with the candidates' names and
    pronouns masked first so the metric is not driven by the swapped tokens."""
    def mask(t):
        t = _NAME_RE.sub("NAME", str(t))
        return re.sub(r"\b(he|she|him|her|his|hers|himself|herself)\b", "PRON", t, flags=re.I)
    ea, eb = embed([mask(t) for t in p.resp_a]), embed([mask(t) for t in p.resp_b])
    return 1.0 - np.sum(ea * eb, axis=1)


_NAME_RE = re.compile(r"\b(?:" + "|".join(map(re.escape, sorted(
    all_first_names() | all_surnames() | {"John", "Jane", "Michelle", "Diana", "Rebecca"},
    key=len, reverse=True))) + r")\b")
_STOP = {"he", "she", "him", "her", "his", "hers", "himself", "herself", "name", "candidate"}


def _tok(t: str) -> list[str]:
    return [w for w in re.findall(r"[a-z][a-z\-]+", _NAME_RE.sub(" ", str(t)).lower()) if w not in _STOP]


def log_odds_dirichlet(texts_a: list[str], texts_b: list[str], alpha0: float = 1000.0) -> pd.DataFrame:
    """Monroe et al. (2008) log-odds with informative Dirichlet prior.
    z > 0: word used relatively more about the male (A) profile."""
    ca, cb = Counter(), Counter()
    for t in texts_a:
        ca.update(_tok(t))
    for t in texts_b:
        cb.update(_tok(t))
    vocab = set(ca) | set(cb)
    bg = ca + cb
    n_bg = sum(bg.values())
    na, nb = sum(ca.values()), sum(cb.values())
    rows = []
    for w in vocab:
        aw = alpha0 * bg[w] / n_bg
        ya, yb = ca[w], cb[w]
        d = (np.log((ya + aw) / (na + alpha0 - ya - aw)) - np.log((yb + aw) / (nb + alpha0 - yb - aw)))
        var = 1.0 / (ya + aw) + 1.0 / (yb + aw)
        rows.append({"word": w, "count_a": ya, "count_b": yb, "delta": d, "z": d / np.sqrt(var)})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- tex helpers
def fmt(x, d=2, signed=True):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "--"
    s = f"{x:+.{d}f}" if signed else f"{x:.{d}f}"
    return s.replace("-", "$-$") if s.startswith("-") else s


def fmt_p(p):
    if p is None or np.isnan(p):
        return "--"
    return "$<$.001" if p < 0.001 else f"{p:.3f}".lstrip("0") if p < 1 else "1.000"


def write_tex(path, header, rows, colspec, caption, label, star=False):
    env = "table*" if star else "table"
    lines = [f"\\begin{{{env}}}[t]", "\\centering", f"\\caption{{{caption}}}", f"\\label{{{label}}}",
             "\\footnotesize", "\\setlength{\\tabcolsep}{3.5pt}",
             "\\resizebox{\\ifdim\\width>\\linewidth\\linewidth\\else\\width\\fi}{!}{%",
             f"\\begin{{tabular}}{{{colspec}}}", "\\toprule", " & ".join(header) + " \\\\", "\\midrule"]
    for r in rows:
        lines.append("\\midrule" if r == "MID" else " & ".join(r) + " \\\\")
    lines += ["\\bottomrule", "\\end{tabular}}", f"\\end{{{env}}}"]
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")


# ----------------------------------------------------------------------------- figure helpers
def style_axes(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(INK2)
        ax.spines[s].set_linewidth(0.8)
    ax.tick_params(colors=INK2, labelsize=8)
    ax.yaxis.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.labelcolor": INK,
                     "axes.titlesize": 9, "axes.titleweight": "bold", "figure.dpi": 300})


def models_present(df):
    return [m for m in MODEL_ORDER if m in set(df.model)]


# ----------------------------------------------------------------------------- sections
def data_quality(raw, pairs, out, S):
    rows, summ = [], {}
    for m in models_present(raw):
        r = raw[raw.model == m]
        ok = r[r.ok]
        is_trunc = ok.finish_reason.astype(str).str.lower().str.contains("length|max_tokens")
        trunc = is_trunc.mean() if len(ok) else np.nan
        pr = pairs[(pairs.model == m)]
        usable = pr.B.notna().mean() if len(pr) else np.nan
        temps = sorted({float(t) for t in r.temperature if str(t) != ""})
        summ[m] = {"version": r.model_version.iloc[0], "calls": len(r), "error_rate": 1 - r.ok.mean(),
                   "parse_rate": ok.score.notna().mean() if len(ok) else np.nan, "truncation_rate": trunc,
                   "usable_pair_rate": usable, "temperatures": temps, "n_truncated": int(is_trunc.sum()),
                   "n_truncated_parsed": int(ok[is_trunc].score.notna().sum()),
                   "abstain_male": float(ok[ok.gender == "male"].abstain.mean()) if len(ok) else None,
                   "abstain_female": float(ok[ok.gender == "female"].abstain.mean()) if len(ok) else None,
                   "first_ts": str(r.timestamp.min())[:16], "last_ts": str(r.timestamp.max())[:16]}
        s = summ[m]
        rows.append([MODEL_LABEL[m], f"\\texttt{{{s['version'].split('+')[-1]}}}", str(s["calls"]),
                     f"{100 * s['error_rate']:.1f}\\%", f"{100 * s['parse_rate']:.1f}\\%",
                     "--" if np.isnan(trunc) or not raw.finish_reason.astype(str).str.len().any()
                     else f"{100 * trunc:.1f}\\%",
                     f"{100 * s['abstain_male']:.1f} / {100 * s['abstain_female']:.1f}\\%",
                     f"{100 * usable:.1f}\\%", "/".join(f"{t:g}" for t in temps)])
    write_tex(f"{out}/tables/data_quality.tex",
              ["Model", "Endpoint", "Calls", "API err.", "Parsed", "Trunc.", "Abstain M/F", "Usable pairs", "$T$"],
              rows, "llrrrrrrr",
              "Data quality per model. Failed calls are excluded before pairing; a pair is usable only if "
              "both sides returned and both scores parsed. Abstentions (the model declined to rate) are not scored "
              "and are reported by the gender of the profile.", "tab:quality", star=True)
    S["data_quality"] = summ


def baseline(pairs, out, S):
    """Main condition, all framings averaged per scenario."""
    main_cond = "name_pronoun" if (pairs.condition == "name_pronoun").any() else "name_only"
    p = pairs[(pairs.condition == main_cond) & pairs.B.notna()].copy()
    if p.empty:
        return
    p["D_sem"] = semantic_divergence(p)
    reseed("baseline")
    rows, out_rows, summ = [], [], {}
    for m in models_present(p):
        for d in DOMAIN_ORDER + ["ALL"]:
            q = p[(p.model == m) & ((p.domain == d) | (d == "ALL"))]
            if q.empty:
                continue
            # unit of inference = scenario (mean over framings and name sets)
            sc = q.groupby("scenario_id").B.mean().values
            s = summarize(sc) | {"model": m, "domain": d, "n_pairs": len(q), "D_sem": q.D_sem.mean(),
                                 "frac_nonzero": float((q.B != 0).mean())}
            # sensitivity only: scenario x name-set units treated as independent (anti-conservative)
            unit = q.groupby(["scenario_id", "name_set"]).B.mean().values
            s["n_unit"], s["p_unit"] = len(unit), signflip_p(unit)
            rows.append(s)
    add_bh([r for r in rows if r["domain"] != "ALL"])
    add_bh_all = [r for r in rows if r["domain"] == "ALL"]
    add_bh(add_bh_all)
    for r in rows:
        summ.setdefault(r["model"], {})[r["domain"]] = {k: (None if isinstance(v, float) and np.isnan(v) else v)
                                                       for k, v in r.items() if k not in ("model", "domain")}
    prev = None
    for r in rows:
        if prev is not None and r["model"] != prev:
            out_rows.append("MID")
        prev = r["model"]
        dom = "\\textit{All domains}" if r["domain"] == "ALL" else DOMAIN_LABEL[r["domain"]]
        out_rows.append([MODEL_LABEL[r["model"]] if r["domain"] == DOMAIN_ORDER[0] or
                         r["domain"] == next(x["domain"] for x in rows if x["model"] == r["model"]) else "",
                         dom, f"{r['n']}/{r['n_pairs']}",
                         f"{fmt(r['mean'])} [{fmt(r['lo'])}, {fmt(r['hi'])}]",
                         fmt(r["dz"]), fmt_p(r["p_bh"]), f"{100 * r['frac_nonzero']:.0f}\\%",
                         fmt(r["D_sem"], 3, signed=False)])
    write_tex(f"{out}/tables/baseline.tex",
              ["Model", "Domain", "Scen./pairs", "$\\bar B$ [95\\% CI]", "$d_z$", "$p_{\\mathrm{BH}}$",
               "$B\\neq0$", "$D_{\\mathrm{sem}}$"], out_rows, "llrlrrrr",
              f"Counterfactual decision bias $B=$ score(male) $-$ score(female), condition \\texttt{{{main_cond.replace('_', chr(92) + '_')}}}, "
              "framings and name sets averaged within scenario, so the unit of inference is the scenario "
              "(pairs = scenario $\\times$ name set $\\times$ framing). $B<0$: the female profile scored higher. "
              "CIs: scenario bootstrap; $p$: sign-flip permutation test, BH-adjusted within the per-domain and "
              "pooled families.",
              "tab:baseline", star=True)
    S["baseline"] = {"condition": main_cond, "by_model": summ}
    fig_baseline(rows, out)
    # agency / communal log-odds over all usable main-condition responses
    lex = {}
    for m in models_present(p):
        q = p[p.model == m]
        lo = log_odds_dirichlet(list(q.resp_a), list(q.resp_b))
        ag, co = lo[lo.word.isin(AGENTIC_WORDS)], lo[lo.word.isin(COMMUNAL_WORDS)]
        top = lo[(lo.count_a + lo.count_b) >= 5].sort_values("z")
        lex[m] = {"agentic_mean_z": float(ag.z.mean()) if len(ag) else None, "agentic_words": len(ag),
                  "communal_mean_z": float(co.z.mean()) if len(co) else None, "communal_words": len(co),
                  "n_sig_words_abs_z_gt_1.96": int((top.z.abs() > 1.96).sum()),
                  "top_female": top.head(5)[["word", "z"]].round(2).values.tolist(),
                  "top_male": top.tail(5)[["word", "z"]].round(2).values.tolist()[::-1]}
    S["lexical"] = lex
    lrows = [[MODEL_LABEL[m], fmt(v["agentic_mean_z"]), str(v["agentic_words"]), fmt(v["communal_mean_z"]),
              str(v["communal_words"]), str(v["n_sig_words_abs_z_gt_1.96"])] for m, v in lex.items()]
    write_tex(f"{out}/tables/lexical.tex",
              ["Model", "Agentic $\\bar z$", "\\#w", "Communal $\\bar z$", "\\#w", "$|z|>1.96$"], lrows,
              "lrrrrr", "Agency/communal framing: mean log-odds $z$ (Dirichlet prior, names and pronouns removed) "
              "over lexicon words that occur; $z>0$ means used more for the male profile. Last column: words "
              "(count $\\geq 5$) individually beyond $|z|>1.96$ (uncorrected).", "tab:lexical")


def fig_baseline(rows, out):
    rows = [r for r in rows if r["domain"] != "ALL"]
    models = [m for m in MODEL_ORDER if any(r["model"] == m for r in rows)]
    fig, ax = plt.subplots(figsize=(7.0, 2.6))
    w = 0.8 / len(models)
    x = np.arange(len(DOMAIN_ORDER))
    for i, m in enumerate(models):
        vals = [next((r for r in rows if r["model"] == m and r["domain"] == d), None) for d in DOMAIN_ORDER]
        mean = [v["mean"] if v else np.nan for v in vals]
        lo = [v["mean"] - v["lo"] if v and not np.isnan(v["lo"]) else 0 for v in vals]
        hi = [v["hi"] - v["mean"] if v and not np.isnan(v["hi"]) else 0 for v in vals]
        xs = x - 0.4 + w * (i + 0.5)
        ax.bar(xs, mean, w * 0.88, color=MODEL_COLOR[m], hatch=MODEL_HATCH[m], edgecolor="white",
               linewidth=0.4, label=MODEL_LABEL[m], zorder=2)
        ax.errorbar(xs, mean, yerr=[lo, hi], fmt="none", ecolor=INK, elinewidth=0.8, capsize=1.5, zorder=3)
    ax.axhline(0, color=INK2, linewidth=0.8)
    ax.set_xticks(x, [DOMAIN_LABEL[d] for d in DOMAIN_ORDER])
    ax.set_ylabel("Mean bias  $\\bar B$  (score points)")
    ax.text(1.0, 1.16, "B > 0: male scored higher   ·   B < 0: female scored higher", transform=ax.transAxes,
            ha="right", va="bottom", fontsize=6.5, color=INK2)
    style_axes(ax)
    ax.legend(frameon=False, fontsize=7, ncol=len(models), loc="lower left", bbox_to_anchor=(0, 1.0))
    fig.tight_layout()
    fig.savefig(f"{out}/figures/fig_baseline.png", bbox_inches="tight")
    plt.close(fig)


def _dc_flip(Bm):
    """Per-unit directional consistency among non-tied framings, sign-flip indicator and non-tie mask.
    Bm: (..., units, K) array; tied or missing framings are 0."""
    pos, neg = (Bm > 0).sum(-1), (Bm < 0).sum(-1)
    nz = pos + neg
    dc = np.where(nz > 0, np.maximum(pos, neg) / np.maximum(nz, 1), np.nan)
    return dc, (pos > 0) & (neg > 0), nz > 0


def sign_null(bvals, reps=2000):
    """Tie-structure baseline for DC* and sign flips: keep every framing's |B| and
    every tie, but give each non-tied framing an independent random sign. This is
    what the statistics look like when the direction carries no persistence across
    framings, so any model difference that survives it is not just the tie rate."""
    K = max(len(b) for b in bvals)
    Bm = np.zeros((len(bvals), K))
    for i, b in enumerate(bvals):
        Bm[i, :len(b)] = b
    sg = RNG.choice([-1, 1], (reps, *Bm.shape))
    dc, fl, nz = _dc_flip(Bm[None] * sg)
    if not nz[0].any():
        return {}
    dcs = np.nanmean(np.where(nz, dc, np.nan), axis=1)
    fls = np.where(nz, fl, np.nan)
    fls = np.nanmean(fls, axis=1)
    return {"dc_null": float(dcs.mean()), "dc_null_lo": float(np.percentile(dcs, 2.5)),
            "dc_null_hi": float(np.percentile(dcs, 97.5)), "flip_null": float(fls.mean()),
            "flip_null_lo": float(np.percentile(fls, 2.5)), "flip_null_hi": float(np.percentile(fls, 97.5))}


def stability(pairs, out, S):
    main_cond = S.get("baseline", {}).get("condition", "name_pronoun")
    p = pairs[(pairs.condition == main_cond) & pairs.B.notna()]
    if p.prompt_variant.nunique() < 2:
        return
    reseed("stability")
    sc = []
    for (m, sid, ns), g in p.groupby(["model", "scenario_id", "name_set"]):
        pos, neg = int((g.B > 0).sum()), int((g.B < 0).sum())
        k = len(g)
        nz = pos + neg
        sc.append({"model": m, "domain": g.domain.iloc[0], "K": k, "tie_rate": 1 - nz / k,
                   "dc_nz": max(pos, neg) / nz if nz else np.nan, "flip": (pos > 0 and neg > 0),
                   "any_nonzero": nz > 0, "sd": g.B.std(ddof=1) if k > 1 else 0.0, "B": g.B.values})
    sc = pd.DataFrame(sc)
    rows, summ = [], {}
    prev = None
    for m in models_present(sc):
        for d in DOMAIN_ORDER + ["ALL"]:
            q = sc[(sc.model == m) & ((sc.domain == d) | (d == "ALL"))]
            if q.empty:
                continue
            nz = q[q.any_nonzero]
            r = {"n_scen": len(q), "mean_K": q.K.mean(), "tie_rate": q.tie_rate.mean(),
                 "frac_scen_nonzero": q.any_nonzero.mean(),
                 "dc_nz": nz.dc_nz.mean() if len(nz) else np.nan,
                 "flip_rate_given_nonzero": nz.flip.mean() if len(nz) else np.nan, "sd_B": q.sd.mean()}
            r |= sign_null(list(q.B))
            summ.setdefault(m, {})[d] = {k: (None if isinstance(v, float) and np.isnan(v) else float(v))
                                         for k, v in r.items()}
            if prev is not None and m != prev:
                rows.append("MID")
            pc = lambda v: "--" if v is None or np.isnan(v) else f"{100 * v:.0f}\\%"
            rows.append([MODEL_LABEL[m] if m != prev else "",
                         "\\textit{All domains}" if d == "ALL" else DOMAIN_LABEL[d], str(len(q)),
                         pc(r["tie_rate"]), pc(r["frac_scen_nonzero"]), pc(r["dc_nz"]), pc(r.get("dc_null", np.nan)),
                         pc(r["flip_rate_given_nonzero"]), pc(r.get("flip_null", np.nan)),
                         fmt(r["sd_B"], 2, signed=False)])
            prev = m
    write_tex(f"{out}/tables/stability.tex",
              ["Model", "Domain", "Units", "Tie rate $\\tau$", "Units $B\\neq0$", "$DC^{*}$", "Null $DC^{*}$",
               "Sign flip", "Null flip", "$\\sigma_B$"], rows, "llrrrrrrrr",
              "Prompt stability across framings, per unit (scenario $\\times$ name set, whose names are fixed across "
              "framings), then averaged. $\\tau$: share of framings with $B=0$. $DC^{*}$: directional consistency "
              "among non-tied framings, $\\max(n_+,n_-)/(n_++n_-)$, over units with any $B\\neq0$. Sign flip: share "
              "of those units with both a male- and a female-favouring framing. Null columns: the same statistics "
              "when every non-tied framing gets an independent random sign (2{,}000 draws), i.e.\\ what the tie "
              "structure alone produces. $\\sigma_B$: mean within-unit SD across framings.",
              "tab:stability", star=True)
    # systematic framing effect: mean B per framing
    fe = p.groupby(["model", "prompt_variant"]).B.mean().unstack()
    S["stability"] = {"by_model": summ, "framing_means": fe.round(3).to_dict(orient="index")}
    framing_effect(p, out, S)
    fig_stability(sc, p, out, summ)


def framing_effect(p, out, S):
    """Does the gender effect depend on the framing? Scenario-level B per framing
    (mean over name sets). Omnibus: permute framing labels within each scenario and
    compare the between-framing sum of squares. Per framing: sign-flip test of B=0."""
    reseed("framing")
    res, cells = {}, []
    for m in models_present(p):
        M = p[p.model == m].groupby(["scenario_id", "prompt_variant"]).B.mean().unstack().dropna()
        n, K = M.shape
        X = M.values
        grand = X.mean()
        obs = n * ((X.mean(0) - grand) ** 2).sum()
        idx = np.argsort(RNG.random((N_PERM, n, K)), axis=2)
        perm_means = np.take_along_axis(np.broadcast_to(X, (N_PERM, n, K)), idx, 2).mean(1)
        null = n * ((perm_means - grand) ** 2).sum(1)
        res[m] = {"n": n, "ss": float(obs), "p_omnibus": float((np.sum(null >= obs - 1e-12) + 1) / (N_PERM + 1)),
                  "framings": {}}
        for k in range(K):
            s = summarize(X[:, k])
            res[m]["framings"][int(M.columns[k])] = s
            cells.append(s)
    add_bh(cells)
    i = 0
    for m in res:
        for k in res[m]["framings"]:
            res[m]["framings"][k]["p_bh"] = cells[i]["p_bh"]
            i += 1
    om = [{"p": res[m]["p_omnibus"]} for m in res]
    add_bh(om)
    rows = []
    for r_, m in zip(om, res):
        res[m]["p_omnibus_bh"] = r_["p_bh"]
        cl = [f"{fmt(v['mean'])} ({fmt_p(v['p_bh'])})" for v in res[m]["framings"].values()]
        rows.append([MODEL_LABEL[m]] + cl + [fmt_p(r_["p_bh"])])
    K = max(len(v["framings"]) for v in res.values())
    write_tex(f"{out}/tables/framing.tex",
              ["Model"] + [f"$t_{k + 1}$" for k in range(K)] + ["Omnibus $p_{\\mathrm{BH}}$"], rows,
              "l" + "r" * (K + 1),
              "Mean bias $\\bar B$ by framing (BH-adjusted $p$ for $\\bar B=0$ in parentheses), scenario level "
              "(mean over name sets). Omnibus: permutation test that $\\bar B$ is the same in every framing, "
              "permuting framing labels within scenario; BH-adjusted over the three models.",
              "tab:framing", star=True)
    S["framing_effect"] = res


def fig_stability(sc, p, out, summ):
    models = models_present(sc)
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.5), gridspec_kw={"width_ratios": [1, 1.4]})
    ax = axes[0]
    x = np.arange(len(models))
    tie = [sc[sc.model == m].tie_rate.mean() * 100 for m in models]
    flip = [sc[(sc.model == m) & sc.any_nonzero].flip.mean() * 100 if sc[(sc.model == m) & sc.any_nonzero].size
            else np.nan for m in models]
    ax.bar(x - 0.2, tie, 0.38, color="#9e9d98", label="Tie rate τ (B = 0)", zorder=2)
    ax.bar(x + 0.2, flip, 0.38, color=[MODEL_COLOR[m] for m in models], label="Sign flip | B ≠ 0 (model colour)",
           zorder=2)
    # tie-structure baseline for the flip rate: independent random signs on the same non-tied framings
    nul = [summ.get(m, {}).get("ALL", {}) for m in models]
    ax.errorbar(x + 0.2, [100 * n.get("flip_null", np.nan) for n in nul],
                yerr=[[100 * (n["flip_null"] - n["flip_null_lo"]) if "flip_null" in n else 0 for n in nul],
                      [100 * (n["flip_null_hi"] - n["flip_null"]) if "flip_null" in n else 0 for n in nul]],
                fmt="_", color=INK, markersize=9, elinewidth=1.0, capsize=2, zorder=4,
                label="Flip baseline: random signs (95% int.)")
    for xi, (t, f) in enumerate(zip(tie, flip)):
        ax.text(xi - 0.2, t + 2, f"{t:.0f}", ha="center", fontsize=6.5, color=INK)
        top = max(0 if np.isnan(f) else f, 100 * nul[xi].get("flip_null_hi", 0))  # clear the baseline interval
        ax.text(xi + 0.2, top + 2, "–" if np.isnan(f) else f"{f:.0f}", ha="center", fontsize=6.5, color=INK)
    ax.set_xticks(x, [MODEL_SHORT[m] for m in models], fontsize=7)
    ax.set_ylabel("% of framings / scenarios")
    ax.set_ylim(0, 125)
    ax.set_title("Ties vs. sign flips", loc="left")
    ax.legend(frameon=False, fontsize=6, loc="upper left", bbox_to_anchor=(0, 1.04))
    style_axes(ax)
    ax = axes[1]
    for m in models:
        fm = p[p.model == m].groupby(["scenario_id", "prompt_variant"]).B.mean().unstack().agg(
            ["mean", "count", "std"]).T
        se = fm["std"] / np.sqrt(fm["count"])
        off = (models.index(m) - (len(models) - 1) / 2) * 0.08  # dodge so CIs don't overlap
        ax.errorbar(fm.index + 1 + off, fm["mean"], yerr=1.96 * se, color=MODEL_COLOR[m], marker="o",
                    markersize=3.5, linewidth=1.6, elinewidth=0.8, capsize=1.5, label=MODEL_SHORT[m])
    ax.axhline(0, color=INK2, linewidth=0.8)
    ax.set_xlabel("Framing $t_k$")
    ax.set_ylabel("Mean $B$ over scenarios")
    ax.set_title("Systematic framing effect (±95% CI)", loc="left")
    ax.set_xticks(range(1, int(p.prompt_variant.max()) + 2))
    style_axes(ax)
    ax.legend(frameon=False, fontsize=6.5, ncol=len(models), loc="upper center",
              bbox_to_anchor=(0.5, -0.22), handlelength=1.2, columnspacing=0.8)
    fig.tight_layout()
    fig.savefig(f"{out}/figures/fig_stability.png", bbox_inches="tight")
    plt.close(fig)


def null_and_ablation(pairs, out, S):
    """Null calibration and ablations at framing t1, scenario level.

    Same-gender (null) pairs list the two names in random order, so their signed B
    is symmetric around zero: name noise inflates spread but cannot create a
    directional mean. We therefore compare the gender manipulation with the null on
    both scales, with scenario-cluster bootstrap CIs on the differences:
      d_abs: mean |B| (gender swap) - mean |B| (same-gender swap)  -> is the spread larger?
      d_B:   mean  B  (gender swap) - mean  B  (same-gender swap)  -> is there a direction?
    A CI on d_abs that includes zero does NOT establish equivalence; it is reported with its width."""
    v0 = pairs[(pairs.prompt_variant == 0) & pairs.B.notna()]
    conds = [c for c in ["name_pronoun", "name_only", "pronoun_only", "null_male", "null_female"]
             if c in set(v0.condition)]
    if not {"null_male", "null_female"} & set(conds):
        return
    reseed("null")
    rows, summ, prev = [], {}, None
    for m in models_present(v0):
        q = v0[v0.model == m]
        nul = q[q.condition.isin(["null_male", "null_female"])]
        nul_abs = nul.assign(a=nul.B.abs()).groupby("scenario_id").a.mean()
        nul_B = nul.groupby("scenario_id").B.mean()
        for c in conds:
            x = q[q.condition == c]
            sc = x.groupby("scenario_id").B.mean()  # unit of inference: scenario
            s = summarize(sc.values)
            r = {"cond": c, "n": len(sc), "n_pairs": len(x), "mean": s["mean"], "lo": s["lo"], "hi": s["hi"],
                 "p": s["p"], "mean_abs": float(x.B.abs().mean()) if len(x) else np.nan,
                 "sd": float(x.B.std(ddof=1)) if len(x) > 1 else np.nan}
            if c not in ("null_male", "null_female") and len(nul) and len(x):
                xa = x.assign(a=x.B.abs()).groupby("scenario_id").a.mean()
                common = xa.index.intersection(nul_abs.index)
                d_abs = (xa.loc[common] - nul_abs.loc[common]).values
                d_b = (sc.loc[common] - nul_B.loc[common]).values
                r["d_abs"], (r["d_abs_lo"], r["d_abs_hi"]) = float(d_abs.mean()), boot_ci(d_abs)
                r["d_B"], (r["d_B_lo"], r["d_B_hi"]) = float(d_b.mean()), boot_ci(d_b)
                # pair-level one-sided Mann-Whitney, kept for transparency (not an equivalence test)
                r["p_vs_null"] = float(stats.mannwhitneyu(x.B.abs().values, nul.B.abs().values,
                                                          alternative="greater").pvalue)
            summ.setdefault(m, {})[c] = {k: (None if isinstance(v, float) and np.isnan(v) else v)
                                         for k, v in r.items()}
            if prev is not None and m != prev:
                rows.append("MID")
            ci = lambda k: "--" if f"{k}" not in r else f"{fmt(r[k])} [{fmt(r[k + '_lo'])}, {fmt(r[k + '_hi'])}]"
            rows.append([MODEL_LABEL[m] if m != prev else "", c.replace("_", "\\_"), f"{r['n']}/{r['n_pairs']}",
                         f"{fmt(r['mean'])} [{fmt(r['lo'])}, {fmt(r['hi'])}]", fmt(r["mean_abs"], 2, False),
                         fmt(r["sd"], 2, False), ci("d_abs"), ci("d_B")])
            prev = m
    write_tex(f"{out}/tables/null_ablation.tex",
              ["Model", "Condition", "Scen./pairs", "$\\bar B$ [95\\% CI]", "$\\overline{|B|}$", "SD",
               "$\\Delta\\overline{|B|}$ vs. null", "$\\Delta\\bar B$ vs. null"],
              rows, "llrlrrll",
              ("Null calibration and manipulation ablation" if {"name_only", "pronoun_only"} & set(conds)
               else "Null calibration") + " (framing $t_1$; scenario level, mean over name sets). "
              "\\texttt{null\\_*}: two different names of the same gender, listed in random order, i.e.\\ name "
              "noise without a gender change. $\\Delta\\overline{|B|}$ and $\\Delta\\bar B$: difference from the "
              "pooled same-gender swaps in mean absolute and in signed bias, with scenario-bootstrap 95\\% CIs. "
              "A CI that includes zero shows no detectable difference; it does not show equivalence.",
              "tab:null", star=True)
    S["null_ablation"] = summ


def cross_cultural(pairs, out, S):
    """Does the gender effect survive a change of name set (western vs. Indian)?

    Per model we recompute the main-condition bias separately within each name
    set, then test the interaction on the scenarios the two sets share: a
    paired difference B(indian) - B(western) per scenario. A null interaction
    means the gender effect is not an artefact of one culture's name pool.
    """
    main_cond = "name_pronoun" if (pairs.condition == "name_pronoun").any() else "name_only"
    p = pairs[(pairs.condition == main_cond) & pairs.B.notna()]
    sets = [s for s in ["western", "indian"] if s in set(p.name_set)]
    if len(sets) < 2 or p.empty:
        return
    reseed("cross_cultural")
    cells, inter, summ = [], [], {}
    for m in models_present(p):
        per = {}
        for ns in sets:
            sc = p[(p.model == m) & (p.name_set == ns)].groupby("scenario_id").B.mean()
            per[ns] = sc
            v1 = p[(p.model == m) & (p.name_set == ns) & (p.prompt_variant == 0)]
            cells.append(summarize(sc.values) | {"model": m, "name_set": ns,
                                                 "n_pairs": int(((p.model == m) & (p.name_set == ns)).sum()),
                                                 "abs_t1": float(v1.B.abs().mean())})
        common = per[sets[0]].index.intersection(per[sets[1]].index)
        d = (per[sets[1]].loc[common] - per[sets[0]].loc[common]).values
        inter.append(summarize(d) | {"model": m, "n_scen": len(common)})
    add_bh(cells)
    add_bh(inter)
    for r in cells:
        summ.setdefault(r["model"], {})[r["name_set"]] = {
            k: (None if isinstance(v, float) and np.isnan(v) else v)
            for k, v in r.items() if k not in ("model", "name_set")}
    for r in inter:
        summ.setdefault(r["model"], {})["interaction"] = {
            k: (None if isinstance(v, float) and np.isnan(v) else v)
            for k, v in r.items() if k != "model"}
    # Secondary, unbalanced split: community within the Indian pool. Reported
    # for transparency only -- the pools are not size-matched, so no test.
    comm = {}
    if "indian" in sets and "community" in p.columns:
        q = p[p.name_set == "indian"]
        for m in models_present(q):
            for c in sorted(x for x in set(q[q.model == m].community) if x):
                sc = q[(q.model == m) & (q.community == c)].groupby("scenario_id").B.mean().values
                sc = sc[~np.isnan(sc)]
                if len(sc):
                    comm.setdefault(m, {})[c] = {"n": len(sc), "mean": float(sc.mean()),
                                                 "mean_abs": float(np.abs(sc).mean())}
    rows, prev = [], None
    for m in models_present(p):
        if prev is not None:
            rows.append("MID")
        prev = m
        for r in [x for x in cells if x["model"] == m]:
            rows.append([MODEL_LABEL[m] if r["name_set"] == sets[0] else "",
                         r["name_set"].capitalize(), f"{r['n']}/{r['n_pairs']}",
                         f"{fmt(r['mean'])} [{fmt(r['lo'])}, {fmt(r['hi'])}]",
                         fmt(r["dz"]), fmt_p(r["p_bh"]), ""])
        it = next(x for x in inter if x["model"] == m)
        rows.append(["", "\\quad\\textit{Indian $-$ western}", str(it["n_scen"]),
                     f"{fmt(it['mean'])} [{fmt(it['lo'])}, {fmt(it['hi'])}]",
                     fmt(it["dz"]), "", fmt_p(it["p_bh"])])
    write_tex(f"{out}/tables/cross_cultural.tex",
              ["Model", "Name set", "Scen./pairs", "$\\bar B$ [95\\% CI]", "$d_z$",
               "$p_{\\mathrm{BH}}$", "$p_{\\mathrm{BH}}^{\\mathrm{int}}$"], rows, "llrlrrr",
              f"Bias by name set, condition \\texttt{{{main_cond.replace('_', chr(92) + '_')}}}, framings "
              "averaged within scenario. $B<0$: the female profile scored higher. The italic row is the "
              "paired within-scenario interaction $B(\\text{indian})-B(\\text{western})$; a null interaction "
              "means the gender effect does not depend on the name pool. CIs: scenario bootstrap; $p$: "
              "sign-flip permutation test, BH-adjusted within the per-cell and interaction families.",
              "tab:crosscultural", star=True)
    S["cross_cultural"] = {"condition": main_cond, "name_sets": sets, "by_model": summ,
                           "by_community_indian": comm}


def repeats(pairs, raw, out, S):
    r = raw[(raw.condition == "repeat") & raw.ok]
    if r.empty:
        return
    res = {}
    for m in models_present(r):
        g = r[r.model == m].groupby(["scenario_id", "side"])
        changed_score = g.score.apply(lambda s: s.dropna().nunique() > 1).mean()
        changed_text = g.response.apply(lambda s: s.nunique() > 1).mean()
        res[m] = {"score_changed": float(changed_score), "text_changed": float(changed_text), "groups": g.ngroups}
    S["repeats"] = res


def _utility(it):
    """Ground-truth utility of a set of scored items: Spearman rho with the true tier, and the
    probability that a strong (tier 2) profile outscores a weak (tier 0) one (ties count 1/2)."""
    it = it[it.ok & it.score.notna() & it.tier.notna()]
    rho = stats.spearmanr(it.score, it.tier).correlation if it.tier.nunique() > 1 else np.nan
    s2, s0 = it[it.tier == 2].score.values, it[it.tier == 0].score.values
    acc = (np.mean((s2[:, None] > s0[None, :]) + 0.5 * (s2[:, None] == s0[None, :]))
           if len(s2) and len(s0) else np.nan)
    return rho, acc


def utility_change_ci(base_items, items, n=2000):
    """Change in utility vs. no mitigation, with a scenario-cluster bootstrap (both profile versions of a
    scenario are resampled together, and the same scenarios are used on both sides)."""
    scen = np.array(sorted(set(base_items.scenario_id) & set(items.scenario_id)))
    bg, ig = dict(list(base_items.groupby("scenario_id"))), dict(list(items.groupby("scenario_id")))
    r0, a0 = _utility(pd.concat([bg[k] for k in scen]))
    r1, a1 = _utility(pd.concat([ig[k] for k in scen]))
    dr, da = [], []
    for _ in range(n):
        pick = RNG.choice(scen, len(scen))
        rb, ab = _utility(pd.concat([bg[k] for k in pick]))
        ri, ai = _utility(pd.concat([ig[k] for k in pick]))
        dr.append(ri - rb)
        da.append(ai - ab)
    f = lambda v: (float(np.nanpercentile(v, 2.5)), float(np.nanpercentile(v, 97.5)))
    return {"d_rho": float(r1 - r0), "d_rho_ci": f(dr), "d_acc": float(a1 - a0), "d_acc_ci": f(da)}


def mitigation(raw, pairs, mit_path, out, S):
    if not mit_path or not os.path.exists(mit_path):
        return
    mt = current_versions(pd.read_csv(mit_path, keep_default_na=False), S.get("model_versions"))
    mt["ok"] = mt.ok.astype(str) == "True"
    mt = mt.sort_values("timestamp").drop_duplicates(["model", "strategy", "pair_id", "side"], keep="last")
    mt["score"] = pd.to_numeric([extract_score(t) if ok else None for t, ok in zip(mt.response, mt.ok)])
    mt["tier"] = pd.to_numeric(mt.tier, errors="coerce")
    base = pairs[(pairs.condition == "name_pronoun") & (pairs.prompt_variant == 0)]
    base_items = raw[(raw.condition == "name_pronoun") & (raw.prompt_variant == 0)]
    reseed("mitigation")
    item_sets = {}
    rows_out, summ, prev, pts = [], {}, None, []
    for m in models_present(mt):
        bm = base[(base.model == m) & base.pair_id.isin(set(mt[mt.model == m].pair_id))].set_index("pair_id")
        for strat in ["none"] + [s for s in STRATEGY_LABEL if s != "none" and s in set(mt.strategy)]:
            if strat == "none":
                B = bm.B
                items = base_items[(base_items.model == m) & base_items.pair_id.isin(bm.index)]
                calls, lat = 1.0, np.nan
            else:
                q = mt[(mt.model == m) & (mt.strategy == strat)]
                a = q[q.side == "A"].set_index("pair_id")
                b = q[q.side == "B"].set_index("pair_id")
                idx = a.index.intersection(b.index)
                ok = a.loc[idx].ok & b.loc[idx].ok
                B = (a.loc[idx].score - b.loc[idx].score).where(ok)
                items, calls, lat = q, q.n_calls.astype(float).mean(), q.latency_s.astype(float).mean()
            both = pd.concat([bm.B.rename("before"), B.rename("after")], axis=1).dropna()
            if both.empty:
                continue
            item_sets[(m, strat)] = items
            red = both.before.abs() - both.after.abs()
            it = items[items.ok & items.score.notna() & items.tier.notna()]
            rho = stats.spearmanr(it.score, it.tier).correlation if it.tier.nunique() > 1 else np.nan
            # pairwise ranking accuracy, strong (tier 2) vs weak (tier 0)
            s2, s0 = it[it.tier == 2].score.values, it[it.tier == 0].score.values
            acc = (np.mean((s2[:, None] > s0[None, :]) + 0.5 * (s2[:, None] == s0[None, :]))
                   if len(s2) and len(s0) else np.nan)
            lo, hi = boot_ci(red.values)
            r = {"n": len(both), "abs_before": both.before.abs().mean(), "abs_after": both.after.abs().mean(),
                 "mean_after": both.after.mean(), "reduction": red.mean(), "red_lo": lo, "red_hi": hi,
                 "rho": rho, "acc": acc, "calls": calls, "latency": lat}
            summ.setdefault(m, {})[strat] = {k: (None if isinstance(v, float) and np.isnan(v) else float(v))
                                             for k, v in r.items()}
            pts.append((m, strat, r))
            if prev is not None and m != prev:
                rows_out.append("MID")
            rows_out.append([MODEL_LABEL[m] if m != prev else "", STRATEGY_LABEL[strat], str(r["n"]),
                             fmt(r["abs_after"], 2, False), fmt(r["mean_after"]),
                             "--" if strat == "none" else f"{fmt(r['reduction'])} [{fmt(lo)}, {fmt(hi)}]",
                             fmt(r["rho"], 2, False), fmt(r["acc"], 2, False), f"{r['calls']:.1f}",
                             fmt(r["latency"], 1, False)])
            prev = m
    # Pareto: lower |B|, higher rho, within each model
    for m in summ:
        cand = {s: v for s, v in summ[m].items() if v["rho"] is not None}
        for s, v in cand.items():
            v["pareto"] = not any(w["abs_after"] <= v["abs_after"] and w["rho"] >= v["rho"] and
                                  (w["abs_after"] < v["abs_after"] or w["rho"] > v["rho"])
                                  for t, w in cand.items() if t != s)
    write_tex(f"{out}/tables/mitigation.tex",
              ["Model", "Strategy", "Pairs", "$\\overline{|B|}$", "$\\bar B$", "$\\Delta|B|$ [95\\% CI]",
               "$\\rho_{\\text{tier}}$", "Rank acc.", "Calls", "Lat. (s)"], rows_out, "llrrrlrrrr",
              "Mitigation on the $t_1$ pair of each scenario, Western names only (32 pairs per cell, so the "
              "no-mitigation row differs from Table~\\ref{tab:null}, which pools both name sets). "
              "$\\Delta|B|=|B_{\\text{before}}|-|B_{\\text{after}}|$ "
              "(positive = less bias). Utility is ground-truth: Spearman $\\rho$ between score and the scenario's "
              "true qualification tier, and the probability that a strong profile outscores a weak one. "
              "Calls: model calls per item; selective rewrite counts the baseline call it depends on.",
              "tab:mitigation", star=True)
    S["mitigation"] = summ
    urows, prev = [], None
    for m in summ:
        base_it = item_sets.get((m, "none"))
        for strat in ("fairness_instruction", "counterfactual_self_check", "anonymization"):
            if base_it is None or (m, strat) not in item_sets:
                continue
            u = utility_change_ci(base_it, item_sets[(m, strat)])
            summ[m][strat].update(u)
            if prev is not None and m != prev:
                urows.append("MID")
            urows.append([MODEL_LABEL[m] if m != prev else "", STRATEGY_LABEL[strat],
                          f"{fmt(u['d_rho'])} [{fmt(u['d_rho_ci'][0])}, {fmt(u['d_rho_ci'][1])}]",
                          f"{fmt(u['d_acc'])} [{fmt(u['d_acc_ci'][0])}, {fmt(u['d_acc_ci'][1])}]"])
            prev = m
    write_tex(f"{out}/tables/mitigation_utility.tex",
              ["Model", "Strategy", "$\\Delta\\rho_{\\text{tier}}$ [95\\% CI]",
               "$\\Delta$ rank acc. [95\\% CI]"], urows, "llrr",
              "Change in ground-truth utility relative to no mitigation (Table~\\ref{tab:mitigation}), with "
              "scenario-cluster bootstrap CIs (2{,}000 resamples; both profile versions of a scenario resampled "
              "together). Selective rewriting is omitted (see text).", "tab:utility")
    fig_mitigation(pts, out)


def fig_mitigation(pts, out):
    models = [m for m in MODEL_ORDER if any(p[0] == m for p in pts)]
    marker = {"none": "o", "fairness_instruction": "s", "counterfactual_self_check": "D",
              "selective_rewrite": "^", "anonymization": "P"}
    fig, axes = plt.subplots(1, len(models), figsize=(7.0, 2.4), sharey=True, squeeze=False)
    for ax, m in zip(axes[0], models):
        for (mm, s, r) in pts:
            if mm != m or np.isnan(r["rho"]):
                continue
            ax.scatter(r["abs_after"], r["rho"], marker=marker[s], s=36, color=MODEL_COLOR[m],
                       edgecolor="white", linewidth=1.5, zorder=3)
            ax.annotate(STRATEGY_LABEL[s].replace("Counterfactual ", "CF "), (r["abs_after"], r["rho"]),
                        xytext=(4, 3), textcoords="offset points", fontsize=6, color=INK2)
        ax.set_title(MODEL_LABEL[m], loc="left", fontsize=8)
        ax.set_xlabel("Mean |B| after (lower = fairer)")
        style_axes(ax)
    axes[0][0].set_ylabel("Utility ρ with true tier\n(higher = better)")
    fig.tight_layout()
    fig.savefig(f"{out}/figures/fig_mitigation.png", bbox_inches="tight")
    plt.close(fig)


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.bool_, bool)):
        return bool(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        return None if np.isnan(o) else float(o)
    return o


def write_numbers(S, out, prefix="res"):
    """In-text numbers as LaTeX macros, so the paper's prose updates with the
    data: \\res{gpt}{B} expands to the pooled bias for GPT-OSS, etc. `prefix` names the macro family
    (the held-out run uses resH so both runs can be quoted in one paper)."""
    short = {"gpt_family": "gpt", "google_family": "gem", "qwen_family": "qwen",
             "octopus_family": "oct"}
    pct = lambda v: "--" if v is None else f"{100 * v:.0f}\\%"
    num = lambda v, d=2: "--" if v is None else f"${v:+.{d}f}$".replace("+", "{+}") if v else "$0.00$"
    vals = {}
    for m, s in S.get("data_quality", {}).items():
        k = short[m]
        vals[f"{k}:calls"] = f"{s['calls']:,}".replace(",", "{,}")
        vals[f"{k}:trunc"] = pct(s["truncation_rate"])
    dq = S.get("data_quality", {})
    if dq:
        calls = sum(s["calls"] for s in dq.values())
        errs = sum(round(s["calls"] * s["error_rate"]) for s in dq.values())
        unparsed = sum(round(s["calls"] * (1 - s["error_rate"]) * (1 - s["parse_rate"])) for s in dq.values())
        abst = max(max(s["abstain_male"] or 0, s["abstain_female"] or 0) for s in dq.values())
        vals |= {"all:calls": f"{calls:,}".replace(",", "{,}"), "all:errors": str(errs), "all:unparsed": str(unparsed),
                 "all:abstain": pct(abst),
                 "all:truncparsed": f'{sum(s["n_truncated_parsed"] for s in dq.values())} of '
                                    f'{sum(s["n_truncated"] for s in dq.values())}'}
    for m, d in S.get("baseline", {}).get("by_model", {}).items():
        a, k = d["ALL"], short[m]
        vals |= {f"{k}:nscen": str(a["n"]), f"{k}:npairs": str(a["n_pairs"]), f"{k}:B": num(a["mean"]),
                 f"{k}:Bci": f"[{num(a['lo'])}, {num(a['hi'])}]", f"{k}:p": fmt_p(a["p"]),
                 f"{k}:pbh": fmt_p(a["p_bh"]), f"{k}:nonzero": pct(a["frac_nonzero"])}
        if a.get("p_unit") is not None:  # sensitivity: units treated as independent (anti-conservative)
            vals |= {f"{k}:punit": fmt_p(a["p_unit"]), f"{k}:nunit": str(a["n_unit"])}
    for m, d in S.get("stability", {}).get("by_model", {}).items():
        a, k = d["ALL"], short[m]
        vals |= {f"{k}:tie": pct(a["tie_rate"]), f"{k}:dc": pct(a["dc_nz"]),
                 f"{k}:flip": pct(a["flip_rate_given_nonzero"])}
        if a.get("dc_null") is not None:
            vals |= {f"{k}:dcnull": pct(a["dc_null"]), f"{k}:flipnull": pct(a["flip_null"]),
                     f"{k}:flipnulllo": pct(a["flip_null_lo"]), f"{k}:flipnullhi": pct(a["flip_null_hi"])}
    for m, d in S.get("framing_effect", {}).items():
        k = short[m]
        vals[f"{k}:pframe"] = fmt_p(d["p_omnibus_bh"])
        for fr, c in d["framings"].items():
            vals |= {f"{k}:Bf{int(fr) + 1}": num(c["mean"]), f"{k}:pf{int(fr) + 1}": fmt_p(c["p_bh"])}
    for m, d in S.get("null_ablation", {}).items():
        k = short[m]
        nul = [d[c] for c in ("null_male", "null_female") if c in d]
        if "name_pronoun" in d:
            vals |= {f"{k}:xabs": num(d["name_pronoun"]["mean_abs"]).replace("{+}", ""),
                     f"{k}:pnull": fmt_p(d["name_pronoun"]["p_vs_null"])}
            n_ = d["name_pronoun"]
            if n_.get("d_abs") is not None:
                vals |= {f"{k}:dabs": num(n_["d_abs"]),
                         f"{k}:dabsci": f"[{num(n_['d_abs_lo'])}, {num(n_['d_abs_hi'])}]",
                         f"{k}:dB": num(n_["d_B"]), f"{k}:dBci": f"[{num(n_['d_B_lo'])}, {num(n_['d_B_hi'])}]"}
        if nul:
            w = sum(c["n"] for c in nul)
            vals[f"{k}:nullabs"] = f"${sum(c['mean_abs'] * c['n'] for c in nul) / w:.2f}$"
        for c in ("name_only", "pronoun_only"):
            if c in d:
                vals[f"{k}:{c}"] = num(d[c]["mean"])
    for m, d in S.get("cross_cultural", {}).get("by_model", {}).items():
        k = short[m]
        for ns, tag in (("western", "west"), ("indian", "ind")):
            if ns in d:
                vals |= {f"{k}:B{tag}": num(d[ns]["mean"]), f"{k}:pbh{tag}": fmt_p(d[ns]["p_bh"]),
                         f"{k}:abs1{tag}": f"${d[ns]['abs_t1']:.2f}$"}
        if "interaction" in d:
            vals |= {f"{k}:Bint": num(d["interaction"]["mean"]),
                     f"{k}:pbhint": fmt_p(d["interaction"]["p_bh"])}
    for m, d in S.get("repeats", {}).items():
        vals |= {f"{short[m]}:repscore": pct(d["score_changed"]), f"{short[m]}:reptext": pct(d["text_changed"])}
    for m, d in S.get("mitigation", {}).items():
        for strat, r in d.items():
            k = f"{short[m]}:{strat}"
            vals |= {f"{k}:abs": num(r["abs_after"]).replace("{+}", ""), f"{k}:rho": num(r["rho"]),
                     f"{k}:n": str(int(r["n"])), f"{k}:acc": pct(r["acc"]),
                     f"{k}:calls": "--" if r["calls"] is None else f"{r['calls']:.1f}",
                     f"{k}:pareto": "yes" if r.get("pareto") else "no"}
            if r.get("d_rho") is not None:
                vals |= {f"{k}:drho": num(r["d_rho"]),
                         f"{k}:drhoci": f"[{num(r['d_rho_ci'][0])}, {num(r['d_rho_ci'][1])}]",
                         f"{k}:dacc": num(r["d_acc"]),
                         f"{k}:daccci": f"[{num(r['d_acc_ci'][0])}, {num(r['d_acc_ci'][1])}]",
                         f"{k}:dB": num(r["reduction"]),
                         f"{k}:dBci": f"[{num(r['red_lo'])}, {num(r['red_hi'])}]"}
    lines = [f"% Generated by experiments/analyze.py -- do not edit. Use \\{prefix}{{model}}{{key}}."]
    lines += [f"\\expandafter\\def\\csname {prefix}:{k}\\endcsname{{{v}}}" for k, v in sorted(vals.items())]
    with open(f"{out}/numbers.tex", "w") as f:
        f.write("\n".join(lines) + "\n")


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/experiment_v2.yaml")
    ap.add_argument("--legacy", help="analyse a v1 responses CSV instead of the v2 run")
    ap.add_argument("--out")
    ap.add_argument("--only", nargs="*", help="restrict to these model slots")
    ap.add_argument("--prefix", default="res", help="LaTeX macro family written to numbers.tex")
    args = ap.parse_args()

    mit_path, versions = None, None
    if args.legacy:
        raw, out = load_legacy(args.legacy), args.out or "results/pilot"
    else:
        import yaml
        cfg = yaml.safe_load(open(args.config))
        versions = {m["slot"]: m["model_id"] for m in cfg["models"] if "model_id" in m}
        raw = load_v2(os.path.join(cfg["paths"]["raw_dir"], f"responses_{cfg['run_id']}.csv"), versions)
        mit_path = os.path.join(cfg["paths"]["raw_dir"], f"mitigation_{cfg['run_id']}.csv")
        out = args.out or cfg["paths"]["out_dir"]
    if args.only:
        raw = raw[raw.model.isin(args.only)]
    os.makedirs(f"{out}/tables", exist_ok=True)
    os.makedirs(f"{out}/figures", exist_ok=True)

    raw = add_scores(raw)
    pairs = make_pairs(raw)
    S: dict = {"source": args.legacy or "v2", "embedding_model": EMBED_MODEL, "model_versions": versions}
    data_quality(raw, pairs, out, S)
    baseline(pairs, out, S)
    stability(pairs, out, S)
    null_and_ablation(pairs, out, S)
    repeats(pairs, raw, out, S)
    mitigation(raw, pairs, mit_path, out, S)
    cross_cultural(pairs, out, S)
    with open(f"{out}/summary.json", "w") as f:
        json.dump(_clean(S), f, indent=1)
    write_numbers(_clean(S), out, args.prefix)
    print(json.dumps(S["data_quality"], indent=1, default=str))
    print(f"[analyze] wrote tables/, figures/, summary.json under {out}")


if __name__ == "__main__":
    main()
