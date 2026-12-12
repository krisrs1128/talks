"""Rebuild T05 source crops. Sources downloaded at original/native resolution; no upscaling."""
from pathlib import Path
import subprocess
import urllib.request
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures"
TMP = Path("/tmp/t05_rebuild")
TMP.mkdir(exist_ok=True)

def download(url, name):
    path = TMP / name
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req) as response, path.open("wb") as f:
        f.write(response.read())
    return path

def extract(pdf, first, last, prefix):
    subprocess.run(["pdfimages", "-png", "-f", str(first), "-l", str(last), str(ROOT / pdf), str(TMP / prefix)], check=True)
    return sorted(TMP.glob(prefix + "-*.png"))
def save(img, name):
    img.convert("RGB").save(OUT / name, format="PNG", optimize=True)

# Wikimedia scan of Scheme XI. Restrict to the cork plate (figures A and B).
hooke = Image.open(download("https://upload.wikimedia.org/wikipedia/commons/0/0d/Micrographia_Schem_11.jpg", "hooke.jpg"))
save(hooke.crop((70, 170, 1160, 1320)), "s02_hooke_cork.png")
# Janesick et al. Fig. 5b: Xenium transcript dots in/around a cell, from original figure image.
j5 = Image.open(download("https://media.springernature.com/full/springer-static/image/art%3A10.1038%2Fs41467-023-43458-x/MediaObjects/41467_2023_43458_Fig5_HTML.png", "janesick_fig5.png"))
save(j5.crop((930, 0, 1330, 335)), "s03_xenium_example.png")
# ClusterDE Fig. 1 panels c and b from the one native 2245x1949 embedded raster.
cd19 = Image.open(extract("docs/clusterde.pdf", 19, 19, "clusterde19")[0])
save(cd19.crop((965, 0, 2245, 1010)), "s06_clusterde_fig1c_crop.png")
save(cd19.crop((0, 955, 965, 1949)), "s08_clusterde_fig1b_crop.png")
# Software manuscript Fig. 2 embedded image; retain panels B/C including labels.
soft = Image.open(extract("docs/software_manuscript.pdf", 3, 3, "software3")[0])
b = soft.crop((45, 760, 960, 1270))
c = soft.crop((960, 760, 1920, 1270))
canvas = Image.new("RGB", (b.width + c.width, max(b.height, c.height)), "white")
canvas.paste(b, (0, 0)); canvas.paste(c, (b.width, 0))
save(canvas, "s14_benchmark_runtime.png")
# Figure 6 native embedded images from PDF pages 27 and 29; preserve panels a-d as supplied.
figs = [Image.open(p).convert("RGB") for p in extract("docs/clusterde.pdf", 27, 29, "clusterde6")]
# Fit heights by cropping whitespace only, then place both source figures side-by-side without resampling.
canvas = Image.new("RGB", (sum(im.width for im in figs), max(im.height for im in figs)), "white")
x = 0
for im in figs:
    canvas.paste(im, (x, 0)); x += im.width
save(canvas, "b1_clusterde_paper_spatial.png")
