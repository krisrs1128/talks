"""Prepare plot tables for scripts/plot_talk.R; statistical work stays in Python."""
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.ndimage import distance_transform_edt, gaussian_filter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT / "analysis" / "plot_data"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(HERE))


def write(frame, name):
    frame.to_csv(OUT / name, sep="\t", index=False)


def export_s05():
    import t03_toy as toy
    counts, _, _ = toy.simulate_counts(20261212, markers=False)
    result = toy.run_pipeline(counts)
    X, pcs, lab, p = result["X"], result["pcs"], result["lab"], result["p"]
    points = pd.DataFrame({"pc1": pcs[:, 0], "pc2": pcs[:, 1], "cluster": [f"cluster {x + 1}" for x in lab]})
    points["cluster"] = pd.Categorical(points.cluster, categories=["cluster 1", "cluster 2"])
    c0, c1 = pcs[lab == 0, :2].mean(0), pcs[lab == 1, :2].mean(0)
    mid, normal = (c0 + c1) / 2, (c1 - c0) / np.linalg.norm(c1 - c0)
    direction = np.array([-normal[1], normal[0]])
    t = np.linspace(-80, 80, 100)
    write(points, "s05_pca.tsv")
    write(pd.DataFrame({"x": mid[0] + t * direction[0], "y": mid[1] + t * direction[1]}), "s05_cut.tsv")

    gene = int(np.argmax(result["nlp"]))
    expr = pd.DataFrame({"expression": X[:, gene], "cluster": [f"cluster {x + 1}" for x in lab]})
    write(expr, "s05_expression.tsv")
    write(pd.DataFrame({"p": p}), "s05_pvalues.tsv")
    write(pd.DataFrame({"called": [int(toy.bh_count(p).sum())]}), "s05_counts.tsv")


def contrast_histogram(genes):
    """Notebook histogram: finite contrasts, clipped to [-10, 10], 200 bins.

    Nonfinite scores (including selected genes) are reported separately, never
    silently dropped or substituted with an invented finite score.
    """
    values = genes.contrast.to_numpy()
    finite = np.isfinite(values)
    clipped = np.clip(values[finite], -10, 10)
    total, edges = np.histogram(clipped, bins=200)
    selected, _ = np.histogram(clipped[genes.is_DE.to_numpy(dtype=bool)[finite]], bins=edges)
    hist = pd.DataFrame({"left": edges[:-1], "right": edges[1:],
                         "not_called": total - selected, "called": selected})
    counts = dict(n_finite=int(finite.sum()), n_posinf=int(np.isposinf(values).sum()),
                  n_neginf=int(np.isneginf(values).sum()), n_nan=int(np.isnan(values).sum()),
                  n_selected_nonfinite=int((~finite & genes.is_DE.to_numpy(dtype=bool)).sum()),
                  n_clipped_above=int((values[finite] > 10).sum()),
                  n_clipped_below=int((values[finite] < -10).sum()))
    return hist, counts


def export_crc_maps():
    from crc_common import open_subset, COL
    from crc_palette import PAIRED, TUMOR_COLOR, cluster_colors, RESOLUTIONS
    from t01_lib import Lattice
    import t07_lib as lib

    variant = lib.current_variant()  # reject stale analysis before writing tables
    sub = open_subset()
    obs = sub.obs
    lat = Lattice(obs)
    xy = obs[["x_um", "y_um"]].to_numpy()
    tumor = obs.Periphery.astype(str).to_numpy() == "Tumor"

    def peak(mask, how="density", sigma=6):
        img = lat.image(mask.astype(float), fill=0.0)
        d = distance_transform_edt(np.pad(img > 0, 1))[1:-1, 1:-1] if how == "interior" else gaussian_filter(img, sigma)
        i, j = np.unravel_index(np.argmax(d), d.shape)
        left, right, bottom, top = lat.extent
        return left + (j + .5) * (right - left) / d.shape[1], top + (i + .5) * (bottom - top) / d.shape[0]

    # S17: two maps; labels are data annotations, not plot-generated graphics.
    types = obs.UnsupervisedL1.astype(str)
    order = [x for x in types.value_counts().index if x not in ("Tumor", "Unknown")]
    type_colors = {"Tumor": TUMOR_COLOR, "Unknown": "#D1D5DB"}
    palette = [c for c in PAIRED if c not in (TUMOR_COLOR, "#fb9a99")]
    type_colors.update(dict(zip(order, palette)))
    s17 = pd.DataFrame({"x": xy[:, 0], "y": xy[:, 1], "panel": "Tumor and rest",
                        "label": np.where(tumor, "Tumor", "Rest"),
                        "fill": np.where(tumor, TUMOR_COLOR, "#9CA3AF")})
    s17_types = pd.DataFrame({"x": xy[:, 0], "y": xy[:, 1], "panel": "Cell types",
                              "label": types.to_numpy(), "fill": types.map(type_colors).to_numpy()})
    s17 = pd.concat([s17, s17_types], ignore_index=True)
    labs = []
    for name, mask, panel in [("Tumor", tumor, "Tumor and rest"), ("Rest", ~tumor, "Tumor and rest")]:
        x, y = peak(mask, "interior")
        labs.append({"x": x, "y": y, "label": name, "panel": panel})
    for name in type_colors:
        if name == "Neuronal":
            continue
        mask = tumor if name == "Tumor" else (types.to_numpy() == name)
        x, y = peak(mask, "interior" if name in ("Tumor", "Fibroblast", "Unknown") else "density")
        labs.append({"x": x, "y": y, "label": name, "panel": "Cell types"})
    write(s17, "s17_map.tsv")
    write(pd.DataFrame(labs), "s17_labels.tsv")

    # S19: precomputed Leiden labels at four resolutions, with shared color assignment.
    cm = cluster_colors(obs)
    rows = []
    for res in RESOLUTIONS:
        labels = obs[f"spatialleiden_res={res}"].astype(str).to_numpy()
        k = len(np.unique(labels))
        for (x, y, label) in zip(xy[:, 0], xy[:, 1], labels):
            rows.append((x, y, str(res), label, cm[res][label], k))
    write(pd.DataFrame(rows, columns=["x", "y", "resolution", "cluster", "fill", "k"]), "s19_maps.tsv")

    # S20: map of the tested adjacent components and ranked naive p-values.
    _, first, second = lib.pair_masks(obs)
    info = lib.pair_info()
    colors = np.full(len(obs), "#E5E7EB", dtype=object)
    c1, c2 = lib.pair_colors(obs)
    colors[first], colors[second] = c1, c2
    s20_map = pd.DataFrame({"x": xy[:, 0], "y": xy[:, 1], "fill": colors})
    labels = []
    for mask, name in [(first, info["group1"]), (second, info["group2"])]:
        i, j = np.unravel_index(np.argmax(gaussian_filter(lat.image(mask.astype(float), fill=0.0), sigma=5)), lat.shape)
        left, right, bottom, top = lat.extent
        labels.append({"x": left + (j + .5) * (right-left)/lat.shape[1],
                       "y": top + (i + .5) * (bottom-top)/lat.shape[0], "label": f"cluster {name}"})
    write(s20_map, "s20_map.tsv")
    write(pd.DataFrame(labels), "s20_labels.tsv")
    genes = lib.load_genes(lib.current_variant())
    p = genes.naive_pval.to_numpy()
    called = genes.naive_padj.to_numpy() <= lib.FDR
    order = np.argsort(p, kind="stable")
    rank = np.arange(1, len(p) + 1)
    write(pd.DataFrame({"rank": rank, "p": p[order], "called": called[order],
                        "bh": lib.FDR * rank / len(p)}), "s20_ranked.tsv")

    # S22 histogram bins are computed from exact target values in Python.
    g = lib.load_genes(variant)
    tested = g[g.target_pval.notna()]
    hist, counts = contrast_histogram(tested)
    write(hist, "s22_hist.tsv")
    summary = lib.summarize(g)
    write(pd.DataFrame([{"threshold": summary["threshold"], "median": summary["median_nonmarker"],
                         "n_called": summary["n_cde"], "has_record": "record" in g,
                         "variant": variant, **counts}]), "s22_summary.tsv")

    # Selected-gene expression across the entire crop, alongside the tested domains.
    # Raw counts are log1p-transformed for display only; analysis counts are untouched.
    from scipy.sparse import issparse
    selected = g[g.is_DE]
    if len(selected) != 1:
        raise ValueError(f"Selected-gene slide expects one public call; observed {len(selected)}. Update slide layout.")
    gene = selected.index[0]
    values = sub[:, [gene]].X
    values = values.toarray() if issparse(values) else np.asarray(values)
    write(pd.DataFrame({"x": xy[:, 0], "y": xy[:, 1], "expression": np.log1p(values.ravel()),
                        "gene": gene, "symbol": str(sub.var.loc[gene, "gene_symbols"])}), "s23_expression.tsv")
    write(selected.reset_index(), "s23_selected.tsv")

    # S24: random genes called by the naive test (BH <= FDR) that ClusterDE tested
    # but did not select. Fixed seed keeps the slide reproducible.
    naive_only = g[(g.naive_padj <= lib.FDR) & g.tested & ~g.is_DE]
    pick = naive_only.sample(n=min(4, len(naive_only)), random_state=20261212)
    frames = []
    for gene_id, row in pick.iterrows():
        v = sub[:, [gene_id]].X
        v = v.toarray() if issparse(v) else np.asarray(v)
        frames.append(pd.DataFrame({"x": xy[:, 0], "y": xy[:, 1], "expression": np.log1p(v.ravel()),
                                    "gene": gene_id, "symbol": row.symbol,
                                    "label": f"{row.symbol} (naive FDR {row.naive_padj:.1e})"}))
    write(pd.concat(frames, ignore_index=True), "s24_naive_only.tsv")
    print(f"S24: {len(naive_only)} naive-only tested genes; plotted {list(pick.symbol)}")
    sub.file.close()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--crc-only", action="store_true", help="Leave non-case-study figures unchanged")
    args = parser.parse_args()
    if not args.crc_only:
        export_s05()
    export_crc_maps()
    print(f"Wrote ggplot2 source tables to {OUT}")
