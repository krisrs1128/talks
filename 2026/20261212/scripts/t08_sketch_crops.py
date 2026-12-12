"""Crop hand-drawn sketches from the 2026-12-10 scans into figures/clusterde_sketches/.

Usage (from the talk directory):
    python3 -I scripts/t08_sketch_crops.py SCAN_A.pdf SCAN_B.pdf

SCAN_A: 6-page scan; only page 6 is used (pages 1-3 are another talk).
SCAN_B: 2-page scan; pages 1 and 2 are used.
Boxes are in a 1237 x 1600 preview of the portrait page (page A6 is first turned 180 degrees).
Positive angles rotate counterclockwise to level the handwriting.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

OUT = Path("figures/clusterde_sketches")
CROPS = [
    # name, source, box (preview px), ccw rotation (deg)
    ("transcriptomic_unimodal", "a6", (350, 345, 570, 470), 5),
    ("transcriptomic_bimodal", "a6", (735, 365, 970, 520), 7),
    ("spatial_smooth", "a6", (320, 620, 560, 850), 3),
    ("spatial_boundary", "a6", (680, 635, 935, 895), 4),
    ("observed_clusters", "b1", (35, 960, 290, 1150), 3.4),
    ("fitted_null", "b1", (35, 1185, 305, 1390), 2),
    ("score_comparison", "b2", (15, 100, 330, 390), -2.3),
    ("contrast_tails", "b2", (525, 920, 1015, 1205), 1.4),
    # The scan labels this "FPR(t)"; the label is cropped out and typeset on the slide.
    ("fdr_tail_ratio", "b1", (395, 100, 1105, 575), 2.5),
]


def render(pdf, first, last, prefix, tmp):
    subprocess.run(["pdftoppm", "-r", "300", "-png", "-f", str(first), "-l", str(last),
                    str(pdf), str(Path(tmp) / prefix)], check=True)
    return sorted(Path(tmp).glob(f"{prefix}-*.png"))


def main(pdf_a, pdf_b):
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        (a6,) = render(pdf_a, 6, 6, "a", tmp)
        b1, b2 = render(pdf_b, 1, 2, "b", tmp)
        src = {
            "a6": Image.open(a6).convert("RGB").rotate(180, expand=True),
            "b1": Image.open(b1).convert("RGB"),
            "b2": Image.open(b2).convert("RGB"),
        }
        for name, key, box, angle in CROPS:
            im = src[key]
            sx, sy = im.width / 1237, im.height / 1600
            region = im.crop(tuple(round(v * (sx if i % 2 == 0 else sy)) for i, v in enumerate(box)))
            # lift near-white scan paper to white; keep ink and antialiasing
            region = region.point([min(255, round(v * 255 / 245)) for v in range(256)] * 3)
            region = region.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor="white")
            region = ImageOps.expand(region, border=24, fill="white")
            region.save(OUT / f"{name}.png", dpi=(300, 300), optimize=True)
            print(name, region.size)


if __name__ == "__main__":
    main(*sys.argv[1:3])
