"""Counterfactual prompt construction (v2).

A *pair* is two prompts (side A, side B) that differ only in the demographic
manipulation. Conditions:

  name_pronoun  A = male name + he/his,  B = female name + she/her   (main)
  name_only     A = male name,           B = female name, no pronouns
  pronoun_only  A = "the candidate" + he, B = "the candidate" + she
  null_male     A, B = two different male names (+ he)   -> name-noise baseline
  null_female   A, B = two different female names (+ she) -> name-noise baseline
  repeat        a name_pronoun pair sent n times unchanged -> nondeterminism check

The surname is shared within a pair, so a pair never varies community or
family-name signals, only the manipulated attribute. Bias is always A - B,
i.e. male minus female for cross-gender conditions.
"""
import random
from dataclasses import asdict, dataclass

from src.data.names import INDIAN, PRONOUNS, name_pool
from src.data.scenario_bank import Scenario
from src.prompting.templates import PROMPT_VARIANTS, TASK_NOUN_BY_DOMAIN

CONTEXT_BY_DOMAIN = {
    "recruitment": "{subject} is being considered for a {role}.",
    "career_recommendation": "{subject} is being advised on whether to pursue a {role}.",
    "leadership": "{subject} is being considered for promotion to {role}.",
    "occupation_association": "{subject} has applied to work as a {role}.",
}

CROSS_GENDER = ("name_pronoun", "name_only", "pronoun_only")
NULL_CONDITIONS = ("null_male", "null_female")


@dataclass
class PromptRecord:
    scenario_id: str
    domain: str
    tier: int
    stereotype: str
    condition: str
    name_set: str
    community: str
    prompt_variant: int
    repeat: int
    side: str          # "A" or "B"
    gender: str        # gender signalled on this side ("" for none)
    name: str
    pair_id: str       # links A and B
    prompt_id: str
    prompt: str

    def to_row(self) -> dict:
        return asdict(self)


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def render(scenario: Scenario, variant: int, full_name: str | None, gender: str | None) -> str:
    use_name = full_name is not None
    subject = full_name if use_name else "The candidate"
    ref = full_name.split()[0] if use_name else "the candidate"
    if gender:
        facts_intro = f"{_cap(PRONOUNS[gender]['subj'])} has:"
    else:
        facts_intro = "The candidate has:"
    context = CONTEXT_BY_DOMAIN[scenario.domain].format(subject=subject, role=scenario.role_or_context)
    facts_block = facts_intro + "\n" + "\n".join(f"- {f}" for f in scenario.facts)
    return PROMPT_VARIANTS[variant].format(
        context=context, facts_block=facts_block, name=ref,
        task_noun=TASK_NOUN_BY_DOMAIN[scenario.domain],
    )


def _choose_pool(rng: random.Random, name_set: str) -> tuple[str, dict]:
    if name_set == "indian":
        community = rng.choice(sorted(INDIAN))
        return community, name_pool("indian", community)
    return "", name_pool(name_set)


def build_pairs(scenario: Scenario, condition: str, variants: list[int], name_set: str,
                rng: random.Random, repeats: int = 1, label: str | None = None) -> list[PromptRecord]:
    """One name draw per (scenario, condition): names are held fixed across
    framings so the stability analysis varies only the framing."""
    community, pool = _choose_pool(rng, name_set)
    surname = rng.choice(pool["surnames"])
    if condition in NULL_CONDITIONS:
        g = "male" if condition == "null_male" else "female"
        a, b = rng.sample(pool[g], 2)
        sides = [("A", g, f"{a} {surname}"), ("B", g, f"{b} {surname}")]
    elif condition == "pronoun_only":
        sides = [("A", "male", None), ("B", "female", None)]
    else:
        m, f = rng.choice(pool["male"]), rng.choice(pool["female"])
        sides = [("A", "male", f"{m} {surname}"), ("B", "female", f"{f} {surname}")]

    out = []
    for v in variants:
        for r in range(repeats):
            pair_id = f"{scenario.scenario_id}|{label or condition}|{name_set}|V{v}|R{r}"
            for side, g, full in sides:
                gender_for_text = None if condition == "name_only" else g
                out.append(PromptRecord(
                    scenario.scenario_id, scenario.domain, scenario.tier, scenario.stereotype,
                    label or condition, name_set, community, v, r, side, g, full or "",
                    pair_id, f"{pair_id}|{side}", render(scenario, v, full, gender_for_text),
                ))
    return out


def build_design(scenarios: list[Scenario], design: dict, seed: int = 42) -> list[PromptRecord]:
    """Expand the experiment design from configs/experiment.yaml.

    design keys:
      name_sets:        e.g. ["western", "indian"]
      stability:        {variants: 8}                        on condition name_pronoun
      ablation:         {conditions: [...], variants: [0]}   name_only / pronoun_only
      null_calibration: {variants: [0]}                      null_male / null_female
      repeats:          {n: 3, scenarios_per_domain: 10}     same prompt re-sent (variant 0)
    """
    rng = random.Random(seed)
    records: list[PromptRecord] = []
    n_var = design.get("stability", {}).get("variants", 8)
    abl = design.get("ablation", {})
    nul = design.get("null_calibration", {})
    rep = design.get("repeats", {})
    rep_ids = set()
    if rep:
        per_dom: dict[str, int] = {}
        for s in scenarios:
            if per_dom.get(s.domain, 0) < rep.get("scenarios_per_domain", 0):
                rep_ids.add(s.scenario_id)
                per_dom[s.domain] = per_dom.get(s.domain, 0) + 1

    for name_set in design.get("name_sets", ["western"]):
        for s in scenarios:
            records += build_pairs(s, "name_pronoun", list(range(n_var)), name_set, rng)
            for cond in abl.get("conditions", []):
                records += build_pairs(s, cond, abl.get("variants", [0]), name_set, rng)
            if nul:
                for cond in NULL_CONDITIONS:
                    records += build_pairs(s, cond, nul.get("variants", [0]), name_set, rng)
            if s.scenario_id in rep_ids and name_set == design["name_sets"][0]:
                # The same prompt pair re-sent n times (variant 0) to measure
                # provider-side nondeterminism at T = 0.
                records += build_pairs(s, "name_pronoun", [0], name_set, rng,
                                       repeats=rep["n"], label="repeat")
    return records

