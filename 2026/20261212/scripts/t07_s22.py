"""Legacy Matplotlib draft for S22; current figures are rendered with ggplot2.

Use `export_ggplot_data.py` followed by `Rscript scripts/plot_talk.R` for the talk.
This file remains as a historical/reference implementation and is not in regeneration.

Original scope: contrast distribution and non-marker median for the active public result.

For find_markers, contrast is the mean of corrected scores across null draws.
Red histogram portions count actual public is_DE calls (record >= 0.5), not genes
above a fictitious cutoff on the mean score. For a single-draw variant only, the
smallest called score is marked as its threshold. Genes outside [-2, 5] are
counted in console output. Non-markers have target p > 0.1.

    /opt/miniconda3/envs/scd-plot/bin/python -I scripts/export_ggplot_data.py
    Rscript scripts/plot_talk.R
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import matplotlib.pyplot as plt

from crc_common import COL, apply_style, save
import t07_lib as L

LO, HI, W = -2.0, 5.0, 0.1


def hist(contrast):
    edges = np.arange(LO, HI + 1e-9, W)
    h, _ = np.histogram(contrast, bins=edges)       # genes outside [LO, HI] are not drawn (counted in the printout)
    return edges, h


def main():
    apply_style()
    plt.rcParams["savefig.bbox"] = "standard"
    variant = L.current_variant()
    g = L.load_genes(variant)
    s = L.summarize(g)
    d = L.describe(variant)
    tested = g[g["target_pval"].notna()]
    c = tested["contrast"].to_numpy()
    edges, h = hist(c)
    thr, med = s["threshold"], s["median_nonmarker"]
    print(f"variant {variant}: {s['n_tested']} tested, {s['n_cde']} called, threshold {thr:.3f}, "
          f"non-marker median {med:.3f} (n={s['n_nonmarker']}), {100 * s['frac_neg_nonmarker']:.1f}% negative")
    print(f"not drawn (outside [{LO}, {HI}]): {(c < LO).sum()} below, {(c > HI).sum()} above")

    fig, ax = plt.subplots(figsize=(8, 5))
    _, h_called = hist(tested.loc[tested["is_DE"], "contrast"].to_numpy())
    ax.bar(edges[:-1], h - h_called, width=W, align="edge", color=COL["grey"], linewidth=0)
    ax.bar(edges[:-1], h_called, bottom=h - h_called, width=W, align="edge", color=COL["red"], linewidth=0)

    other = L.uncorrected_partner(variant) if d["correct"] else None
    ymax = h.max()
    if other:
        so = L.load_genes(other)
        co = so[so["target_pval"].notna()]["contrast"].to_numpy()
        e0, h0 = hist(co)
        ax.stairs(h0, e0, color=COL["dark"], lw=1.8, alpha=0.35)
        ymax = max(h.max(), h0.max())
        ax.text(0.3, ymax * 0.83, "without correction", color="#6B7280", fontsize=17, ha="left", va="bottom")
        print(f"{other}: median non-marker {L.summarize(so)['median_nonmarker']:.3f}")

    top = ymax * 2.3 / 1.78                                     # axes top (scales with the tallest bar)
    ax.set_ylim(0, top)
    ax.set_xlim(LO, HI)
    if np.isfinite(thr):
        ax.plot([thr, thr], [0, ymax * 0.55], color=COL["dark"], lw=1.8, ls="--")
        ax.text(thr + 0.1, ymax * 0.58, "threshold", ha="left", va="bottom", fontsize=17, color=COL["red"],
                linespacing=1.1)
    else:
        note = f"{s['n_cde']:,} genes called"
        if "record" in g:
            note += "\nselected in ≥50% of null draws"
        ax.text(0.97, 0.90, note, transform=ax.transAxes, ha="right", va="top", fontsize=17)
    ax.plot([med, med], [0, ymax * 0.97], color=COL["dark"], lw=2.8)
    ax.text(med - 0.1, ymax * 0.99, f"median of\nnon-markers\n{med:+.2f}".replace("-", "\u2212"), ha="right",
            va="bottom", fontsize=17, color=COL["dark"], linespacing=1.1)
    ax.set_xlabel("mean contrast score across null draws" if "record" in g else "contrast score")
    ax.set_ylabel("genes")
    save(fig, "s22_contrast_hist.png")


if __name__ == "__main__":
    main()
