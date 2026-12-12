"""Helpers shared by the T01 scripts (CRC descriptive figures). Not a figure script.

Visium HD 8 um bins lie on a square lattice: x_um = 8 * array_col + bx and
y_um = -8 * array_row + by (checked on the crop, |r| = 0.9999). y_um grows downward, as in the
histology image, so the top image row is the smallest y_um, i.e. the largest array_row.
Maps are drawn as images with one pixel per bin (not scatter), so bins tile with no gaps.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
from matplotlib.colors import LinearSegmentedColormap

from crc_common import COL, TUMOR

BIN_UM = 8.0
# Continuous "how much of the thing of interest": context grey -> red (same two colors as TUMOR).
GREY_RED = LinearSegmentedColormap.from_list("grey_red", [TUMOR["Other"], TUMOR["Tumor"]], N=256)
# Gene expression: near-white (zero reads as "nothing") -> red -> dark red.
EXPR = LinearSegmentedColormap.from_list("expr", ["#F3F4F6", "#E9B8B8", COL["red"], "#7A1414"], N=256)
BLANK = (1.0, 1.0, 1.0)


class Lattice:
    """Maps bins to pixels of an image. Build once from an obs frame; reuse for every map."""

    def __init__(self, obs):
        r = obs["array_row"].to_numpy().astype(int)
        c = obs["array_col"].to_numpy().astype(int)
        self.bx = np.median(obs["x_um"].to_numpy() - BIN_UM * c)
        self.by = np.median(obs["y_um"].to_numpy() + BIN_UM * r)
        self.rmax, self.cmin = r.max(), c.min()
        self.shape = (r.max() - r.min() + 1, c.max() - c.min() + 1)
        self.ri, self.ci = self.rmax - r, c - self.cmin
        left = BIN_UM * self.cmin + self.bx - BIN_UM / 2
        top = -BIN_UM * self.rmax + self.by - BIN_UM / 2
        self.extent = (left, left + BIN_UM * self.shape[1],      # left, right
                       top + BIN_UM * self.shape[0], top)        # bottom (larger y_um), top

    def image(self, values, fill=np.nan):
        """values: (n_bins,) floats or (n_bins, 3) RGB rows -> image array."""
        values = np.asarray(values)
        shape = self.shape + values.shape[1:]
        img = np.full(shape, fill, dtype=float)
        img[self.ri, self.ci] = values
        return img

    def show(self, ax, values, cmap=None, vmin=None, vmax=None, **kw):
        """Draw a float map (cmap) or an RGB map. NaN pixels stay white."""
        img = self.image(values, fill=BLANK if np.ndim(values) == 2 else np.nan)
        if img.ndim == 2:
            import matplotlib.pyplot as plt
            cm = (cmap or GREY_RED).copy()
            cm.set_bad("white")
            img = np.ma.masked_invalid(img)
            im = ax.imshow(img, cmap=cm, vmin=vmin, vmax=vmax, extent=self.extent,
                           interpolation="nearest", **kw)
        else:
            im = ax.imshow(img, extent=self.extent, interpolation="nearest", **kw)
        ax.set_aspect("equal"); ax.axis("off")
        return im


def rgb(hex_or_list):
    from matplotlib.colors import to_rgb
    if isinstance(hex_or_list, str):
        return np.array(to_rgb(hex_or_list))
    return np.array([to_rgb(h) for h in hex_or_list])


def scale_bar(ax, x_right, y, length_um=100, fontsize=20, lw=7, color="#1F2937"):
    """Horizontal scale bar, right end at (x_right, y) in data coordinates; label under it."""
    ax.plot([x_right - length_um, x_right], [y, y], color=color, lw=lw,
            solid_capstyle="butt", clip_on=False)
    ax.annotate(f"{length_um} µm", (x_right - length_um / 2, y), xytext=(0, -9),
                textcoords="offset points", ha="center", va="top", fontsize=fontsize,
                color=color, fontweight="bold", annotation_clip=False)
