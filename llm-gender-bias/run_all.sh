#!/usr/bin/env bash
# v2 pipeline: one session -> every table and figure in the paper.
# Resumable: if a step stops on rate limits, just run this script again;
# only missing / failed calls are re-requested.
set -e
cd "$(dirname "$0")"
PY=${PY:-.venv/bin/python}
CFG=${CFG:-configs/experiment_v2.yaml}
echo "== 1/4 generation (baseline, stability, null calibration, ablation, repeats) =="
$PY experiments/generate.py --config "$CFG"
echo "== 2/4 mitigation (all scenarios, 4 strategies + no-mitigation) =="
$PY experiments/mitigate.py --config "$CFG"
echo "== 3/4 analysis -> results/v2/{tables,figures,summary.json} =="
$PY experiments/analyze.py --config "$CFG"
echo "== 4/4 pipeline diagram =="
$PY experiments/make_pipeline_figure.py
echo "Done. Copy results/v2/tables/*.tex and results/v2/figures/*.png into the paper (see PAPER_UPDATE.md)."
