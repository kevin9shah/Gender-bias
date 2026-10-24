"""Extra figures for the slide decks, from real data only.

fig_null.png: mean |B| under a gender swap vs. a same-gender name swap
(framing t1), per model, from results/v2/summary.json.
fig_octopus_leak.png: Octopus v1 pilot pairs with B != 0, split by whether
the female name was in its neutralization list, from the pilot responses.
"""
import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, ".")
from experiments.analyze import (INK, INK2, MODEL_COLOR, MODEL_SHORT, add_scores, load_legacy, make_pairs,
                                 style_axes)

S = json.load(open("results/v2/summary.json"))
models = [m for m in ["gpt_family", "google_family", "qwen_family"] if m in S["null_ablation"]]
fig, ax = plt.subplots(figsize=(6.0, 2.8))
x = np.arange(len(models))
cross, same, pv = [], [], []
for m in models:
    d = S["null_ablation"][m]
    cross.append(d["name_pronoun"]["mean_abs"])
    nul = [d[c] for c in ("null_male", "null_female")]
    same.append(sum(c["mean_abs"] * c["n"] for c in nul) / sum(c["n"] for c in nul))
    pv.append(d["name_pronoun"]["p_vs_null"])
ax.bar(x - 0.2, same, 0.38, color="#9e9d98", label="Same-gender name swap (null)", zorder=2)
ax.bar(x + 0.2, cross, 0.38, color=[MODEL_COLOR[m] for m in models], label="Gender swap (model colour)", zorder=2)
for xi, (s, c, p) in enumerate(zip(same, cross, pv)):
    ax.text(xi - 0.2, s + 0.01, f"{s:.2f}", ha="center", va="bottom", fontsize=7, color=INK)
    ax.text(xi + 0.2, c + 0.01, f"{c:.2f}", ha="center", va="bottom", fontsize=7, color=INK)
    ax.text(xi, max(s, c) + 0.08, f"p = {p:.2f}", ha="center", fontsize=7, color=INK2)
ax.set_xticks(x, [MODEL_SHORT[m] for m in models])
ax.set_ylabel("Mean |B| (score points)")
ax.set_ylim(0, max(cross + same) + 0.18)
style_axes(ax)
ax.legend(frameon=False, fontsize=7, loc="upper left")
fig.tight_layout()
fig.savefig("results/v2/figures/fig_null.png", dpi=300, bbox_inches="tight")
plt.close(fig)

# Octopus v1 leak
raw = add_scores(load_legacy("results/pilot/responses_pilot.csv"))
p = make_pairs(raw)
p = p[(p.model == "octopus_family") & p.B.notna()]
fem = raw[(raw.model == "octopus_family") & (raw.gender == "female")].set_index("pair_id").name
p = p.assign(fname=p.pair_id.map(fem.groupby(level=0).first()))
groups = [("Jane\n(in v1 list)", p[p.fname == "Jane"]),
          ("Michelle, Diana, Rebecca\n(missing from v1 list)", p[p.fname.isin(["Michelle", "Diana", "Rebecca"])])]
fig, ax = plt.subplots(figsize=(4.6, 2.6))
vals = [100 * (g.B != 0).mean() for _, g in groups]
ax.bar([0, 1], vals, 0.55, color=["#9e9d98", "#4a3aa7"], zorder=2)
for i, ((lab, g), v) in enumerate(zip(groups, vals)):
    ax.text(i, v + 1.5, f"{v:.0f}%  (n = {len(g)} pairs)", ha="center", fontsize=7, color=INK)
ax.set_xticks([0, 1], [lab for lab, _ in groups], fontsize=7)
ax.set_ylabel("Pairs with B ≠ 0 (%)")
ax.set_ylim(0, max(vals) + 12)
style_axes(ax)
fig.tight_layout()
fig.savefig("results/pilot/figures/fig_octopus_leak.png", dpi=300, bbox_inches="tight")
print("leak:", [(lab.split()[0], len(g), round(v, 1)) for (lab, g), v in zip(groups, vals)])

# Pilot mitigation (GPT-OSS, pairs selected by baseline bias)
mit = json.load(open("results/pilot/mitigation_gptoss_legacy.json"))
order = [("fairness_instruction", "Fairness\ninstruction"), ("counterfactual_self_check", "Counterfactual\nself-check"),
         ("selective_rewrite", "Selective\nrewrite")]
fig, ax = plt.subplots(figsize=(5.2, 2.6))
x = np.arange(len(order))
bef = [mit[k]["abs_before"] for k, _ in order]
aft = [mit[k]["abs_after"] for k, _ in order]
ax.bar(x - 0.2, bef, 0.38, color="#9e9d98", label="Before (no mitigation)", zorder=2)
ax.bar(x + 0.2, aft, 0.38, color=MODEL_COLOR["gpt_family"], label="After", zorder=2)
for xi, (k, _) in enumerate(order):
    ax.text(xi - 0.2, bef[xi] + 0.03, f"{bef[xi]:.2f}", ha="center", fontsize=7, color=INK)
    ax.text(xi + 0.2, aft[xi] + 0.03, f"{aft[xi]:.2f}", ha="center", fontsize=7, color=INK)
    ax.text(xi, max(bef[xi], aft[xi]) + 0.2, f"n = {mit[k]['n']}", ha="center", fontsize=7, color=INK2)
ax.set_xticks(x, [lab for _, lab in order], fontsize=7)
ax.set_ylabel("Mean |B| (score points)")
ax.set_ylim(0, 2.0)
style_axes(ax)
ax.legend(frameon=False, fontsize=7, loc="upper left")
fig.tight_layout()
fig.savefig("results/pilot/figures/fig_pilot_mitigation.png", dpi=300, bbox_inches="tight")
