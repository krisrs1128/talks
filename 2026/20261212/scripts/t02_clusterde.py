"""Single-draw diagnostics for clusters 3 vs 7 (res 1.2), not the active notebook result.

The full public notebook call is run by t02_notebook_clusterde.py. These diagnostic
settings are the revised notebook's (SpatialNegBinCopula(mean_df=30),
CPU as in the notebook, seed 42, spatial_leiden_two_clusters, fdr 0.05), with no change
to the prevalence filter (that is T02b).  One null draw is fitted and sampled ONCE and
scored twice (correct=False -> base_c0, correct=True -> base_c1) through
clusterde_py.pipeline._score_single_null, which is the body of find_markers_single minus
the construct_null call, so the two variants differ only by the correction.  As a check,
the public find_markers_single(correct=True) is also run (independent fit, same seed).

Writes analysis/genes_base_c{0,1}.parquet, analysis/null_base_c{0,1}.h5ad (git-ignored),
analysis/diagnostics_base.json, analysis/provenance.json.

    /opt/miniconda3/envs/scd-plot/bin/python -I scripts/t02_clusterde.py
"""
import json, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd, scanpy as sc, scipy.sparse as sp
from statsmodels.stats.multitest import multipletests
from crc_common import ANALYSIS
from t02_pair import load_pair, GROUP1, GROUP2, RES

from clusterde_py import find_markers, find_markers_single, spatial_leiden_two_clusters
from clusterde_py.pipeline import _score_single_null
from clusterde_py.null_model import construct_null
from clusterde_py.symmetry import paired_yuen_pvalue
from scdesigner.simulators import SpatialNegBinCopula
import clusterde_py, scdesigner

FDR, SEED = 0.05, 42
CLUSTER_KWARGS = {"seed": SEED, "n_pcs": 30, "resolutions": np.linspace(0.01, 1, 21).tolist(),
                  "coord_cols": ("x_um", "y_um")}


def git(path):
    root = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip()
    h = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    b = subprocess.run(["git", "-C", root, "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True).stdout.strip()
    return dict(root=root, hash=h, branch=b)


def new_sim():
    return SpatialNegBinCopula(mean_df=30, spatial_cols=("x_um", "y_um"))


def run_notebook_analysis(adata_pair):
    """Run the reference notebook's public API, including its repeated-draw defaults.

    Do not replace this with find_markers_single: repeated rejection frequencies
    are part of find_markers' selection rule, not just a plotting diagnostic.
    """
    np.random.seed(SEED)
    return find_markers(
        adata_pair, "cluster", GROUP1, GROUP2, fdr=FDR,
        null_kwargs={"simulator": new_sim(), "seed": SEED},
        cluster_fn=spatial_leiden_two_clusters,
        cluster_kwargs=CLUSTER_KWARGS, correct=True,
    )


def naive_table(adata_pair):
    """Two-sided Wilcoxon on all crop genes; positive logfc means higher in GROUP1."""
    nv = adata_pair.copy(); sc.pp.normalize_total(nv); sc.pp.log1p(nv)
    sc.tl.rank_genes_groups(nv, "cluster", groups=[GROUP2], reference=GROUP1, method="wilcoxon")
    d = sc.get.rank_genes_groups_df(nv, GROUP2).set_index("names")
    # Scanpy reports GROUP2 relative to GROUP1; flip to match ClusterDE's direction.
    return pd.DataFrame({"naive_pval": d.pvals, "naive_padj": d.pvals_adj, "naive_logfc": -d.logfoldchanges})


def diagnostics(name, res, genes, runtime):
    t = res.target_pval.dropna()
    nulls = res.null_pval.reindex(t.index)
    raw = (-np.log10(t) - (-np.log10(nulls)))          # uncorrected contrast
    non = res.index[res.target_pval > 0.1]               # non-marker genes
    cs_non = res.loc[non, "contrast_score"]
    cs_fin = res.contrast_score[np.isfinite(res.contrast_score)]
    h, edges = np.histogram(np.clip(cs_fin, None, 10), bins=200)
    mode = float(0.5 * (edges[h.argmax()] + edges[h.argmax() + 1]))
    nt = genes.loc[res.index]
    return dict(
        variant=name, n_genes_total=int(len(genes)), n_genes_tested=int(len(res)),
        n_naive_calls_notebook=int((genes.naive_padj <= FDR).sum()),
        n_naive_calls_up_in_group1=int(((genes.naive_padj <= FDR) & (genes.naive_logfc > 0)).sum()),
        n_clusterde_calls=int(res.is_DE.sum()),
        n_nonmarker=int(len(non)), median_contrast_nonmarker=float(cs_non.median()),
        mean_contrast_nonmarker=float(cs_non.mean()),
        frac_negative_contrast_nonmarker=float((cs_non < 0).mean()),
        median_raw_contrast_nonmarker=float(raw.loc[non].median()),
        frac_negative_raw_contrast_nonmarker=float((raw.loc[non] < 0).mean()),
        paired_yuen_pvalue=float(paired_yuen_pvalue((-np.log10(t)).to_numpy(), (-np.log10(nulls)).to_numpy())),
        hist_mode=mode, n_contrast_neg=int((res.contrast_score < 0).sum()), n_contrast_pos=int((res.contrast_score > 0).sum()),
        n_called_prev_lt_1pct_pair=int((res.is_DE & (nt.prev_pair < 0.01)).sum()),
        n_called_prev_lt_5pct_pair=int((res.is_DE & (nt.prev_pair < 0.05)).sum()),
        n_naive_calls_prev_lt_1pct_pair=int(((genes.naive_padj <= FDR) & (genes.prev_pair < 0.01)).sum()),
        runtime_s=runtime)


if __name__ == "__main__":
    prov = dict(clusterde_py=git(Path(clusterde_py.__file__).parent), scdesigner=git(Path(scdesigner.__file__).parent))
    prov["clusterde_py_file"] = clusterde_py.__file__
    prov["api"] = ("clusterde_py.pipeline._score_single_null on one construct_null draw (== body of find_markers_single); "
                   f"target p from rank_pvalues(filter_upregulated=True), group1='{GROUP1}' vs reference '{GROUP2}'")
    prov.update(group1=GROUP1, group2=GROUP2, resolution=RES, seed=SEED, fdr=FDR)
    sub, pos, info = load_pair()
    adata_pair = sub[pos].to_memory()
    adata_pair.obs["cluster"] = adata_pair.obs[f"spatialleiden_res={RES}"].astype(str).astype("category")
    print(adata_pair.shape, flush=True)

    # naive (notebook) and prevalence within the pair
    genes = naive_table(adata_pair)
    genes.insert(0, "symbol", adata_pair.var["gene_symbols"].reindex(genes.index).astype(str))
    genes["prev_pair"] = pd.Series((adata_pair.X > 0).mean(0), index=adata_pair.var_names).reindex(genes.index)
    genes["prev_crop"] = (adata_pair.var["n_cells"] / 30000).reindex(genes.index)
    print("naive calls (notebook, BH<=.05):", int((genes.naive_padj <= FDR).sum()), flush=True)

    # one null draw
    np.random.seed(SEED)
    t0 = time.time()
    null = construct_null(adata_pair, new_sim(), seed=SEED)
    t_null = time.time() - t0
    print(f"null fit+sample {t_null:.1f}s", flush=True)

    from clusterde_py.de_pvalues import rank_pvalues
    target = rank_pvalues(adata_pair, "cluster", GROUP1, GROUP2, filter_upregulated=True)
    diag = []
    for name, correct in [("base_c0", False), ("base_c1", True)]:
        t0 = time.time()
        nl = null.copy()
        res = _score_single_null(target, nl, FDR, CLUSTER_KWARGS, "diff", "DS", spatial_leiden_two_clusters, correct)
        dt = time.time() - t0
        out = genes.copy()
        out.insert(0, "gene", out.index)
        out["target_pval"] = res.target_pval.reindex(out.index)
        out["null_pval"] = res.null_pval.reindex(out.index)
        out["contrast"] = res.contrast_score.reindex(out.index)
        out["q"] = res.q_value.reindex(out.index)
        out["is_DE"] = res.is_DE.reindex(out.index).fillna(False).astype(bool)
        out["tested"] = out.target_pval.notna()
        out = out.reset_index(drop=True)
        out.to_parquet(ANALYSIS / f"genes_{name}.parquet", index=False)
        nl.write_h5ad(ANALYSIS / f"null_{name}.h5ad")
        d = diagnostics(name, res, genes.assign(), dt + t_null)
        d.update(null_fit_sample_s=t_null, scoring_s=dt, null_cluster_sizes=nl.obs.null_cluster.value_counts().to_dict())
        diag.append(d); print(json.dumps(d, indent=1), flush=True)

    # check: public API, independent fit, correct=True
    t0 = time.time()
    chk = find_markers_single(adata_pair, "cluster", GROUP1, GROUP2, fdr=FDR,
                              null_kwargs={"simulator": new_sim(), "seed": SEED},
                              cluster_fn=spatial_leiden_two_clusters, cluster_kwargs=CLUSTER_KWARGS, correct=True)
    dchk = diagnostics("check_public_find_markers_single_c1", chk, genes, time.time() - t0)
    diag.append(dchk); print(json.dumps(dchk, indent=1), flush=True)
    chk.to_parquet(ANALYSIS / "check_public_c1.parquet")

    # Reverse direction on the same null, to accompany the two-sided naive count.
    target_rev = rank_pvalues(adata_pair, "cluster", GROUP2, GROUP1, filter_upregulated=True)
    for correct in (False, True):
        name = f"rev{GROUP2}v{GROUP1}_c{int(correct)}"
        res = _score_single_null(target_rev, null.copy(), FDR, CLUSTER_KWARGS, "diff", "DS", spatial_leiden_two_clusters, correct)
        d = diagnostics(name, res, genes, float("nan")); d["note"] = f"genes up in cluster {GROUP2}; same null draw"
        diag.append(d); print(json.dumps(d, indent=1), flush=True)

    (ANALYSIS / "diagnostics_base.json").write_text(json.dumps(diag, indent=2, default=str))
    (ANALYSIS / "provenance.json").write_text(json.dumps(prov, indent=2))
    (ANALYSIS / "current.json").write_text(json.dumps(
        dict(variant="base_c1", group1=GROUP1, group2=GROUP2, resolution=RES), indent=2))
    print(json.dumps(prov, indent=2))
