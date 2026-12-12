#!/usr/bin/env bash
# Regenerate figures used by 20261212-revised.qmd, then render the talk.
# Set PLOT_PYTHON to override the scd-plot environment.
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHON="${PLOT_PYTHON:-/opt/miniconda3/envs/scd-plot/bin/python}"
mkdir -p analysis figures
"$PYTHON" -I -m unittest discover -s scripts -p 'test_crc_revisions.py'

# Use the revised notebook's saved crop and public repeated-draw analysis.
# Historical single-draw diagnostics and non-case-study figures are not regenerated.
for part in t02_pair t02_notebook_clusterde; do
  echo "== $part"
  "$PYTHON" -I "scripts/$part.py"
done

"$PYTHON" -I scripts/export_ggplot_data.py --crc-only
Rscript scripts/plot_talk.R --crc-only
quarto render 20261212-revised.qmd
