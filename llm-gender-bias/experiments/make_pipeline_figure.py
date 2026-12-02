"""Fig. 1 of the paper: the v2 evaluation pipeline (drawn, not data)."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

INK, INK2, EDGE, FILL, ACC = "#0b0b0b", "#52514e", "#52514e", "#f4f3ef", "#2a78d6"

STAGES = [
    ("Scenarios", "4 domains x 8\nWestern, Indian names\ntrue tier 0/1/2\nstereotype m/f/n"),
    ("Pairs", "male vs. female\n4 framings\nablate name, pronoun\nnull: M-M, F-F"),
    ("Models", "GPT-OSS-20B\nGemini 3.5 Flash-Lite\nQwen3.8-27B\n+ mitigations"),
    ("Filtering", "drop API errors\nparse score\nflag abstentions\nlog truncation"),
    ("Analysis", "bias B + CIs, BH\ntie-aware stability\nnull calibration\nmitigation + utility"),
]


def main(out="../FIGURE/fig1_pipeline.png"):
    fig, ax = plt.subplots(figsize=(7.2, 1.55))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 2)
    ax.axis("off")
    n, gap = len(STAGES), 0.28
    w = (10 - (n - 1) * gap) / n
    for i, (title, body) in enumerate(STAGES):
        x = i * (w + gap)
        ax.add_patch(FancyBboxPatch((x, 0.1), w, 1.8, boxstyle="round,pad=0,rounding_size=0.08",
                                    facecolor=FILL, edgecolor=EDGE, linewidth=0.8))
        ax.text(x + w / 2, 1.62, title, ha="center", va="center", fontsize=7, fontweight="bold", color=INK)
        ax.text(x + w / 2, 0.8, body, ha="center", va="center", fontsize=5.6, color=INK2, linespacing=1.4)
        if i < n - 1:
            ax.add_patch(FancyArrowPatch((x + w + 0.03, 1.0), (x + w + gap - 0.03, 1.0), arrowstyle="-|>",
                                         mutation_scale=8, color=ACC, linewidth=1.2))
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.02)
    print("wrote", out)


if __name__ == "__main__":
    main()
