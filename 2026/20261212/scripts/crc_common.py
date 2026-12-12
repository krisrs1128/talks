"""Shared helpers for talk figures. Import with:

    import sys; sys.path.insert(0, str(Path(__file__).resolve().parent))
    from crc_common import *

Run scripts with the `scd-plot` environment (it has scdesigner, scdiagnostics,
clusterde_py, scanpy, squidpy, altair, matplotlib):

    /opt/miniconda3/envs/scd-plot/bin/python -I scripts/<name>.py
"""

import os
import hashlib
from pathlib import Path

import numpy as np
from crc_palette import TUMOR_COLOR

TALK = Path(__file__).resolve().parents[1]
FIGURES = TALK / "figures"
ANALYSIS = TALK / "analysis"

# The case-study data live in the collaboration repo; do not copy them here.
CRC_DIR = Path(os.environ.get(
    "CRC_DIR",
    "/Users/krissankaran/Desktop/collaborations/scdesign/scdesigner_examples/15_visium_hd_crc",
))
SUBSET = CRC_DIR / "data/processed/P2CRC_subset.h5ad"  # revised QC crop: 30,000 bins x 1,232 genes
FULL = CRC_DIR / "data/processed/P2CRC_008um.h5ad"     # 545,913 bins x 18,085 genes (8 um bins)

# Palette shared with styles.css (headings #14548C/#11468C, rule #9BBFB2).
COL = dict(navy="#14548C", deep="#11468C", sage="#9BBFB2", red="#C73333",
           grey="#9CA3AF", dark="#1F2937", light="#E5E7EB")
# Binary contrast used throughout: the "interesting" thing is red, context is grey/blue.
TUMOR = {"Tumor": TUMOR_COLOR, "Other": COL["grey"]}
# Okabe-Ito, colorblind safe, for categorical maps (clusters, cell types).
CATEGORICAL = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7",
               "#56B4E9", "#F0E442", "#999999", "#882255", "#44AA99"]


def apply_style():
    """Slide-scale matplotlib defaults: big text, no chartjunk."""
    import matplotlib as mpl
    mpl.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Source Sans 3", "Source Sans Pro", "Helvetica Neue", "Arial", "DejaVu Sans"],
        "font.size": 16, "axes.titlesize": 18, "axes.labelsize": 16,
        "xtick.labelsize": 14, "ytick.labelsize": 14, "legend.fontsize": 14,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.edgecolor": COL["dark"], "axes.labelcolor": COL["dark"],
        "text.color": COL["dark"], "figure.dpi": 100, "savefig.dpi": 200,
        "savefig.bbox": "tight", "savefig.facecolor": "white",
    })


def subset_fingerprint():
    """Detect notebook input changes even when pair labels remain unchanged."""
    with SUBSET.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def open_subset(backed=True):
    """The 30k-bin crop used in the case-study notebook. backed=True keeps X on disk."""
    import anndata
    return anndata.read_h5ad(SUBSET, backed="r" if backed else None)


def save(fig, name, **kw):
    """Write figures/<name> (PNG). Overwrites placeholders."""
    path = FIGURES / name
    fig.savefig(path, **kw)
    print("wrote", path)
    return path


def spatial_scatter(ax, xy, color=None, s=2.0, cmap=None, vmin=None, vmax=None, rasterized=True, **kw):
    """Scatter of bins in tissue coordinates with an equal aspect and no axes."""
    sc = ax.scatter(xy[:, 0], xy[:, 1], c=color, s=s, cmap=cmap, vmin=vmin, vmax=vmax,
                    linewidths=0, rasterized=rasterized, **kw)
    ax.set_aspect("equal"); ax.axis("off")
    return sc
