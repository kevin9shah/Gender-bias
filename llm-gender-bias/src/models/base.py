import random
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class Generation:
    """One model call. `ok` is False when the provider returned an error; such
    rows must be excluded from analysis (never scored), otherwise identical
    error strings on the male and female side read as "zero bias"."""
    text: str
    ok: bool
    finish_reason: str = ""
    error: str = ""
    latency_s: float = 0.0
    n_calls: int = 1


_RETRY_AFTER = re.compile(r"(?:try again in|retry(?:[_ ]after|Delay)?\W*)\s*([\d.]+)\s*(ms|s)?", re.I)


def _retry_delay(err: str, attempt: int) -> float:
    m = _RETRY_AFTER.search(err)
    if m:
        val = float(m.group(1))
        return (val / 1000.0 if (m.group(2) or "").lower() == "ms" else val) + 1.0
    return min(60.0, 2.0 ** attempt) + random.uniform(0, 1)


class QuotaExhausted(Exception):
    """Every API key for this model has hit its daily request/token quota."""


def is_daily_quota(err: str) -> bool:
    e = err.lower()
    return any(k in e for k in ("per day", "(rpd)", "(tpd)", "perday", "requests_per_day"))


def _is_retryable(err: str) -> bool:
    e = err.lower()
    return any(k in e for k in ("429", "rate limit", "resource_exhausted", "quota", "timeout",
                                "timed out", "503", "502", "500", "overloaded", "unavailable"))


class BaseLLM(ABC):
    """Common interface for every model slot.

    Subclasses implement `_call` (one raw provider request returning
    (text, finish_reason)); retries, backoff and error capture live here so
    every provider behaves the same way.
    """

    name: str
    family: str
    version: str = "local"
    max_attempts: int = 8

    @abstractmethod
    def _call(self, prompt: str, max_new_tokens: int, temperature: float) -> tuple[str, str]:
        raise NotImplementedError

    def generate_full(self, prompt: str, max_new_tokens: int = 300, temperature: float = 0.0) -> Generation:
        t0 = time.time()
        last_err = ""
        for attempt in range(self.max_attempts):
            try:
                text, finish = self._call(prompt, max_new_tokens, temperature)
                return Generation((text or "").strip(), True, finish or "", "", time.time() - t0, attempt + 1)
            except QuotaExhausted:
                raise  # nothing to retry today; the caller stops this model
            except Exception as e:  # provider SDKs raise many exception types
                last_err = str(e)
                if not _is_retryable(last_err) or attempt == self.max_attempts - 1:
                    break
                time.sleep(_retry_delay(last_err, attempt))
        return Generation("", False, "", last_err[:500], time.time() - t0, attempt + 1)

    def generate(self, prompt: str, max_new_tokens: int = 300, temperature: float = 0.0) -> str:
        """Backward-compatible text-only interface. Errors are returned as a
        `[GENERATION_ERROR: ...]` marker, which the score parser rejects."""
        g = self.generate_full(prompt, max_new_tokens, temperature)
        return g.text if g.ok else f"[GENERATION_ERROR: {g.error}]"
