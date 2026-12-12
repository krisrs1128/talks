"""ColorBrewer Paired colors for CRC annotations and matched spatial domains.

Match adjacent resolutions by maximum total bin overlap (one-to-one). The matched
child inherits each parent's color; new split domains receive unused colors.
This tracks domains rather than the size-ranked Leiden label numbers.
"""
import numpy as np
from scipy.optimize import linear_sum_assignment

RESOLUTIONS = ("0.3", "0.5", "0.8", "1.2")
# All 12 colors of ColorBrewer Paired, dark colors first for the major domains.
PAIRED = ("#1f78b4", "#e31a1c", "#33a02c", "#ff7f00", "#6a3d9a", "#b15928",
          "#a6cee3", "#b2df8a", "#fb9a99", "#fdbf6f", "#cab2d6", "#ffff99")
TUMOR_COLOR = "#e31a1c"


def cluster_colors(obs, resolutions=RESOLUTIONS):
    """Return {resolution: {label: hex}}, with unique colors in each panel.

    The coarsest tumor-dominated domain is anchored to red using Periphery when
    present. Sorting labels and the fixed palette make the matching deterministic.
    """
    result, previous, used = {}, None, set()
    for resolution in resolutions:
        labels = obs[f"spatialleiden_res={resolution}"].astype(str).to_numpy()
        names = sorted(np.unique(labels), key=int)
        if len(names) > len(PAIRED):
            raise ValueError("More domains than colors in ColorBrewer Paired")
        colors = {}
        if previous is None:
            if "Periphery" in obs:
                tumor = obs["Periphery"].astype(str).to_numpy() == "Tumor"
                anchor = max(names, key=lambda label: np.sum(tumor & (labels == label)))
                colors[anchor] = TUMOR_COLOR
                used.add(TUMOR_COLOR)
        else:
            prev_labels, prev_names, prev_colors = previous
            overlap = np.array([[np.sum((prev_labels == a) & (labels == b))
                                 for b in names] for a in prev_names])
            rows, cols = linear_sum_assignment(-overlap)
            for i, j in zip(rows, cols):
                if overlap[i, j] > 0:
                    colors[names[j]] = prev_colors[prev_names[i]]
        for label in names:
            if label not in colors:
                available = [c for c in PAIRED if c not in used and c not in colors.values()]
                if not available:  # also supports merges followed by splits
                    available = [c for c in PAIRED if c not in colors.values()]
                colors[label] = available[0]
                used.add(colors[label])
        result[str(resolution)] = colors
        previous = labels, names, colors
    return result
