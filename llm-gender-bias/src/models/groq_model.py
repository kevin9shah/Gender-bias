import os

from groq import Groq

from src.models.base import BaseLLM, QuotaExhausted, is_daily_quota


class GroqModel(BaseLLM):
    """api_key_env may be one env-var name or a list; on a daily-quota error
    the model rotates to the next key, and raises QuotaExhausted once every
    key is spent (so the generator can stop cleanly and resume tomorrow)."""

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
        self._active = 0
        self._model_id = model_id
        # e.g. {"reasoning_effort": "none"} for Qwen -- some reasoning models
        # burn the whole max_tokens budget on hidden thinking otherwise,
        # leaving zero room for the actual answer.
        self._extra_params = extra_params or {}

    def _call(self, prompt, max_new_tokens, temperature):
        while True:
            try:
                resp = self._clients[self._active].chat.completions.create(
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
                if self._active + 1 >= len(self._clients):
                    raise QuotaExhausted(str(e)) from e
                self._active += 1
                print(f"[{self.name}] daily quota reached on key {self._active}; switching to key {self._active + 1}")
