"""Report the status of every asset in figures/assets.tsv.

    python3 -I scripts/check_assets.py                 # table + summary
    python3 -I scripts/check_assets.py --strict        # exit 1 unless every asset is DONE
    python3 -I scripts/check_assets.py --slide S16     # only one slide

Status: MISSING (no file), PLACEHOLDER (generated stand-in), DONE, or SMALL (done but
narrower than half of the target width: likely blurry on a 1200 px slide).
"""
import csv, sys
from pathlib import Path
from PIL import Image

TALK = Path(__file__).resolve().parents[1]
FIG = TALK / "figures"

def status(row):
    p = FIG / row["file"]
    if not p.exists(): return "MISSING"
    with Image.open(p) as im:
        if im.info.get("Description") == "PLACEHOLDER": return "PLACEHOLDER"
        if im.width < 0.5 * int(row["width"]): return "SMALL"
    return "DONE"

def main():
    only = sys.argv[sys.argv.index("--slide") + 1] if "--slide" in sys.argv else None
    rows = [r for r in csv.DictReader(open(FIG / "assets.tsv"), delimiter="\t") if only in (None, r["slide"])]
    counts = {}
    for r in rows:
        s = status(r); counts[s] = counts.get(s, 0) + 1
        print(f"{s:12} {r['slide']:4} {r['kind']:11} {r['file']}")
    print("\n" + ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())))
    if "--strict" in sys.argv and set(counts) != {"DONE"}: sys.exit(1)

main()
