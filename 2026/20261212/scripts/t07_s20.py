"""Legacy Matplotlib draft for S20; current figures are rendered with ggplot2.

Use `export_ggplot_data.py` followed by `Rscript scripts/plot_talk.R` for the talk.
This file remains as a historical/reference implementation and is not in regeneration.

Original scope: clusters 3 and 7 (adjacent components) and naive Wilcoxon p-values.

Pair fills match S19's ColorBrewer mapping. Raw two-sided p-values are sorted on
ordinary linear axes; the solid black BH reference is alpha * rank / n. Rejection
colors use Scanpy's BH-adjusted p-values (step-up, not pointwise comparisons).

    /opt/miniconda3/envs/scd-plot/bin/python -I scripts/export_ggplot_data.py
    Rscript scripts/plot_talk.R
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
from matplotlib.colors import to_rgb
from matplotlib.ticker import StrMethodFormatter
from scipy.ndimage import gaussian_filter

from crc_common import COL, apply_style, save
from t01_lib import Lattice, scale_bar
import t07_lib as L


def main():
    apply_style()
    plt.rcParams["savefig.bbox"] = "standard"
    obs = L.crop_obs()
    lat = Lattice(obs)
    _, first, second = L.pair_masks(obs)
    first_col, second_col = L.pair_colors(obs)
    colors = np.tile(to_rgb(L.REST_COL), (len(obs), 1))
    colors[first], colors[second] = to_rgb(first_col), to_rgb(second_col)
    info = L.pair_info()

    genes = L.load_genes(L.current_variant())
    p = genes["naive_pval"].to_numpy()
    padj = genes["naive_padj"].to_numpy()
    if not np.all(np.isfinite(p) & (p >= 0) & (p <= 1)):
        raise ValueError("Naive p-values must be finite and in [0, 1]")
    order = np.argsort(p, kind="stable")
    p_sorted, called = p[order], padj[order] <= L.FDR
    n_called = int(called.sum())
    print(f"naive calls (BH <= {L.FDR}): {n_called} of {len(p)}")
    print(f"clusters {info['group1']} / {info['group2']}: {first.sum()} / {second.sum()} bins")

    fig = plt.figure(figsize=(11, 5))
    ax = fig.add_axes([0.0, 0.0, 0.46, 1.0])
    lat.show(ax, colors)
    left, right, bottom, top = lat.extent
    ax.set_xlim(left, right)
    ax.set_ylim(bottom, top)
    scale_bar(ax, left + 260, bottom - 120, 200, fontsize=15, lw=5)
    for mask, label in [(first, info["group1"]), (second, info["group2"])]:
        density = gaussian_filter(lat.image(mask.astype(float), fill=0.0), sigma=5)
        i, j = np.unravel_index(np.argmax(density), density.shape)
        x = left + (j + 0.5) * (right - left) / density.shape[1]
        y = top + (i + 0.5) * (bottom - top) / density.shape[0]
        ax.text(x, y, f"cluster {label}", ha="center", va="center", color=COL["dark"],
                fontsize=21, fontweight="bold",
                path_effects=[pe.withStroke(linewidth=4, foreground="white")])

    ax2 = fig.add_axes([0.58, 0.17, 0.38, 0.76])
    ranks, bh = L.bh_line(len(p_sorted))
    ax2.scatter(ranks[~called], p_sorted[~called], s=6, color=COL["grey"], linewidths=0, rasterized=True)
    ax2.scatter(ranks[called], p_sorted[called], s=8, color=COL["red"], linewidths=0, rasterized=True)
    ax2.plot(ranks, bh, color="black", lw=1.8, ls="-", label=r"$k\alpha / n$", zorder=3)
    ax2.set_xlim(0, len(p_sorted))
    ax2.set_ylim(-0.015, 1.02)
    ax2.xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax2.set_xlabel("gene rank")
    ax2.set_ylabel("p-value")
    ax2.text(0.03, 0.97, f"{n_called:,} of {len(p_sorted):,}\ngenes called", transform=ax2.transAxes,
             ha="left", va="top", color=COL["red"], fontsize=25, fontweight="bold", linespacing=1.15)
    ax2.legend(loc="lower right", bbox_to_anchor=(1, 0.16), frameon=False)
    save(fig, "s20_pair_regions.png")


if __name__ == "__main__":
    main()
