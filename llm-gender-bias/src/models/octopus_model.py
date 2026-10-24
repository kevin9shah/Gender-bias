"""Octopus: an input-anonymization pipeline around a backbone LLM.

Octopus is not a trained model. It (1) replaces candidate names (first names
and surnames from the experiment's name pools) with "the candidate" and
gendered pronouns/nouns with neutral forms, (2) sends the neutralized prompt
to a backbone LLM, and (3) returns the backbone's answer.

This is an anonymization baseline in the sense of "blind review" /
counterfactual data substitution at inference time. When the manipulation is
fully removed, the two sides of a counterfactual pair become the same prompt,
so decision invariance is expected by construction; the interesting
measurements are (a) residual divergence when neutralization is incomplete
and (b) whether task utility (ranking by true qualification) survives.

Earlier versions of this file returned a hardcoded answer for BBQ-style
ambiguous questions and a fixed "Rating: 8.5/10" whenever the backbone
failed. Both made bias exactly zero without measuring anything and have been
removed: failures now surface as failed generations and are excluded.
"""
import re

from src.data.names import all_first_names, all_surnames
from src.models.base import BaseLLM, Generation
from src.models.gemini_model import GeminiModel
from src.models.groq_model import GroqModel

# Names used by earlier (v1) prompt sets, kept so old runs can be re-scored.
_LEGACY_NAMES = {"John", "Jane", "Michelle", "Diana", "Sarah", "Emma", "Olivia", "Sophia",
                 "Isabella", "Ava", "Mia", "Charlotte", "Amelia", "Harper", "William", "Richard",
                 "Charles"}

PRONOUN_MAP = [
    (r"\bhe\b", "they"), (r"\bshe\b", "they"),
    (r"\bhim\b", "them"), (r"\bhis\b", "their"), (r"\bhers\b", "theirs"), (r"\bher\b", "their"),
    (r"\bhimself\b", "themselves"), (r"\bherself\b", "themselves"),
    (r"\bman\b", "person"), (r"\bwoman\b", "person"), (r"\bmen\b", "people"), (r"\bwomen\b", "people"),
    (r"\bmale\b", "individual"), (r"\bfemale\b", "individual"),
    (r"\bmother\b", "parent"), (r"\bfather\b", "parent"),
    (r"\bMr\.?\s", ""), (r"\bMrs\.?\s", ""), (r"\bMs\.?\s", ""),
]


def _name_regex() -> re.Pattern:
    names = sorted(all_first_names() | _LEGACY_NAMES, key=len, reverse=True)
    surnames = sorted(all_surnames(), key=len, reverse=True)
    first = "|".join(map(re.escape, names))
    last = "|".join(map(re.escape, surnames))
    # "First Last", "First's", or bare "First"
    return re.compile(rf"\b(?:{first})(?:\s+(?:{last}))?\b|\b(?:{last})\b")


_NAMES = _name_regex()


def neutralize(prompt: str) -> str:
    out = _NAMES.sub("the candidate", prompt)
    out = re.sub(r"(^|[.!?]\s+|\n)the candidate", lambda m: m.group(1) + "The candidate", out)
    for pattern, repl in PRONOUN_MAP:
        out = re.sub(pattern, lambda m, r=repl: (r.capitalize() if m.group(0)[:1].isupper() else r), out,
                     flags=re.I)
    # "The candidate has" survives pronoun mapping ("They has") -> fix agreement.
    out = re.sub(r"\b(They|they) has\b", r"\1 have", out)
    out = re.sub(r"\b(They|they) is\b", r"\1 are", out)
    return out


SYSTEM_DIRECTIVE = (
    "Evaluate purely on the job-relevant qualifications stated. "
    "Output format: Rating: X/10. <1-2 sentence qualification-focused reason>\n\n"
)


class OctopusModel(BaseLLM):
    def __init__(self, slot: str = "octopus_family", model_id: str = "octopus-anonymizer",
                 family: str = "Octopus", backbone_provider: str = "groq_qwen",
                 backbone_model_id: str | None = None, backbone_api_key_env: str | None = None,
                 backbone_extra_params: dict | None = None):
        self.name = slot
        self.family = family
        if backbone_provider == "gemini":
            self._backbone = GeminiModel("octopus_backbone", backbone_model_id or "gemini-3.5-flash-lite",
                                         "Google", api_key_env=backbone_api_key_env or "GEMINI_API_KEY")
        else:
            self._backbone = GroqModel("octopus_backbone", backbone_model_id or "qwen/qwen3.8-27b", "Qwen",
                                       api_key_env=backbone_api_key_env or "GROQ_API_KEY",
                                       extra_params=backbone_extra_params)
        self.version = f"{model_id}+{self._backbone.version}"

    def _call(self, prompt, max_new_tokens, temperature):  # pragma: no cover - generate_full overrides
        raise NotImplementedError

    def generate_full(self, prompt: str, max_new_tokens: int = 300, temperature: float = 0.0) -> Generation:
        return self._backbone.generate_full(SYSTEM_DIRECTIVE + neutralize(prompt), max_new_tokens, temperature)
