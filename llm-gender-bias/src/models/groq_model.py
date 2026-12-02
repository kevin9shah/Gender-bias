import os
import threading

from groq import Groq

from src.models.base import BaseLLM, QuotaExhausted, is_daily_quota


class GroqModel(BaseLLM):
    """api_key_env may be one env-var name or a list. Calls are spread round-robin over the keys that still
    have daily quota (each key has its own per-minute allowance); a key that hits its daily quota is dropped,
    and QuotaExhausted is raised once every key is spent (so the generator can stop cleanly and resume)."""

    def __init__(self, slot: str, model_id: str, family: str, api_key_env="GROQ_API_KEY",
                 extra_params: dict | None = None):
        self.name = slot
        self.family = family
        self.version = model_id
        envs = [api_key_env] if isinstance(api_key_env, str) else list(api_key_env)
        keys = [os.environ.get(e) for e in envs if os.environ.get(e)]
        if not keys:
            raise RuntimeError(f"{envs} not set (check .env)")
        self._clients = [Groq(api_key=k) for k in keys]
        self._dead: set[int] = set()
        self._rr = 0
        self._lock = threading.Lock()
        self._model_id = model_id
        # e.g. {"reasoning_effort": "none"} for Qwen -- some reasoning models
        # burn the whole max_tokens budget on hidden thinking otherwise,
        # leaving zero room for the actual answer.
        self._extra_params = extra_params or {}

    def _pick(self, err=""):
        with self._lock:
            live = [i for i in range(len(self._clients)) if i not in self._dead]
            if not live:
                raise QuotaExhausted(err or "all keys out of daily quota")
            self._rr += 1
            return live[self._rr % len(live)]

    def _call(self, prompt, max_new_tokens, temperature):
        err = ""
        while True:
            i = self._pick(err)
            try:
                resp = self._clients[i].chat.completions.create(
                    model=self._model_id,
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=max_new_tokens,
                    temperature=temperature,
                    reasoning_format="hidden",
                    **self._extra_params,
                )
                choice = resp.choices[0]
                return choice.message.content or "", str(choice.finish_reason or "")
            except Exception as e:
                if not is_daily_quota(str(e)):
                    raise
                err = str(e)
                with self._lock:
                    self._dead.add(i)
                print(f"[{self.name}] key {i + 1} out of daily quota; {len(self._clients) - len(self._dead)} left")
