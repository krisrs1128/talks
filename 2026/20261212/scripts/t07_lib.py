"""Helpers shared by the T07 scripts (results figures S15, S20-S25, S27, B3). Not a figure script.

Everything reads `analysis/`; nothing is simulated here. `analysis/current.json`
selects the variant and records the pair identity. Readers reject stale pair caches.

The active `notebook_c1` is the public repeated-draw result: contrast is a mean,
selection uses `record >= 0.5`, and there is no threshold on the mean contrast.
`base_c0` / `base_c1` retain single-draw diagnostics (`correct` False / True). T02b may add
names with `pf<N>` (gene prevalence re-filtered to >= N% of pair bins), `df<N>` (null flexibility), a `p37_`
prefix (the 3 vs 7 pair) and a `_seed<k>` suffix (per-seed tables, ignored here).
`describe()` parses these; unknown names fall back to the raw name.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import pandas as pd

from crc_common import ANALYSIS, COL, open_subset, subset_fingerprint
from t01_lib import BIN_UM, BLANK, Lattice
from t02_pair import GROUP1, GROUP2, RES
from crc_palette import cluster_colors

FDR = 0.05
REST_COL = "#E5E7EB"
RETAINED_COL, NAIVE_COL = COL["red"], COL["dark"]


# ---------------------------------------------------------------- analysis files
def current_variant():
    cur = json.loads((ANALYSIS / "current.json").read_text())
    expected = dict(group1=GROUP1, group2=GROUP2, resolution=RES)
    pair = pair_info()
    if any(cur.get(k) != value or pair.get(k) != value for k, value in expected.items()):
        raise ValueError("Stale pair cache: rerun t02_pair.py and t02_notebook_clusterde.py")
    if not cur.get("subset_sha256") or cur["subset_sha256"] != pair.get("subset_sha256") or cur["subset_sha256"] != subset_fingerprint():
        raise ValueError("Stale input cache: rerun t02_pair.py and t02_notebook_clusterde.py")
    return cur["variant"]


def load_genes(variant):
    return pd.read_parquet(ANALYSIS / f"genes_{variant}.parquet").set_index("gene")


def uncorrected_partner(variant):
    """`base_c1` -> `base_c0` if that table exists, else None."""
    if variant.endswith("_c1") and (ANALYSIS / f"genes_{variant[:-1]}0.parquet").exists():
        return variant[:-1] + "0"
    return None


def pair_info():
    return json.loads((ANALYSIS / "pair.json").read_text())


def pair_bin_names():
    return set(pd.read_csv(ANALYSIS / "pair_bins.tsv", sep="\t")["bin"])


def describe(variant):
    """Parse settings; the revised notebook uses a crop-wide 5% filter."""
    v = variant
    d = dict(name=v, df=30, filt="crop 5%" if v.startswith("notebook_") else "historical crop 1%", correct=None, pair=f"{GROUP1}{GROUP2}", seed=None,
             draws="repeated nulls" if v.startswith("notebook_") else "single null")
    if v.startswith("p37_"):
        d["pair"] = "37"
    m = re.search(r"pf(\d+)", v)
    if m:
        d["filt"] = f"pair {m.group(1)}%"
    m = re.search(r"df(\d+)", v)
    if m:
        d["df"] = int(m.group(1))
    m = re.search(r"_c([01])(?:_|$)", v)
    if m:
        d["correct"] = m.group(1) == "1"
    m = re.search(r"_seed(\d+)", v)
    if m:
        d["seed"] = int(m.group(1))
    return d


def all_variants():
    """Variant names of the current talk pair, without per-seed tables, sorted."""
    names = sorted(p.stem[len("genes_"):] for p in ANALYSIS.glob("genes_*.parquet"))
    out = []
    for n in names:
        d = describe(n)
        if d["pair"] == f"{GROUP1}{GROUP2}" and d["seed"] is None and "seed" not in n:
            out.append(n)
    return out


def setting_labels(variants):
    """Short labels that mention only the settings that differ among `variants` (correct always shown)."""
    ds = [describe(v) for v in variants]
    vary = [k for k in ("df", "filt", "draws") if len({d[k] for d in ds}) > 1]
    labels = []
    for d in ds:
        parts = []
        if "df" in vary:
            parts.append(f"df {d['df']}")
        if "filt" in vary:
            parts.append(f"filter {d['filt']}")
        if "draws" in vary:
            parts.append(d["draws"])
        if d["correct"] is not None:
            parts.append("corrected" if d["correct"] else "uncorrected")
        label = ", ".join(parts) if parts else d["name"]
        if "draws" in vary:
            label = label.replace(", corrected", "\ncorrected").replace(", uncorrected", "\nuncorrected")
        labels.append(label)
    return labels


def summarize(g):
    """Counts and calibration numbers from one genes table (the same quantities as analysis/diagnostics.tsv)."""
    tested = g[g["target_pval"].notna()]
    non = tested[tested["target_pval"] > 0.1]
    called = g[g["is_DE"].fillna(False).astype(bool)]
    naive = g["naive_padj"] <= FDR
    naive_up = naive & (g["naive_logfc"] > 0)
    out = dict(
        n_genes=len(g), n_tested=len(tested),
        n_naive_all=int(naive.sum()), n_naive_up=int(naive_up.sum()),
        n_cde=int(len(called)),
        n_cde_and_naive_up=int((g["is_DE"].fillna(False).astype(bool) & naive_up).sum()),
        n_cde_not_naive=int((g["is_DE"].fillna(False).astype(bool) & ~naive).sum()),
        n_naive_up_dropped=int((naive_up & ~g["is_DE"].fillna(False).astype(bool)).sum()),
        n_nonmarker=len(non),
        median_nonmarker=float(non["contrast"].median()) if len(non) else float("nan"),
        frac_neg_nonmarker=float((non["contrast"] < 0).mean()) if len(non) else float("nan"),
        # Majority selection across draws is not a cutoff on the mean contrast.
        threshold=float(called["contrast"].min()) if len(called) and "record" not in g else float("nan"),
    )
    return out


# ---------------------------------------------------------------- bins and counts
def crop_obs():
    return open_subset(backed=True).obs


def read_rows(rows, backed=None):
    """Dense crop counts for row positions, returned in the order given."""
    src = backed if backed is not None else open_subset(backed=True)
    rows = np.asarray(rows)
    order = np.argsort(rows)
    srt = rows[order]
    from scipy.sparse import issparse
    X = src.X[srt, :]
    X = np.asarray(X.toarray() if issparse(X) else X, dtype=np.float32)
    out = np.empty_like(X)
    out[order] = X
    return out


def log_norm(X):
    """counts / (bin total over the retained genes) * 1e4, then log1p."""
    s = X.sum(1, keepdims=True).astype(np.float64)
    s[s == 0] = 1
    return np.log1p(X / s * 1e4).astype(np.float32)


def pair_masks(obs):
    """(in_pair, first_group, second_group) boolean arrays over the crop rows."""
    info = pair_info()
    inp = obs.index.isin(pair_bin_names())
    lab = obs[f"spatialleiden_res={info['resolution']}"].astype(str).to_numpy()
    return inp, inp & (lab == info["group1"]), inp & (lab == info["group2"])


def pair_colors(obs):
    """The same colors as S19, not a separate binary palette."""
    info = pair_info()
    colors = cluster_colors(obs)[str(info["resolution"])]
    return colors[info["group1"]], colors[info["group2"]]


def bh_line(n, alpha=FDR):
    """BH step-up reference in ordinary p-value units (rejections still use padj)."""
    ranks = np.arange(1, n + 1)
    return ranks, alpha * ranks / n


def overlay(ax, lat, values, cmap, vmin, vmax):
    """Expression image on top of whatever is already drawn: NaN bins stay transparent."""
    img = np.ma.masked_invalid(lat.image(values))
    cm = cmap.copy()
    cm.set_bad(alpha=0.0)
    return ax.imshow(img, cmap=cm, vmin=vmin, vmax=vmax, extent=lat.extent, interpolation="nearest")


def base_grey(ax, lat, color="#EEF0F2"):
    """Every bin of the crop in one light grey (so the tissue outline shows)."""
    from matplotlib.colors import to_rgb
    rgb = np.ones(lat.shape + (3,))
    rgb[lat.ri, lat.ci] = np.array(to_rgb(color))
    ax.imshow(rgb, extent=lat.extent, interpolation="nearest")
    ax.set_aspect("equal")
    ax.axis("off")


def pair_bbox(obs, margin=40.0):
    inp, _, _ = pair_masks(obs)
    x, y = obs["x_um"].to_numpy()[inp], obs["y_um"].to_numpy()[inp]
    return x.min() - margin, x.max() + margin, y.max() + margin, y.min() - margin  # xmin, xmax, ybottom, ytop


def symbols(var, ensembl):
    return [var.loc[g, "gene_symbols"] for g in ensembl]
