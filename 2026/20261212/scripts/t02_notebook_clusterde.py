"""Reproduce the reference notebook's public find_markers call (20 null draws).

Keep repeated-draw selection separate from the one-draw diagnostics. The original
notebook and source data are never modified. No parameters are tuned to obtain
fewer calls than Wilcoxon or to force the notebook's historical zero-call claim.
"""
import inspect
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import pandas as pd

from crc_common import ANALYSIS, subset_fingerprint, SUBSET
from t02_pair import GROUP1, GROUP2, RES, load_pair
from t02_clusterde import FDR, SEED, find_markers, naive_table, run_notebook_analysis
from t02_notebook_audit import REFERENCE, audit_notebook, audit_selected_result

VARIANT = "notebook_c1"


def result_table(genes, result):
    """Retain the public repeated-draw selection and mean contrast exactly."""
    out = genes.copy()
    out["target_pval"] = result.target_pval.reindex(out.index)
    out["contrast"] = result.contrast_score.reindex(out.index)
    out["record"] = result.record.reindex(out.index)
    out["is_DE"] = result.is_DE.reindex(out.index).fillna(False).astype(bool)
    out["tested"] = out.target_pval.notna()
    return out.rename_axis("gene").reset_index()


def write_report(diagnostic, audit, pair, result):
    """Keep the short analysis summary synchronized with the active public output."""
    sizes = pair.obs.cluster.value_counts()
    selected = result[result.is_DE]
    rows = ["| Gene | Symbol | Selection frequency | Mean contrast |",
            "|---|---|---:|---:|"]
    for gene, row in selected.iterrows():
        rows.append(f"| {gene} | {pair.var.loc[gene, 'gene_symbols']} | {row.record:g} | {row.contrast_score:g} |")
    report = f"""# CRC results: revised notebook

Reference: `{audit['source']}`. SHA-256: `{audit['sha256']}`.

## Inputs and parameters

- Cell QC: at least 20 counts and 10 expressed genes, before cropping.
- Crop: 30,000 bins nearest to the filtered spatial-coordinate mean plus `[-500, -1600]`, using Chebyshev distance.
- Gene filter: expression in at least 5% of cropped bins (1,232 genes).
- Expression graph: total normalization, log1p, 30 PCs, 15 neighbors.
- Spatial graph: KNN on `spatial_um` (six neighbors by default). Spatial-Leiden resolutions: 0.3, 0.5, 0.8, 1.2. RNG: 42.
- Comparison: clusters 3 and 7 at resolution 1.2, restricted to components touching the other cluster.
- Pair: {pair.n_obs:,} bins ({sizes[GROUP1]:,} in cluster 3, {sizes[GROUP2]:,} in cluster 7).
- Null: `SpatialNegBinCopula(mean_df=30, spatial_cols=("x_um", "y_um"))`, default sample covariance. No Ledoit-Wolf override.
- Public API: `find_markers`, seed 42, FDR 0.05, `correct=True`, {diagnostic['n_rep']} null draws.
- Null clustering: 30 PCs, resolutions `np.linspace(0.01, 1, 21)`, coordinates `x_um`, `y_um`, seed 42.

## Results

Naive two-sided Wilcoxon with BH correction calls {diagnostic['n_naive_calls_notebook']} genes.
Of these, {diagnostic['n_naive_calls_up_in_group1']} have higher expression in cluster 3, the direction tested by ClusterDE.
ClusterDE calls {diagnostic['n_clusterde_calls']} gene(s), using `record >= 0.5`.

{chr(10).join(rows)}

The naive count and all {audit['naive_displayed_rows']} displayed rows match the saved notebook.
The notebook truncates its naive table, so the audit does not verify undisplayed rows against saved output.
The selected ClusterDE identities, target p-values, contrasts, and selection frequencies match the saved output.
The notebook's zero-marker paragraph is stale.

## Figure interpretation

The contrast histogram contains finite mean corrected scores, capped above at 10, with 200 bins.
Nonfinite scores are counted separately. The selected gene has target p-value zero and positive infinite contrast.
This is numerical p-value underflow, not a finite effect-size estimate. No threshold is inferred from mean contrasts.
The expression figure shows `log1p(raw count)` across the entire crop, alongside the tested domains.

## Reproduce

Run `bash scripts/regenerate_crc.sh`.
This updates the public analysis, case-study plots, and `20261212-revised.html`.
The external notebook and source data are read-only inputs.
Initial clustering reproduces exactly from the original CSR counts. If starting from the saved dense crop, convert counts to CSR first.
Dense-input PCA causes small numerical changes that alter graph edges and Leiden labels. The figure pipeline uses the verified saved labels.
See `specs/verifications/CRC-revised-notebook-verify.yaml` for input checks.
`notebook_public.parquet` preserves the public return value. `provenance.json` records input fingerprints and package revisions.
Historical single-draw tables, old verification reports, and the old companion notebook are not used by this pipeline.
"""
    (ANALYSIS / "RESULTS.md").write_text(report)


def main():
    fingerprint = subset_fingerprint()
    sub, positions, _ = load_pair()
    pair = sub[positions].to_memory()
    pair.obs["cluster"] = pair.obs[f"spatialleiden_res={RES}"].astype(str).astype("category")
    genes = naive_table(pair)
    genes.insert(0, "symbol", pair.var.gene_symbols.reindex(genes.index).astype(str))
    prevalence = np.asarray((pair.X > 0).mean(0)).ravel()
    genes["prev_pair"] = pd.Series(prevalence, index=pair.var_names).reindex(genes.index)
    genes["prev_crop"] = (pair.var.n_cells / sub.n_obs).reindex(genes.index)
    audit = audit_notebook(REFERENCE, genes)
    (ANALYSIS / "notebook_comparison.json").write_text(json.dumps(audit, indent=2))
    n_rep = inspect.signature(find_markers).parameters["n_rep"].default
    print(f"Notebook naive output agrees: {audit['naive_marker_count']} calls; "
          f"{audit['naive_displayed_rows']} displayed rows checked", flush=True)
    print(f"Running public find_markers, correct=True, n_rep={n_rep}, seed={SEED}, pair={pair.shape}", flush=True)
    started = time.monotonic()
    result = run_notebook_analysis(pair)
    runtime = time.monotonic() - started
    audit["clusterde_selected_result"] = audit_selected_result(REFERENCE, result)
    (ANALYSIS / "notebook_comparison.json").write_text(json.dumps(audit, indent=2))
    result.to_parquet(ANALYSIS / "notebook_public.parquet")
    out = result_table(genes, result)
    out.to_parquet(ANALYSIS / f"genes_{VARIANT}.parquet", index=False)
    # Validate the public contract before publishing the active variant.
    if not result.is_DE.equals((result.record >= 0.5).rename("is_DE")):
        raise AssertionError("Public find_markers selection differs from record >= 0.5")
    tested = result[result.target_pval.notna()]
    non = tested[tested.target_pval > 0.1].contrast_score
    diagnostic = dict(variant=VARIANT, api="find_markers", n_rep=n_rep, runtime_s=runtime,
                      n_genes_total=len(genes), n_genes_tested=len(result),
                      n_naive_calls_notebook=int((genes.naive_padj <= FDR).sum()),
                      n_naive_calls_up_in_group1=int(((genes.naive_padj <= FDR) & (genes.naive_logfc > 0)).sum()),
                      n_clusterde_calls=int(result.is_DE.sum()), n_nonmarker=len(non),
                      median_contrast_nonmarker=float(non.median()),
                      frac_negative_contrast_nonmarker=float((non < 0).mean()),
                      contrast_definition="mean of corrected contrast scores across null draws",
                      selection_rule="record >= 0.5 (at least half the null draws call the gene)")
    (ANALYSIS / "diagnostics_notebook.json").write_text(json.dumps(diagnostic, indent=2))
    if subset_fingerprint() != fingerprint:
        raise RuntimeError("Source subset changed during analysis; results not activated")
    from t02_clusterde import git, clusterde_py, scdesigner, CLUSTER_KWARGS
    provenance = dict(clusterde_py=git(Path(clusterde_py.__file__).parent),
                      scdesigner=git(Path(scdesigner.__file__).parent),
                      source_subset=str(SUBSET), subset_sha256=fingerprint,
                      group1=GROUP1, group2=GROUP2, resolution=RES,
                      crop_shape=list(sub.shape), pair_shape=list(pair.shape),
                      cluster_kwargs=CLUSTER_KWARGS,
                      simulator="SpatialNegBinCopula(mean_df=30, spatial_cols=('x_um', 'y_um'))",
                      covariance_estimator="default sample covariance (estimator=None)",
                      preprocessing=dict(min_counts=20, min_genes=10, crop_n_bins=30000,
                          crop_center_offset=[-500, -1600], crop_distance="Chebyshev, obsm['spatial']",
                          min_gene_prevalence=0.05, n_pcs=30, n_neighbors=15,
                          spatial_key="spatial_um", resolutions=[0.3, 0.5, 0.8, 1.2], rng=42))
    provenance["notebook_reproduction"] = dict(api="clusterde_py.find_markers", signature=str(inspect.signature(find_markers)),
        n_rep=n_rep, correct=True, seed=SEED, fdr=FDR, runtime_s=runtime,
        reference_notebook=audit["source"], reference_sha256=audit["sha256"],
        successful_saved_reference_result=any(c["has_successful_saved_result"] for c in audit["clusterde_calls"]))
    (ANALYSIS / "provenance.json").write_text(json.dumps(provenance, indent=2))
    (ANALYSIS / "current.json").write_text(json.dumps(dict(
        variant=VARIANT, subset_sha256=fingerprint, group1=GROUP1, group2=GROUP2, resolution=RES,
        api="find_markers", n_rep=n_rep, selection_rule="record >= 0.5"), indent=2))
    write_report(diagnostic, audit, pair, result)
    print(json.dumps(diagnostic, indent=2), flush=True)


if __name__ == "__main__":
    main()
