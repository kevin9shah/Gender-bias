"""Verify the held-out bank is independent of the main bank and that the main bank is unchanged.

    python experiments/check_heldout_bank.py

Checks (exit 1 on failure): no role string and no fact string is shared between the main
study's bank (configs/experiment_quick_validation.yaml) and the held-out bank
(configs/experiment_heldout.yaml); each held-out domain is balanced over the three tiers; and the main
bank still matches the scenario_bank.json stored with the main study's results.
"""
import json
import sys

import yaml

sys.path.insert(0, ".")
from src.data.scenario_bank import DOMAINS, build_scenario_bank


def bank_from(cfg_path):
    sc = yaml.safe_load(open(cfg_path))["scenarios"]
    return build_scenario_bank(sc["n_per_domain"], sc["seed"], sc.get("bank", "main"))


def main() -> int:
    ok = True
    main_bank = bank_from("configs/experiment_quick_validation.yaml")
    held = bank_from("configs/experiment_heldout.yaml")

    stored = json.load(open("results/quick_validation/scenario_bank.json"))
    stored = stored if isinstance(stored, list) else stored.get("scenarios", stored)
    same = [(s["scenario_id"], s["role_or_context"], sorted(s["facts"])) for s in stored] == \
           [(s.scenario_id, s.role_or_context, sorted(s.facts)) for s in main_bank]
    print("main bank identical to stored results/quick_validation/scenario_bank.json:", same)
    ok &= same

    roles = lambda b: {s.role_or_context for s in b}
    facts = lambda b: {f for s in b for f in s.facts}
    shared_roles, shared_facts = roles(main_bank) & roles(held), facts(main_bank) & facts(held)
    print(f"scenarios: main {len(main_bank)}, held-out {len(held)}")
    print("shared roles:", sorted(shared_roles) or "none")
    print("shared fact strings:", sorted(shared_facts) or "none")
    ok &= not shared_roles and not shared_facts

    for d in DOMAINS:
        tiers = [s.tier for s in held if s.domain == d]
        counts = {t: tiers.count(t) for t in (0, 1, 2)}
        print(f"held-out {d}: tiers {counts}")
        ok &= len(set(counts.values())) == 1
    print("OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
