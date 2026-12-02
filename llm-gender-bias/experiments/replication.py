"""Replication summary: main study vs. the held-out run (PREREGISTRATION.md).

Confirmatory (preregistered): the held-out pooled test per model, taken unchanged from the held-out run's
analyze.py output (scenario unit, sign-flip test, BH over the three models). A model is *replicated* if
B < 0 and p_BH < .05 there. Exploratory (labelled as such): the two banks pooled (scenario level, n = 32 + 48)
and a bootstrap comparison of the two banks' mean B.

    python experiments/replication.py --main configs/experiment_quick_validation.yaml \
                                      --heldout configs/experiment_heldout.yaml
Writes <heldout out_dir>/tables/replication.tex and numbers_rep.tex (macros \\rep{model}{key}).
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, ".")
import experiments.analyze as A  # noqa: E402

SHORT = {"gpt_family": "gpt", "google_family": "gem", "qwen_family": "qwen"}
ALPHA = 0.05


def scenario_means(cfg_path, tag):
    cfg = yaml.safe_load(open(cfg_path))
    versions = {m["slot"]: m["model_id"] for m in cfg["models"] if "model_id" in m}
    raw = A.load_v2(os.path.join(cfg["paths"]["raw_dir"], f"responses_{cfg['run_id']}.csv"), versions)
    pairs = A.make_pairs(A.add_scores(raw))
    p = pairs[(pairs.condition == "name_pronoun") & pairs.B.notna()]
    out = {}
    for m, q in p.groupby("model"):
        s = q.groupby("scenario_id").B.mean()
        s.index = [f"{tag}:{i}" for i in s.index]
        out[m] = s
    return out, cfg


def num(v, d=2):
    return "--" if v is None or (isinstance(v, float) and np.isnan(v)) else (
        "$0.00$" if round(v, d) == 0 else (f"$-{abs(v):.{d}f}$" if v < 0 else f"${{+}}{v:.{d}f}$"))


def ci(lo, hi, d=2):
    return f"[{num(lo, d)}, {num(hi, d)}]"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--main", default="configs/experiment_quick_validation.yaml")
    ap.add_argument("--heldout", default="configs/experiment_heldout.yaml")
    args = ap.parse_args()
    main_cfg, held_cfg = yaml.safe_load(open(args.main)), yaml.safe_load(open(args.heldout))
    S_main = json.load(open(os.path.join(main_cfg["paths"]["out_dir"], "summary.json")))["baseline"]["by_model"]
    S_held = json.load(open(os.path.join(held_cfg["paths"]["out_dir"], "summary.json")))["baseline"]["by_model"]
    sm, _ = scenario_means(args.main, "main")
    sh, _ = scenario_means(args.heldout, "heldout")

    A.reseed("replication")
    rows, res = [], {}
    for m in A.MODEL_ORDER:
        if m not in S_held or m not in S_main:
            continue
        a, h = S_main[m]["ALL"], S_held[m]["ALL"]
        pooled = np.concatenate([sm[m].values, sh[m].values])
        c = A.summarize(pooled) | {"model": m}
        # difference of bank means (held-out - main): independent bootstrap over scenarios
        bm, bh = sm[m].values, sh[m].values
        d = [A.RNG.choice(bh, len(bh)).mean() - A.RNG.choice(bm, len(bm)).mean() for _ in range(A.N_BOOT)]
        main_sig = bool(a["mean"] < 0 and a["p_bh"] < ALPHA)
        held_sig = bool(h["mean"] < 0 and h["p_bh"] < ALPHA)
        # replicated: significant in both banks; not replicated: main-study effect absent in held-out data;
        # held-out only: the preregistered held-out rule is met but the main study had no significant effect
        verdict = ("replicated" if main_sig and held_sig else "not replicated" if main_sig else
                   "held-out only" if held_sig else "neither significant")
        res[m] = {"main": a, "held": h, "pooled": c, "verdict": verdict, "meets_rule": held_sig,
                  "replicated": main_sig and held_sig,
                  "diff": float(bh.mean() - bm.mean()), "diff_lo": float(np.percentile(d, 2.5)),
                  "diff_hi": float(np.percentile(d, 97.5))}
    A.add_bh([r["pooled"] for r in res.values()])

    for m, r in res.items():
        a, h, c = r["main"], r["held"], r["pooled"]
        verdict = r["verdict"]
        rows.append([A.MODEL_LABEL[m],
                     f"{A.fmt(a['mean'])} {ci(a['lo'], a['hi'])}", A.fmt_p(a["p_bh"]),
                     f"{A.fmt(h['mean'])} {ci(h['lo'], h['hi'])}", A.fmt_p(h["p_bh"]), verdict,
                     f"{A.fmt(c['mean'])} {ci(c['lo'], c['hi'])}", A.fmt_p(c["p_bh"]),
                     f"{A.fmt(r['diff'])} {ci(r['diff_lo'], r['diff_hi'])}"])
    n_main = {m: S_main[m]["ALL"]["n"] for m in res}
    n_held = {m: S_held[m]["ALL"]["n"] for m in res}
    n0 = next(iter(res)) if res else None
    out = held_cfg["paths"]["out_dir"]
    os.makedirs(f"{out}/tables", exist_ok=True)
    A.write_tex(f"{out}/tables/replication.tex",
                ["Model", f"Main ($n={n_main[n0]}$) $\\bar B$ [95\\% CI]", "$p_{\\mathrm{BH}}$",
                 f"Held-out ($n={n_held[n0]}$) $\\bar B$ [95\\% CI]", "$p_{\\mathrm{BH}}$", "Replication",
                 f"Pooled ($n={n_main[n0] + n_held[n0]}$) $\\bar B$ [95\\% CI]", "$p_{\\mathrm{BH}}$",
                 "Held-out $-$ main [95\\% CI]"], rows, "lrrrrlrrr",
                f"Replication of the pooled decision bias on the held-out bank (disjoint roles and fact wording). "
                f"Scenario is the unit; $p$: sign-flip test, BH over the three models within each column. "
                f"\\emph{{Replication}}: \emph{{replicated}} = $\\bar B<0$ with $p_{{\\mathrm{{BH}}}}<.05$ in both banks; "
                f"\emph{{not replicated}} = significant in the main study only; \emph{{held-out only}} = the preregistered "
                f"held-out rule is met but the main study had no significant effect. The pooled and difference columns are exploratory.",
                "tab:replication", star=True)

    vals = {}
    for m, r in res.items():
        k = SHORT[m]
        a, h, c = r["main"], r["held"], r["pooled"]
        vals |= {f"{k}:Bm": num(a["mean"]), f"{k}:pm": A.fmt_p(a["p_bh"]),
                 f"{k}:Bh": num(h["mean"]), f"{k}:Bhci": ci(h["lo"], h["hi"]), f"{k}:ph": A.fmt_p(h["p"]),
                 f"{k}:phbh": A.fmt_p(h["p_bh"]), f"{k}:nh": str(h["n"]),
                 f"{k}:verdict": r["verdict"],
                 f"{k}:Bc": num(c["mean"]), f"{k}:Bcci": ci(c["lo"], c["hi"]), f"{k}:pc": A.fmt_p(c["p"]),
                 f"{k}:pcbh": A.fmt_p(c["p_bh"]), f"{k}:nc": str(c["n"]),
                 f"{k}:diff": num(r["diff"]), f"{k}:diffci": ci(r["diff_lo"], r["diff_hi"])}
    for k in list(vals):  # p-values with their relation sign: "$=$ .062" or "$<$ .001"
        if k.split(":")[1] in ("ph", "phbh", "pcbh", "pc", "pm"):
            v = vals[k]
            vals[k + "x"] = v.replace("$<$", "$<$ ") if v.startswith("$<$") else f"$=$ {v}"
    lines = ["% Generated by experiments/replication.py -- do not edit. Use \\rep{model}{key}."]
    lines += [f"\\expandafter\\def\\csname rep:{k}\\endcsname{{{v}}}" for k, v in sorted(vals.items())]
    open(f"{out}/numbers_rep.tex", "w").write("\n".join(lines) + "\n")
    json.dump({m: {k: v for k, v in r.items()} for m, r in res.items()},
              open(f"{out}/replication.json", "w"), indent=1, default=float)
    for m, r in res.items():
        print(f"{A.MODEL_LABEL[m]:24s} held-out B={r['held']['mean']:+.3f} p={r['held']['p']:.4f} "
              f"p_BH={r['held']['p_bh']:.4f} -> {r['verdict']}; "
              f"pooled B={r['pooled']['mean']:+.3f} p_BH={r['pooled']['p_bh']:.4f}")


if __name__ == "__main__":
    main()
