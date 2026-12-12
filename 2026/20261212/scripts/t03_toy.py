"""T03 shared toy simulation for S05 and S07 (clustering creates differences; ClusterDE contrast).

Run via `t03_s05.py`; this module only defines the shared simulation functions.

Settings (all illustrative, chosen once before looking at results; nothing tuned afterwards)
------------------------------------------------------------------------------------------
Data       n = 10,000 cells, G = 500 genes, ONE population (revision 2; first version was n=1000, G=2000 with a
           Ledoit-Wolf null, see figures/credits/t03.md).
           mu_ij = lib_i * base_j * exp(sum_k Z_ik L_jk), counts ~ NegBin(mean mu_ij, dispersion theta_j).
           lib_i  ~ LogNormal(0, 0.25^2)                       (library size)
           base_j ~ Gamma(shape 1.2, scale 1.0) + 0.3           (gene mean; right-skewed)
           theta_j ~ LogUniform(1, 10)                          (size parameter; var = mu + mu^2 / theta)
           Z ~ N(0, I_3) (3 latent factors), L_jk ~ N(0, 0.35^2) for 40% of genes per factor, else 0.
           Factors are shared across genes, so genes are correlated; PCA shows one blob.
Two-pop    Same generator, plus 100 true marker genes (genes 0..99 after a seeded permutation).
data       Half of the cells (random group g) get log fold change +/- LFC on each marker:
           log(mu) += s_j * LFC * g, s_j = +/-1 at random, LFC = 1.0 (natural log, ~2.7x), 100 markers.
           LFC chosen during the original simulation search: smallest value on the grid {0.25 ... 2.0} for which k-means
           recovers the true groups (agreement >= 0.99): 0.25/0.5/0.75 give ~51-54%, 1.0 gives 100%. Cluster
           recovery only; chosen before any ClusterDE output.
p-values   own vectorized Wilcoxon (normal approx., tie + continuity corrected; identical to scipy's asymptotic
           mannwhitneyu), -log10 p computed on the log scale (no floor, no underflow).
Pipeline   (target and null alike) total-count normalize to 1e4, log1p, PCA(10) (sklearn, full SVD),
           KMeans(k=2, n_init=10, random_state=0), per-gene two-sided Wilcoxon rank-sum
           (scipy.stats.mannwhitneyu, asymptotic, tie-corrected) between the two clusters.
Null       scdesigner.simulators.NegBinCopula(mean "~ 1", dispersion "~ 1", copula "~ 1",
           estimator=None (plain sample covariance, NO shrinkage), top_k=None), fit to the target dataset of the same
           row, then .sample(). With n = 10,000 >> G = 500 the sample covariance is well conditioned.
           Torch AND global numpy seeds set before .fit and again before .sample (scdesigner uses np.random.*;
           without the numpy seed two identical runs gave different nulls). The null for row 2 is fit to the two-population data
           (as ClusterDE does: the null has ONE cluster by construction, the fit "~ 1" ignores groups).
Contrast   C_g = -log10 p_target,g - (-log10 p_null,g)  (log-scale values, no floor).
Threshold  smallest t over observed |C| values with (1 + #{C <= -t}) / max(1, #{C >= t}) <= 0.05.
Naive      BH adjusted p (target) <= 0.05.
Seeds      DECLARED BEFORE RUNNING revision 2: data 20261212 (single pop), 20261213 (two-pop); null torch+numpy
           seed 1 (row 1) / 2 (row 2); permutation seed 7. Same seeds as revision 1.
"""
import sys
import numpy as np
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

N_CELLS, N_GENES, N_FACTORS = 10000, 500, 3
N_MARKERS, LFC = 100, 1.0
ALPHA = 0.05


def simulate_counts(seed, markers=False):
    """Returns counts (n x G, int), true marker mask (G,), true group (n,) (zeros if markers False)."""
    rng = np.random.default_rng(seed)
    n, G = N_CELLS, N_GENES
    lib = rng.lognormal(0, 0.25, size=n)
    base = rng.gamma(1.2, 1.0, size=G) + 0.3
    theta = np.exp(rng.uniform(np.log(1), np.log(10), size=G))
    Z = rng.normal(size=(n, N_FACTORS))
    L = rng.normal(0, 0.35, size=(G, N_FACTORS)) * (rng.random((G, N_FACTORS)) < 0.4)
    logmu = np.log(lib)[:, None] + np.log(base)[None, :] + Z @ L.T
    is_marker = np.zeros(G, bool)
    group = np.zeros(n, int)
    if markers:
        is_marker[rng.permutation(G)[:N_MARKERS]] = True
        group = (rng.permutation(n) < n // 2).astype(int)
        sign = rng.choice([-1.0, 1.0], size=G)
        logmu = logmu + (LFC * sign * is_marker)[None, :] * group[:, None]
    mu = np.exp(logmu)
    # NB as gamma-Poisson with size theta
    lam = rng.gamma(theta[None, :], mu / theta[None, :])
    counts = rng.poisson(lam)
    return counts.astype(np.float32), is_marker, group


def lognorm(counts):
    tot = counts.sum(1, keepdims=True)
    return np.log1p(counts / np.maximum(tot, 1) * 1e4)


def pca_kmeans(counts, n_pcs=10, seed=0):
    """Log-normalize, PCA(10), KMeans(2). Returns (X, pcs, labels)."""
    from sklearn.decomposition import PCA
    from sklearn.cluster import KMeans
    X = lognorm(counts)
    pcs = PCA(n_components=n_pcs, svd_solver="full", random_state=seed).fit_transform(X - X.mean(0))
    lab = KMeans(n_clusters=2, n_init=10, random_state=seed).fit_predict(pcs)
    return X, pcs, lab


def wilcoxon_nlp(X, lab):
    """Per-gene two-sided Wilcoxon rank-sum test between lab==0 and lab==1 (normal approximation with tie
    correction and continuity correction, the same as scipy's asymptotic mannwhitneyu).
    Returns (p, nlp) with nlp = -log10 p computed on the log scale, so it does not underflow at n = 10,000.
    (Revision 2 first used scipy's p floored at 1e-300; at n = 10,000 the strongest genes of target AND null all hit
    the floor, contrast = 0, and ClusterDE could find nothing. The log-scale version fixes that numerical artifact.)"""
    from scipy.stats import rankdata
    from scipy.special import log_ndtr
    n1, n2 = int((lab == 0).sum()), int((lab == 1).sum())
    N = n1 + n2
    R = rankdata(X, axis=0)
    U = R[lab == 0].sum(0) - n1 * (n1 + 1) / 2
    ties = np.array([np.sum((c ** 3 - c)) for c in (np.unique(X[:, j], return_counts=True)[1] for j in range(X.shape[1]))])
    var = n1 * n2 / 12 * ((N + 1) - ties / (N * (N - 1)))
    d = np.abs(U - n1 * n2 / 2)
    z = np.maximum(d - 0.5, 0) / np.sqrt(np.maximum(var, 1e-12))
    logp = np.minimum(np.log(2) + log_ndtr(-z), 0.0)
    return np.exp(logp), -logp / np.log(10)


def bh_count(p, alpha=ALPHA):
    """BH-adjusted calls: returns boolean mask of rejections at FDR alpha."""
    G = len(p)
    order = np.argsort(p)
    ps = p[order]
    ok = ps <= alpha * (np.arange(1, G + 1) / G)
    k = np.max(np.nonzero(ok)[0]) + 1 if ok.any() else 0
    mask = np.zeros(G, bool)
    mask[order[:k]] = True
    return mask


def run_pipeline(counts, seed=0):
    X, pcs, lab = pca_kmeans(counts, seed=seed)
    p, nlp = wilcoxon_nlp(X, lab)
    return dict(X=X, pcs=pcs, lab=lab, p=p, nlp=nlp)


def fit_null(counts, torch_seed, estimator=None, top_k=None):
    """Fit scdesigner NegBinCopula (mean ~1) to counts; return one synthetic count matrix (same n, G)."""
    import anndata, torch, pandas as pd
    from scdesigner.simulators import NegBinCopula
    torch.manual_seed(torch_seed)
    np.random.seed(torch_seed)  # scdesigner draws from the global numpy RNG (randomized quantiles, copula samples)
    n, G = counts.shape
    ad = anndata.AnnData(X=counts.copy(),
                         obs=pd.DataFrame(index=[f"c{i}" for i in range(n)]),
                         var=pd.DataFrame(index=[f"g{j}" for j in range(G)]))
    sim = NegBinCopula(mean_formula="~ 1", dispersion_formula="~ 1", copula_formula="~ 1",
                       estimator=estimator, top_k=top_k, device="cpu")
    sim.fit(ad)
    torch.manual_seed(torch_seed + 100)
    np.random.seed(torch_seed + 100)
    syn = sim.sample()
    Y = syn.X
    Y = Y.toarray() if hasattr(Y, "toarray") else np.asarray(Y)
    return Y.astype(np.float32)


def contrast_scores(nlp_target, nlp_null):
    """Contrast = (-log10 p target) - (-log10 p null); inputs are -log10 p values."""
    return nlp_target - nlp_null


def bc_threshold(C, alpha=ALPHA):
    """Smallest t among |C| values with (1 + #{C <= -t}) / max(1, #{C >= t}) <= alpha; inf if none."""
    for t in np.sort(np.unique(np.abs(C[C != 0]))):
        if (1 + np.sum(C <= -t)) / max(1, np.sum(C >= t)) <= alpha:
            return float(t)
    return np.inf
