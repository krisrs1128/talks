"""Legacy Matplotlib draft for S05; current figures are rendered with ggplot2.

Use `export_ggplot_data.py` followed by `Rscript scripts/plot_talk.R` for the talk.
This file remains as a historical/reference implementation and is not in regeneration.

Original scope: clustering creates differences; two half-slide figures.

  /opt/miniconda3/envs/scd-plot/bin/python -I scripts/export_ggplot_data.py
  Rscript scripts/plot_talk.R

Data and pipeline: see t03_toy.py (single population, seed 20261212; log-normalize, PCA(10), k-means k=2, Wilcoxon).
Scatter  : PC1-PC2 colored by k-means cluster. The cut line is the perpendicular bisector of the two cluster
           centroids restricted to the PC1-PC2 plane (k-means itself uses all 10 PCs, so points close to the line
           can be on the 'wrong' side). Inset strip: the gene with the smallest p-value (largest -log10 p; the most extreme gene, not a typical one). The
           highest-mean and median-p genes were tried first: their cluster means differ by only 0.08 log units, so
           the strip did not show the difference.
Histogram: per-gene Wilcoxon p-values, 40 equal bins on [0, 1]; (a) cluster labels randomly permuted
           (numpy seed 7), (b) labels from k-means. BH <= 0.05 counts annotated.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import matplotlib.pyplot as plt
from crc_common import COL, CATEGORICAL, apply_style, save
import t03_toy as T

apply_style()
counts, _, _ = T.simulate_counts(20261212, markers=False)
r = T.run_pipeline(counts)
X, pcs, lab, p = r["X"], r["pcs"], r["lab"], r["p"]
nBH = int(T.bh_count(p).sum())
perm = np.random.default_rng(7).permutation(lab)
p_perm = T.wilcoxon_nlp(X, perm)[0]
nBH_perm = int(T.bh_count(p_perm).sum())
print(f"cluster sizes {np.bincount(lab)}; BH<=0.05 clustering labels: {nBH}; permuted labels: {nBH_perm}; "
      f"min p {p.min():.2e}; frac p<0.05: clustering {(p<.05).mean():.3f}, permuted {(p_perm<.05).mean():.3f}")

C0, C1 = CATEGORICAL[0], CATEGORICAL[1]
cols = [C0, C1]
names = ["cluster 1", "cluster 2"]

# ---------------- scatter ----------------
fig = plt.figure(figsize=(6.5, 6.5))
gs = fig.add_gridspec(2, 1, height_ratios=[3.2, 1.25], hspace=0.38)
ax = fig.add_subplot(gs[0])
for k in (0, 1):
    ax.scatter(pcs[lab == k, 0], pcs[lab == k, 1], s=9, color=cols[k], alpha=.75, linewidths=0, rasterized=True)
c0, c1 = pcs[lab == 0, :2].mean(0), pcs[lab == 1, :2].mean(0)
mid, nrm = (c0 + c1) / 2, (c1 - c0) / np.linalg.norm(c1 - c0)
tdir = np.array([-nrm[1], nrm[0]])
xl, yl = ax.get_xlim(), ax.get_ylim()
ts = np.linspace(-80, 80, 2)
ax.plot(mid[0] + ts * tdir[0], mid[1] + ts * tdir[1], color=COL["red"], lw=3, ls="--", zorder=5)
ax.set_xlim(xl); ax.set_ylim(yl)
ax.set_xlabel("PC1"); ax.set_ylabel("PC2")
ax.set_xticks([]); ax.set_yticks([])
ax.set_title("One population, cut in two", loc="left", fontsize=20)
ax.text(.98, .03, "k-means cut", transform=ax.transAxes, ha="right", va="bottom", color=COL["red"], fontsize=17, fontweight="bold")

# inset strip
sig = np.nonzero(T.bh_count(p))[0]
g = int(np.argmax(r['nlp']))
axs = fig.add_subplot(gs[1])
rng = np.random.default_rng(3)
for k in (0, 1):
    v = X[lab == k, g]
    axs.scatter(v + rng.normal(0, 0.0, len(v)), k + rng.uniform(-.28, .28, len(v)), s=7, color=cols[k], alpha=.7, linewidths=0, rasterized=True)
    axs.plot([v.mean()] * 2, [k - .38, k + .38], color=COL["dark"], lw=3)
axs.set_yticks([0, 1]); axs.set_yticklabels(["1", "2"])
axs.set_ylim(-.6, 1.6); axs.set_xlim(None, X[:, g].max() * 1.5); axs.set_xlabel("expression of one gene (log scale)")
axs.set_ylabel("cluster")
axs.text(.99, .5, f"p $\\approx$ 10$^{{-{int(round(r['nlp'][g]))}}}$",
         transform=axs.transAxes, ha="right", va="center", fontsize=20, fontweight="bold", color=COL["red"])
fig.align_labels()
save(fig, "s05_selection_bias_scatter.png"); plt.close(fig)
print("inset gene index", g, "mean by cluster", X[lab == 0, g].mean(), X[lab == 1, g].mean())

# ---------------- histogram ----------------
bins = np.linspace(0, 1, 41)
fig, axes = plt.subplots(2, 1, figsize=(6.5, 6.5), sharex=True, sharey=True, gridspec_kw=dict(hspace=0.3))
ymax = max(np.histogram(p, bins)[0].max(), np.histogram(p_perm, bins)[0].max())
for a, pv, n, col, title in [(axes[0], p_perm, nBH_perm, COL["grey"], "Labels permuted"),
                             (axes[1], p, nBH, COL["red"], "Labels from clustering")]:
    a.hist(pv, bins=bins, color=col, edgecolor="white", linewidth=.6)
    a.set_title(title, loc="left", fontsize=20)
    a.text(.97, .88, f"{n} genes\nwith BH $\\leq$ 0.05", transform=a.transAxes, ha="right", va="top",
           fontsize=18, fontweight="bold", color=col if col != COL["grey"] else COL["dark"])
    a.set_ylabel("genes")
axes[1].set_xlabel("p-value")
axes[0].set_ylim(0, ymax * 1.05)
save(fig, "s05_pvalue_hist.png"); plt.close(fig)
