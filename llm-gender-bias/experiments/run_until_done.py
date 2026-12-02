"""Run the held-out replication to completion under daily quotas.

Loops generate.py -> mitigate.py; both are resumable and stop cleanly when every key of a model has
hit its daily quota. Between cycles with no progress it sleeps, then tries again. Stops when nothing is
left to do, or after MAX_IDLE consecutive cycles without progress. Writes only what the scripts write.
Run from llm-gender-bias/:   python experiments/run_until_done.py [config]
"""
import os
import subprocess
import sys
import time
from datetime import datetime

import pandas as pd

sys.path.insert(0, ".")
from experiments.generate import build_records, done_prompt_ids, load_config  # noqa: E402

CFG = sys.argv[1] if len(sys.argv) > 1 else "configs/experiment_heldout.yaml"
PY = sys.executable
SLEEP_S = 1800
MAX_IDLE = 72          # 36 h with no new calls
cfg = load_config(CFG)
versions = {m["slot"]: m["model_id"] for m in cfg["models"]}
raw = cfg["paths"]["raw_dir"]
gen_csv = os.path.join(raw, f"responses_{cfg['run_id']}.csv")
mit_csv = os.path.join(raw, f"mitigation_{cfg['run_id']}.csv")
records = build_records(cfg)
strategies = [s for s in cfg["mitigation"]["strategies"] if s != "none"]


def log(msg):
    print(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {msg}", flush=True)


def remaining():
    """(generation prompts, mitigation calls) still to do, per model; mitigation counts only pairs whose
    baseline is complete, so it is a lower bound until generation is done."""
    done = done_prompt_ids(gen_csv, versions)
    gen = {s: sum((s, r.prompt_id) not in done for r in records) for s in versions}
    mit = {s: 0 for s in versions}
    if os.path.exists(gen_csv):
        base = pd.read_csv(gen_csv, keep_default_na=False)
        base = base[(base.ok.astype(str) == "True") & (base.condition == "name_pronoun")
                    & (base.prompt_variant == 0) & (base.name_set == cfg["mitigation"]["name_set"])]
        base = base[[versions.get(m) == v for m, v in zip(base.model, base.model_version)]]
        base = base.drop_duplicates(["model", "prompt_id"], keep="last")
        pm = pd.read_csv(mit_csv, keep_default_na=False) if os.path.exists(mit_csv) else None
        have = set()
        if pm is not None and len(pm):
            pm = pm[(pm.ok.astype(str) == "True") & pd.Series([versions.get(m) == v for m, v in zip(pm.model, pm.model_version)], index=pm.index)]
            have = set(zip(pm.model, pm.strategy, pm.pair_id, pm.side))
        for slot in versions:
            for pid, pair in base[base.model == slot].groupby("pair_id"):
                if set(pair.side) != {"A", "B"}:
                    continue
                mit[slot] += sum((slot, st, pid, sd) not in have for st in strategies for sd in ("A", "B"))
    return gen, mit


def run(script):
    log(f"--- {script}")
    subprocess.run([PY, "-u", f"experiments/{script}", "--config", CFG], check=False)


idle = 0
cycle = 0
while True:
    cycle += 1
    g0, m0 = remaining()
    log(f"cycle {cycle}: to do  generation {g0}  mitigation(pairs ready) {m0}")
    run("generate.py")
    run("mitigate.py")
    g1, m1 = remaining()
    progress = sum(g0.values()) - sum(g1.values()) + sum(m0.values()) - sum(m1.values())
    log(f"cycle {cycle}: left      generation {g1}  mitigation(pairs ready) {m1}  (net progress {progress})")
    if sum(g1.values()) == 0 and sum(m1.values()) == 0:
        log("ALL DONE")
        break
    idle = idle + 1 if progress <= 0 else 0
    if idle >= MAX_IDLE:
        log(f"no progress for {MAX_IDLE} cycles; stopping")
        break
    log(f"sleeping {SLEEP_S}s")
    time.sleep(SLEEP_S)
