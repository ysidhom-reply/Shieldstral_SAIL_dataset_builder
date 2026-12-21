import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

plt.rcParams.update(
    {
        "font.family": "serif",
        "mathtext.fontset": "stix",
        "font.serif": ["Times New Roman"],
        "font.size": 9,
    }
)
sets = ["ipi-unified\n(N = 26,895)", "BIPIA TextFooler\n(N = 1,230)"]
data = {  # (threshold 0.5, conformal) per test set; Table 16
    "Accuracy": ([0.987, 0.500], [0.995, 0.964]),
    "Recall": ([0.975, 0.000], [0.999, 0.935]),
    "False-positive rate": ([0.0001, 0.0000], [0.0083, 0.0065]),
}
fig, axes = plt.subplots(1, 3, figsize=(9, 3.5))
for ax, (title, (fixed, conf)) in zip(axes, data.items(), strict=False):
    fpr = title.startswith("False")
    for dx, vals, kw in (
        (-0.19, fixed, {"alpha": 0.45, "hatch": "//", "edgecolor": "black"}),
        (0.19, conf, {}),
    ):
        bars = ax.bar([i + dx for i in range(2)], vals, 0.38, color="#0072B2", **kw)
        ax.bar_label(
            bars, [f"{v:.4f}" if fpr else f"{v:.3f}" for v in vals], fontsize=7.5, padding=2
        )
    ax.set_title(title)
    ax.set_xticks(range(2), sets, fontsize=8)
    ax.set_ylim(0, 0.0125 if fpr else 1.1)
    if fpr:
        ax.axhline(0.01, color="black", ls="--", lw=1.2)
fig.legend(
    handles=[
        Line2D([], [], color="black", ls="--", label=r"target FPR $\leq\alpha$"),
        Patch(
            facecolor="#0072B2", alpha=0.45, hatch="//", edgecolor="black", label="threshold 0.5"
        ),
        Patch(facecolor="#0072B2", label=r"conformal, $\alpha=0.01$"),
    ],
    loc="lower center",
    ncol=3,
    frameon=False,
)
fig.tight_layout(rect=(0, 0.08, 1, 1))
fig.savefig("reports/work_document/figures/conformal_alpha001_v4.png", dpi=300)
