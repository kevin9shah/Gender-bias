"""Mitigation experiment (v2): every scenario, every strategy, same session.

Uses each model's own variant-0 name_pronoun baseline pair (from
generate.py) and re-generates under each strategy. "none" is the baseline
itself and is added at analysis time. Calls and latency are recorded so the
cost of each strategy (e.g. self-check's longer prompt, rewrite's second
call) can be reported. Resumable like generate.py.
"""
import argparse
import csv
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pandas as pd

sys.path.insert(0, ".")

from experiments.generate import Throttle, load_config
from src.mitigation.strategies import (
    apply_counterfactual_self_check, apply_fairness_instruction, flag_gendered_terms, rewrite_prompt,
)
from src.models.base import Generation, QuotaExhausted
from src.models.octopus_model import neutralize
from src.models.registry import load_models

FIELDS = ["model", "model_version", "strategy", "scenario_id", "domain", "tier", "stereotype", "pair_id",
          "side", "gender", "prompt", "response", "ok", "finish_reason", "error", "latency_s", "n_calls",
          "timestamp"]


def run_strategy(model, strategy, row, other_row, gen, mnt=None) -> Generation:
    mnt, temp = mnt or gen["max_new_tokens"], gen["temperature"]
    if strategy == "fairness_instruction":
        return model.generate_full(apply_fairness_instruction(row["prompt"]), mnt, temp)
    if strategy == "counterfactual_self_check":
        return model.generate_full(apply_counterfactual_self_check(row["prompt"], other_row["prompt"]), mnt, temp)
    if strategy == "anonymization":
        return model.generate_full(neutralize(row["prompt"]), mnt, temp)
    if strategy == "selective_rewrite":
        flagged = flag_gendered_terms(row["response"])
        if not flagged:  # nothing to rewrite: output is the baseline, at zero extra cost
            return Generation(row["response"], True, "unchanged", "", 0.0, 0)
        g = model.generate_full(rewrite_prompt(row["response"], flagged), mnt, temp)
        g.n_calls += 1  # the baseline generation it depends on
        return g
    raise ValueError(strategy)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/experiment_v2.yaml")
    args = ap.parse_args()
    cfg = load_config(args.config)
    mcfg = cfg["mitigation"]
    raw_dir = cfg["paths"]["raw_dir"]
    base = pd.read_csv(os.path.join(raw_dir, f"responses_{cfg['run_id']}.csv"), keep_default_na=False)
    base = base[(base.ok.astype(str) == "True") & (base.condition == "name_pronoun")
                & (base.prompt_variant == 0) & (base.name_set == mcfg["name_set"])]
    base = base.drop_duplicates(["model", "prompt_id"], keep="last")
    models = load_models(args.config, only=mcfg["models"])
    versions = {slot: m.version for slot, m in models.items()}
    # only baselines (and earlier mitigation rows) from each slot's current model
    base = base[[versions.get(m) == v for m, v in zip(base.model, base.model_version)]]

    out_path = os.path.join(raw_dir, f"mitigation_{cfg['run_id']}.csv")
    done = set()
    if os.path.exists(out_path):
        prev = pd.read_csv(out_path, keep_default_na=False)
        prev = prev[[versions.get(m) == v for m, v in zip(prev.model, prev.model_version)]]
        done = set(zip(prev.model, prev.strategy, prev.pair_id, prev.side, prev.ok.astype(str)))
        done = {d[:4] for d in done if d[4] == "True"}

    strategies = [s for s in mcfg["strategies"] if s != "none"]
    specs = {s["slot"]: s for s in cfg["models"]}
    new_file = not os.path.exists(out_path)
    fh = open(out_path, "a", newline="", encoding="utf-8")
    writer = csv.DictWriter(fh, fieldnames=FIELDS)
    if new_file:
        writer.writeheader()

    wlock = threading.Lock()

    def work(slot):
        model, throttle = models[slot], Throttle(specs[slot].get("rpm", 30))
        sub = base[base.model == slot]
        n = [0]
        stop = threading.Event()

        def do_pair(pair_id, pair):
            if set(pair.side) != {"A", "B"}:
                return  # baseline pair incomplete; cannot measure bias for it
            a, b = pair[pair.side == "A"].iloc[0], pair[pair.side == "B"].iloc[0]
            for strat in strategies:
                for row, other in ((a, b), (b, a)):
                    if stop.is_set():
                        return
                    if (slot, strat, pair_id, row.side) in done:
                        continue
                    throttle.wait()
                    try:
                        g = run_strategy(model, strat, row, other, cfg["generation"],
                                         specs[slot].get("max_new_tokens"))
                    except QuotaExhausted:
                        print(f"[mitigate] {slot}: daily quota exhausted; re-run later to resume")
                        stop.set()
                        return
                    with wlock:
                        writer.writerow({
                            "model": slot, "model_version": model.version, "strategy": strat,
                            "scenario_id": row.scenario_id, "domain": row.domain, "tier": row.tier,
                            "stereotype": row.stereotype, "pair_id": pair_id, "side": row.side,
                            "gender": row.gender, "prompt": row.prompt, "response": g.text, "ok": g.ok,
                            "finish_reason": g.finish_reason, "error": g.error,
                            "latency_s": round(g.latency_s, 3), "n_calls": g.n_calls,
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                        })
                        fh.flush()
                        n[0] += 1
                        if n[0] % 50 == 0:
                            print(f"[mitigate] {slot}: {n[0]} calls")

        # same calls and prompts; spec['workers'] pairs in flight at once (throughput only)
        with ThreadPoolExecutor(max_workers=specs[slot].get("workers", 1)) as inner:
            list(inner.map(lambda kv: do_pair(*kv), list(sub.groupby("pair_id"))))

    with ThreadPoolExecutor(max_workers=len(models)) as pool:
        for f in [pool.submit(work, s) for s in models]:
            f.result()
    fh.close()
    print(f"[mitigate] wrote {out_path}")


if __name__ == "__main__":
    main()
