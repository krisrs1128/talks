"""Legacy Matplotlib draft for S17; current figures are rendered with ggplot2.

Use `export_ggplot_data.py` followed by `Rscript scripts/plot_talk.R` for the talk.
This file remains as a historical/reference implementation and is not in regeneration.

Original scope: CRC crop, tumor vs rest (left) and coarse cell types (right).

Output: figures/s17_crc_celltypes.png (2200 x 1000).

DATA: the 30,000-bin crop of Visium HD sample P2CRC (Oliveira et al. 2025), SUBSET file, obs only.
LEFT : obs["Periphery"] == "Tumor" -> red, "50 micron" and "Tissue" -> grey (the dataset's own tumor
       annotation; the "50 micron" band around the tumor counts as rest).
RIGHT: obs["UnsupervisedL1"] (the authors' coarse cell types). Tumor keeps the tumor red, Unknown is light
       grey, the other eight types take ColorBrewer Paired colors (red reserved for tumor).
       Colors are assigned in order of abundance, so they are deterministic. No panel titles.
       No legend: each type is labeled at the densest spot of its bins (Fibroblast: center of the biggest
       blob; Tumor: same spot as the left panel (the Periphery mask); scattered types: argmax of a Gaussian-smoothed map, sigma = 6 bins). Neuronal (59 bins, 0.2%) is left unlabeled.
No bin is missing a label in these columns; the 1,862 lattice positions of the crop with no bin stay white.

    /opt/miniconda3/envs/scd-plot/bin/python -I scripts/export_ggplot_data.py
    Rscript scripts/plot_talk.R
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
from scipy.ndimage import distance_transform_edt, gaussian_filter

from crc_common import COL, TUMOR, apply_style, open_subset, save
from t01_lib import Lattice, rgb, scale_bar

from crc_palette import PAIRED, TUMOR_COLOR

TYPE_COLORS = [c for c in PAIRED if c not in (TUMOR_COLOR, "#fb9a99")]
UNKNOWN = "#D1D5DB"
NO_LABEL = {"Neuronal"}


def to_um(lat, shape, i, j):
    left, right, bottom, top = lat.extent
    return left + (j + 0.5) * (right - left) / shape[1], top + (i + 0.5) * (bottom - top) / shape[0]


def peak(lat, mask, how="density", sigma=6):
    """Where to put a direct label (um coordinates).
    "interior": the bin of the mask farthest from any other bin (center of the biggest blob);
    "density": argmax of the mask smoothed with a Gaussian (sigma in bins), for scattered types."""
    img = lat.image(mask.astype(float), fill=0.0)
    if how == "interior":   # pad with zeros so the image border does not count as "inside"
        d = distance_transform_edt(np.pad(img > 0, 1))[1:-1, 1:-1]
    else:
        d = gaussian_filter(img, sigma)
    i, j = np.unravel_index(np.argmax(d), d.shape)
    return to_um(lat, img.shape, i, j)


def main():
    apply_style()
    plt.rcParams["savefig.bbox"] = "standard"   # exact 2200 x 1000 canvas
    obs = open_subset().obs
    lat = Lattice(obs)
    fig = plt.figure(figsize=(11, 5))
    axes = [fig.add_axes([0.0, 0.0, 0.5, 1.0]), fig.add_axes([0.5, 0.0, 0.5, 1.0])]

    left, right, bottom, top = lat.extent

    def view(a):   # same view for both panels; extra room under the map for the scale bar
        a.set_xlim(left, right); a.set_ylim(bottom + 200, top)
    tumor = (obs.Periphery.to_numpy() == "Tumor")
    ax = axes[0]
    lat.show(ax, np.where(tumor[:, None], rgb(TUMOR["Tumor"]), rgb(TUMOR["Other"])))
    view(ax)
    stroke = [pe.withStroke(linewidth=4, foreground="white")]
    for name, m, col, dark in (("Tumor", tumor, TUMOR["Tumor"], True), ("Rest", ~tumor, COL["dark"], False)):
        x, y = peak(lat, m, how="interior")
        ax.text(x, y, name, ha="center", va="center", fontsize=20, fontweight="bold", color=col if dark else col,
                path_effects=stroke)
    scale_bar(ax, right, bottom + 45, 200, fontsize=15, lw=5)

    ax = axes[1]
    types = obs.UnsupervisedL1.astype(str)
    order = [t for t in types.value_counts().index if t not in ("Tumor", "Unknown")]
    colors = {"Tumor": TUMOR_COLOR, "Unknown": UNKNOWN, **dict(zip(order, TYPE_COLORS))}
    lat.show(ax, rgb([colors[t] for t in types]))
    view(ax)
    for t in colors:
        if t in NO_LABEL:
            continue
        if t == "Tumor":   # same spot as the left panel: speckle inside the tumor breaks up the L1 mask
            x, y = peak(lat, tumor, how="interior")
        else:
            x, y = peak(lat, (types == t).to_numpy(), how="interior" if t == "Fibroblast" else "density")
        ax.text(x, y, t.replace(" ", "\n") if t in ("Smooth Muscle", "Intestinal Epithelial") else t, ha="center", va="center", fontsize=15, fontweight="bold",
                color=COL["dark"] if t != "Tumor" else "white",
                path_effects=[pe.withStroke(linewidth=3.5, foreground="white" if t != "Tumor" else TUMOR_COLOR)])
    print({t: int((types == t).sum()) for t in colors}, {t: colors[t] for t in colors})
    save(fig, "s17_crc_celltypes.png")


main()
