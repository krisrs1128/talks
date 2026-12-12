"""T02a step 2: define the cluster pair and tabulate its composition.

Pair: spatialleiden_res=1.2 clusters "3" vs "7" in the 30,000-bin crop, restricted to
the connected components of each cluster that touch the other cluster (the notebook's
filter).  Writes analysis/pair.json and analysis/pair_bins.tsv (obs names of the pair
bins, so later scripts and the notebook use the same rows).

    /opt/miniconda3/envs/scd-plot/bin/python -I scripts/t02_pair.py
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
from scipy.sparse.csgraph import connected_components
from crc_common import ANALYSIS, SUBSET, open_subset, subset_fingerprint

RES, GROUP1, GROUP2 = 1.2, "3", "7"


def load_pair():
    """Return (adata_subset_backed, pair row positions, component diagnostics)."""
    sub = open_subset(backed=True)
    labels = sub.obs[f"spatialleiden_res={RES}"].astype(str).to_numpy()
    A = sub.obsp["spatial_connectivities"]
    A = A.maximum(A.T).tocsr()
    idx1, idx2 = np.where(labels == GROUP1)[0], np.where(labels == GROUP2)[0]
    n1, comp1 = connected_components(A[idx1][:, idx1], directed=False)
    n2, comp2 = connected_components(A[idx2][:, idx2], directed=False)
    row, col = A[idx1][:, idx2].nonzero()
    pairs = np.unique(np.column_stack([comp1[row], comp2[col]]), axis=0)
    keep1 = idx1[np.isin(comp1, pairs[:, 0])]
    keep2 = idx2[np.isin(comp2, pairs[:, 1])]
    if not len(keep1) or not len(keep2):
        raise ValueError(f"Clusters {GROUP1} and {GROUP2} have no adjacent components")
    pos = np.sort(np.concatenate([keep1, keep2]))
    info = dict(n_cluster1=len(idx1), n_cluster2=len(idx2), n_components_1=int(n1), n_components_2=int(n2),
                n_adjacent_component_pairs=int(len(pairs)), n_kept_1=len(keep1), n_kept_2=len(keep2))
    return sub, pos, info


if __name__ == "__main__":
    sub, pos, info = load_pair()
    obs = sub.obs.iloc[pos].copy()
    obs["cluster"] = obs[f"spatialleiden_res={RES}"].astype(str)
    comp = {}
    for col in ["Periphery", "UnsupervisedL1"]:
        comp[col] = {g: obs.loc[obs.cluster == g, col].astype(str).value_counts().to_dict() for g in (GROUP1, GROUP2)}
    # fraction tumor per group, for the verdict
    frac = {g: float((obs.loc[obs.cluster == g, "Periphery"].astype(str) == "Tumor").mean()) for g in (GROUP1, GROUP2)}
    # same table over the whole cluster (crop-wide), not just the kept components
    labs = sub.obs[f"spatialleiden_res={RES}"].astype(str)
    comp_all = {col: {g: sub.obs.loc[labs == g, col].astype(str).value_counts().to_dict() for g in (GROUP1, GROUP2)}
                for col in ["Periphery", "UnsupervisedL1"]}
    out = dict(subset_sha256=subset_fingerprint(), source_subset=str(SUBSET),
               resolution=RES, group1=GROUP1, group2=GROUP2, n_bins=int(len(pos)),
               n_bins_group={g: int((obs.cluster == g).sum()) for g in (GROUP1, GROUP2)},
               tumor_fraction_by_group=frac, composition_pair=comp, composition_whole_clusters=comp_all,
               crop_n_bins=int(sub.n_obs), crop_n_genes=int(sub.n_vars), **info)
    (ANALYSIS / "pair.json").write_text(json.dumps(out, indent=2))
    pd.Series(obs.index).to_csv(ANALYSIS / "pair_bins.tsv", sep="\t", index=False, header=["bin"])
    print(json.dumps(out, indent=2))
