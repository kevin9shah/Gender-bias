import os

from google import genai

from src.models.base import BaseLLM, QuotaExhausted, is_daily_quota


class GeminiModel(BaseLLM):
    """api_key_env may be one env-var name or a list; keys rotate on a daily
    quota error (or when Google rejects a key as invalid) and QuotaExhausted
    is raised when all are spent."""

    def __init__(self, slot: str, model_id: str, family: str = "Google", api_key_env="GEMINI_API_KEY",
                 thinking_level: str | None = "low"):
        self.name = slot
        self.family = family
        self.version = model_id
        envs = [api_key_env] if isinstance(api_key_env, str) else list(api_key_env)
        keys = [os.environ.get(e) for e in envs if os.environ.get(e)]
        if not keys:
            raise RuntimeError(f"{envs} not set (check .env)")
        self._clients = [genai.Client(api_key=k) for k in keys]
        self._active = 0
        self._model_id = model_id
        self._thinking_level = thinking_level

    def _call(self, prompt, max_new_tokens, temperature):
        config = {"max_output_tokens": max_new_tokens, "temperature": temperature}
        if self._thinking_level:
            # Thinking models can spend the whole budget on hidden thoughts;
            # "low" leaves room for visible text.
            config["thinking_config"] = {"thinking_level": self._thinking_level}
        while True:
            try:
                resp = self._clients[self._active].models.generate_content(
                    model=self._model_id, contents=prompt, config=config)
                break
            except Exception as e:
                invalid = "api key not valid" in str(e).lower() or "api_key_invalid" in str(e).lower()
                if not (invalid or is_daily_quota(str(e))):
                    raise
                if self._active + 1 >= len(self._clients):
                    raise QuotaExhausted(str(e)) from e
                self._active += 1
                print(f"[{self.name}] key {self._active} {'invalid' if invalid else 'out of daily quota'}; "
                      f"switching to key {self._active + 1}")
        finish = ""
        if getattr(resp, "candidates", None):
            finish = str(getattr(resp.candidates[0], "finish_reason", "") or "")
        return resp.text or "", finish
