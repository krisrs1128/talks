"""Legacy Matplotlib draft for S19; current figures are rendered with ggplot2.

Use `export_ggplot_data.py` followed by `Rscript scripts/plot_talk.R` for the talk.
This file remains as a historical/reference implementation and is not in regeneration.

Original scope: spatial-Leiden domains of the CRC crop at four resolutions.

Output: figures/s19_leiden_resolutions.png (2200 x 700).

DATA: 30,000-bin crop of Visium HD sample P2CRC (Oliveira et al. 2025), SUBSET file, obs only.
The domains are the precomputed obs["spatialleiden_res=<r>"] columns (r = 0.3, 0.5, 0.8, 1.2); nothing is
re-clustered here. k in each title is the number of distinct labels in that column.
COLORS: ColorBrewer Paired, matched across resolutions by maximum bin overlap.
The tumor domain remains red even when its numeric label changes. S20 uses the same
mapping for the tested clusters 3 and 7. No legend, no axes; titles show k = K only.

    /opt/miniconda3/envs/scd-plot/bin/python -I scripts/export_ggplot_data.py
    Rscript scripts/plot_talk.R
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import matplotlib.pyplot as plt

import json
from crc_common import ANALYSIS, apply_style, open_subset, save
from crc_palette import cluster_colors, RESOLUTIONS
from t01_lib import Lattice, rgb

RES = RESOLUTIONS


def main():
    apply_style()
    plt.rcParams["savefig.bbox"] = "standard"   # exact 2200 x 700 canvas
    obs = open_subset().obs
    lat = Lattice(obs)
    colors = cluster_colors(obs)
    (ANALYSIS / "cluster_colors.json").write_text(json.dumps(colors, indent=2))
    fig = plt.figure(figsize=(11, 3.5))
    for k, r in enumerate(RES):
        ax = fig.add_axes([k / 4 + 0.008, 0.0, 0.234, 0.88])
        ax.set_anchor("N")
        lab = obs[f"spatialleiden_res={r}"].astype(str).to_numpy()
        lat.show(ax, rgb([colors[r][label] for label in lab]))
        n = len(np.unique(lab))
        ax.set_title(f"k = {n}", pad=4, fontsize=20)
        print(r, n, colors[r])
    save(fig, "s19_leiden_resolutions.png")


main()
