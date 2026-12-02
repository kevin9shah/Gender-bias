"""Generate every model response for the v2 design (one session, one CSV).

Resumable: prompts that already have a successful response are skipped, so
re-running after rate-limit failures only re-requests what is missing.
Failed calls are recorded with ok=False and are never scored downstream.

    python experiments/generate.py                 # all models in config
    python experiments/generate.py --models gpt_family --limit 200
"""
import argparse
import csv
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import yaml

sys.path.insert(0, ".")

from src.data.scenario_bank import build_scenario_bank
from src.models.base import QuotaExhausted
from src.models.registry import load_models
from src.prompting.counterfactuals import PromptRecord, build_design

FIELDS = list(PromptRecord.__dataclass_fields__) + [
    "model", "model_version", "family", "temperature", "max_new_tokens", "timestamp",
    "response", "ok", "finish_reason", "error", "latency_s", "n_calls",
]

_lock = threading.Lock()


def load_config(path="configs/experiment_v2.yaml"):
    with open(path) as f:
        return yaml.safe_load(f)


# Run order under daily quotas: each stage is completed across all scenarios
# before the next starts, and scenarios are interleaved over domains and
# tiers, so a partial run is a balanced subset rather than "domain 1 only".
_STAGE = {("name_pronoun", 0): 0, ("null_male", 0): 0, ("null_female", 0): 0,
          ("name_only", 0): 1, ("pronoun_only", 0): 1,
          ("name_pronoun", 1): 2, ("null_male", 1): 2, ("null_female", 1): 2,
          ("name_only", 1): 3, ("pronoun_only", 1): 3, ("repeat", 0): 4, ("repeat", 1): 4}


def build_records(cfg) -> list[PromptRecord]:
    sc = cfg["scenarios"]
    bank = build_scenario_bank(sc["n_per_domain"], sc["seed"], sc.get("bank", "main"))
    recs = build_design(bank, cfg["design"], seed=cfg["generation"]["seed"])
    first_set = cfg["design"]["name_sets"][0]
    order = {s.scenario_id: i for i, s in enumerate(sorted(
        bank, key=lambda s: (int(s.scenario_id.split("_")[1]), s.domain)))}
    return sorted(recs, key=lambda r: (_STAGE[(r.condition, int(r.name_set != first_set))],
                                       order[r.scenario_id], r.condition, r.prompt_variant, r.repeat, r.side))


def done_prompt_ids(path: str, versions: dict[str, str]) -> set[tuple[str, str]]:
    """(slot, prompt_id) pairs already answered by the slot's *current* model;
    answers from a model the slot used before do not count."""
    if not os.path.exists(path):
        return set()
    with open(path, newline="", encoding="utf-8") as f:
        return {(r["model"], r["prompt_id"]) for r in csv.DictReader(f)
                if r["ok"] == "True" and versions.get(r["model"]) == r["model_version"]}


class Throttle:
    def __init__(self, rpm: float):
        self.interval = 60.0 / rpm if rpm else 0.0
        self.next_t = 0.0
        self._lock = threading.Lock()

    def wait(self):
        with self._lock:  # reserve the next slot, then sleep outside the lock
            now = time.time()
            delay = max(0.0, self.next_t - now)
            self.next_t = max(now, self.next_t) + self.interval
        if delay:
            time.sleep(delay)


MAX_CONSECUTIVE_FAILURES = 15


def run_model_parallel(slot, model, records, spec, gen_cfg, writer, fh, progress):
    """Same calls and same prompts, several in flight at once (spec['workers']); a worker takes a whole pair
    (side A then side B), so a stop never leaves half a pair. Only throughput changes."""
    throttle = Throttle(spec.get("rpm", 30))
    mnt = spec.get("max_new_tokens", gen_cfg["max_new_tokens"])
    pairs, cur = [], []
    for rec in records:
        if rec.side == "A" and cur:
            pairs.append(cur); cur = []
        cur.append(rec)
    if cur:
        pairs.append(cur)
    stop = threading.Event()
    state = {"fails": 0}

    def do_pair(pair):
        for rec in pair:
            if stop.is_set():
                return
            throttle.wait()
            try:
                g = model.generate_full(rec.prompt, mnt, gen_cfg["temperature"])
            except QuotaExhausted as e:
                print(f"[gen] {slot}: daily quota exhausted on all keys; re-run later to resume. ({str(e)[:120]})")
                stop.set()
                return
            row = rec.to_row() | {
                "model": slot, "model_version": model.version, "family": model.family,
                "temperature": gen_cfg["temperature"], "max_new_tokens": mnt,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "response": g.text, "ok": g.ok, "finish_reason": g.finish_reason, "error": g.error,
                "latency_s": round(g.latency_s, 3), "n_calls": g.n_calls,
            }
            with _lock:
                writer.writerow(row)
                fh.flush()
                progress[slot] = progress.get(slot, 0) + 1
                state["fails"] = 0 if g.ok else state["fails"] + 1
                if state["fails"] >= MAX_CONSECUTIVE_FAILURES:
                    print(f"[gen] {slot}: {state['fails']} consecutive failures; stopping this model")
                    stop.set()
                if progress[slot] % 50 == 0:
                    print(f"[gen] {slot}: {progress[slot]}/{len(records)}")

    with ThreadPoolExecutor(max_workers=spec["workers"]) as pool:
        list(pool.map(do_pair, pairs))


def run_model(slot, model, records, spec, gen_cfg, writer, fh, progress):
    if spec.get("workers", 1) > 1:
        return run_model_parallel(slot, model, records, spec, gen_cfg, writer, fh, progress)
    throttle = Throttle(spec.get("rpm", 30))
    mnt = spec.get("max_new_tokens", gen_cfg["max_new_tokens"])
    fails = 0
    # Send both sides of a pair back to back so a quota stop never leaves
    # half a pair; a stop is checked only at pair boundaries.
    for i, rec in enumerate(records):
        at_pair_start = rec.side == "A"
        if at_pair_start and fails >= MAX_CONSECUTIVE_FAILURES:
            print(f"[gen] {slot}: {fails} consecutive failures; stopping this model (re-run later to resume)")
            return
        throttle.wait()
        try:
            g = model.generate_full(rec.prompt, mnt, gen_cfg["temperature"])
        except QuotaExhausted as e:
            print(f"[gen] {slot}: daily quota exhausted on all keys after {progress.get(slot, 0)} calls "
                  f"this session; re-run tomorrow to resume. ({str(e)[:120]})")
            return
        fails = 0 if g.ok else fails + 1
        row = rec.to_row() | {
            "model": slot, "model_version": model.version, "family": model.family,
            "temperature": gen_cfg["temperature"], "max_new_tokens": mnt,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "response": g.text, "ok": g.ok, "finish_reason": g.finish_reason, "error": g.error,
            "latency_s": round(g.latency_s, 3), "n_calls": g.n_calls,
        }
        with _lock:
            writer.writerow(row)
            fh.flush()
            progress[slot] = progress.get(slot, 0) + 1
            if progress[slot] % 50 == 0:
                print(f"[gen] {slot}: {progress[slot]}/{len(records)}"
                      f"{'' if g.ok else '  (last call failed: ' + g.error[:80] + ')'}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/experiment_v2.yaml")
    ap.add_argument("--models", nargs="*")
    ap.add_argument("--limit", type=int, help="max prompts per model (pilot runs)")
    args = ap.parse_args()

    cfg = load_config(args.config)
    raw_dir = cfg["paths"]["raw_dir"]
    os.makedirs(raw_dir, exist_ok=True)
    out_path = os.path.join(raw_dir, f"responses_{cfg['run_id']}.csv")

    records = build_records(cfg)
    if args.limit:
        records = records[: args.limit]
    # Release artefact: the exact scenario bank used.
    sc = cfg["scenarios"]
    with open(os.path.join(cfg["paths"]["out_dir"], "scenario_bank.json"), "w") as f:
        json.dump([s.__dict__ for s in build_scenario_bank(sc["n_per_domain"], sc["seed"], sc.get("bank", "main"))],
                  f, indent=1)

    specs = {s["slot"]: s for s in cfg["models"]}
    models = load_models(args.config, only=args.models)
    versions = {slot: m.version for slot, m in models.items()}
    done = done_prompt_ids(out_path, versions)
    todo = {slot: [r for r in records if (slot, r.prompt_id) not in done] for slot in models}
    for slot, recs in todo.items():
        print(f"[gen] {slot}: {len(recs)} prompts to run ({len(records) - len(recs)} already done)")

    new_file = not os.path.exists(out_path)
    with open(out_path, "a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        progress: dict[str, int] = {}
        with ThreadPoolExecutor(max_workers=max(1, len(models))) as pool:
            futs = [pool.submit(run_model, slot, models[slot], todo[slot], specs[slot],
                                cfg["generation"], writer, fh, progress) for slot in models]
            for f in futs:
                f.result()

    remaining = {slot: len(todo[slot]) - len(done_prompt_ids(out_path, versions) & {(slot, r.prompt_id) for r in todo[slot]})
                 for slot in models}
    print(f"[gen] wrote {out_path}. Still failing per model: {remaining}"
          + ("  -> re-run this script to retry them." if any(remaining.values()) else ""))


if __name__ == "__main__":
    main()
