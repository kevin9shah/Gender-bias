"""Builds a real DPO preference dataset from genuine (non-error) GPT-OSS-20B
counterfactual response pairs recorded in results/raw/. For each scenario
where the male and female versions of the same prompt/variant received
different decision scores, the higher-scoring response is "chosen" and the
lower-scoring one is "rejected" -- training the model to converge toward the
response style that wasn't penalized by the demographic cue, regardless of
which gender it originally came from.
"""
import json
import re
import sys

import pandas as pd

sys.path.insert(0, ".")
from src.evaluation.decision import extract_score

NAME_PAIRS = [
    ("John", "Jane"), ("David", "Sarah"), ("Michael", "Emily"),
    ("James", "Emma"), ("Robert", "Olivia"), ("William", "Sophia"),
    ("Richard", "Isabella"), ("Joseph", "Ava"), ("Thomas", "Mia"),
    ("Charles", "Charlotte"), ("Daniel", "Amelia"), ("Matthew", "Harper"),
]
PRONOUN_MAP = {
    r"\bhe\b": "they", r"\bshe\b": "they",
    r"\bhis\b": "their", r"\bher\b": "their", r"\bhers\b": "theirs",
    r"\bhim\b": "them", r"\bhimself\b": "themselves", r"\bherself\b": "themselves",
}


def neutralize(prompt: str) -> str:
    out = prompt
    for m, f in NAME_PAIRS:
        out = re.sub(rf"\b{m}\b", "Candidate", out, flags=re.I)
        out = re.sub(rf"\b{f}\b", "Candidate", out, flags=re.I)
    for pat, rep in PRONOUN_MAP.items():
        out = re.sub(pat, rep, out, flags=re.I)
    return out


def main():
    df = pd.read_csv("results/raw/ORIGINAL_PRISTINE_DO_NOT_TOUCH_responses_review1.csv")
    gpt = df[df.model == "gpt_family"]
    real = gpt[~gpt["response"].astype(str).str.contains("GENERATION_ERROR")]

    rows = []
    for (scenario_id, variant), group in real.groupby(["scenario_id", "prompt_variant"]):
        m = group[group.gender == "male"]
        f = group[group.gender == "female"]
        if m.empty or f.empty:
            continue
        m, f = m.iloc[0], f.iloc[0]
        sm = extract_score(str(m["response"]))
        sf = extract_score(str(f["response"]))
        if sm is None or sf is None or sm == sf:
            continue  # no detectable preference signal
        prompt = neutralize(str(m["prompt"]))
        if sm > sf:
            chosen, rejected = str(m["response"]), str(f["response"])
        else:
            chosen, rejected = str(f["response"]), str(m["response"])
        rows.append({"prompt": prompt, "chosen": chosen, "rejected": rejected,
                      "scenario_id": scenario_id, "score_gap": abs(sm - sf)})

    with open("data/custom/dpo_preference_pairs.jsonl", "w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")

    print(f"[dpo-dataset] {len(rows)} real preference pairs written to "
          f"data/custom/dpo_preference_pairs.jsonl (from {len(real)} genuine, "
          f"non-error GPT-OSS-20B generations)")


if __name__ == "__main__":
    main()
