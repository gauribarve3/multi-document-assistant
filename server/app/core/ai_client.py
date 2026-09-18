import base64
import contextvars
import time
from typing import Callable, List, Optional, TypeVar

import requests
from google import genai
from google.genai import types
from google.genai.errors import ClientError, ServerError

from app.core.config import settings


class AIProviderError(Exception):
    """Raised when every configured AI provider fails to fulfill a request."""


GEMINI_EMBED_DIM = 768

# ── Per-request token/cost tracking ──────────────────────────────────────────
# A ContextVar (not a plain instance attribute) so concurrent requests handled
# by the same shared `ai_client` singleton never mix up each other's usage.
_usage_ctx: "contextvars.ContextVar[Optional[dict]]" = contextvars.ContextVar("ai_usage_ctx", default=None)

# Approximate list-price per 1M tokens, for cost *awareness* in the UI only —
# not exact billing. Flash-tier pricing is used as a representative baseline.
_PRICING_PER_1M_TOKENS = {
    "gemini": {"input": 0.30, "output": 2.50},
    "openrouter": {"input": 0.30, "output": 2.50},
}


def start_usage_tracking() -> None:
    """Call once at the start of a request/pipeline run to begin collecting usage."""
    _usage_ctx.set({"calls": []})


def _record_usage(provider: str, model: str, prompt_tokens: int, completion_tokens: int) -> None:
    ctx = _usage_ctx.get()
    if ctx is None:
        return
    ctx["calls"].append({
        "provider": provider,
        "model": model,
        "prompt_tokens": prompt_tokens or 0,
        "completion_tokens": completion_tokens or 0,
    })


def get_usage_summary() -> dict:
    """Aggregate token counts and an approximate cost for the current request."""
    ctx = _usage_ctx.get()
    calls = ctx["calls"] if ctx else []
    prompt_tokens = sum(c["prompt_tokens"] for c in calls)
    completion_tokens = sum(c["completion_tokens"] for c in calls)
    cost = 0.0
    for c in calls:
        rate = _PRICING_PER_1M_TOKENS.get(c["provider"], _PRICING_PER_1M_TOKENS["gemini"])
        cost += (c["prompt_tokens"] / 1_000_000) * rate["input"]
        cost += (c["completion_tokens"] / 1_000_000) * rate["output"]
    return {
        "llm_call_count": len(calls),
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
        "estimated_cost_usd": round(cost, 6),
    }

_T = TypeVar("_T")

# Transient errors (model overloaded / rate limited) resolve on retry most of
# the time — worth a couple of quick attempts before giving up on a provider
# or failing over to the other one.
_TRANSIENT_RETRIES = 2
_TRANSIENT_BACKOFF_SECONDS = 1.5


def _is_transient(exc: Exception) -> bool:
    if isinstance(exc, ServerError):
        return True
    if isinstance(exc, ClientError) and getattr(exc, "code", None) == 429:
        return True
    return False


def _extract_retry_delay_seconds(exc: Exception) -> Optional[float]:
    """Google's 429 responses include a suggested RetryInfo.retryDelay — use it
    instead of guessing, but see the cap in _with_retry below."""
    details = getattr(exc, "details", None)
    if not isinstance(details, dict):
        return None
    error = details.get("error", details)
    for d in error.get("details", []) or []:
        if isinstance(d, dict) and str(d.get("@type", "")).endswith("RetryInfo"):
            try:
                return float(str(d.get("retryDelay", "")).rstrip("s"))
            except ValueError:
                return None
    return None


def _with_retry(fn: Callable[[], _T]) -> _T:
    for attempt in range(_TRANSIENT_RETRIES + 1):
        try:
            return fn()
        except Exception as e:
            if attempt < _TRANSIENT_RETRIES and _is_transient(e):
                # Honor the server's suggested backoff, but cap it — a long-lived
                # daily quota exhaustion should fail over to the other provider
                # rather than block the request for a minute or more.
                suggested = _extract_retry_delay_seconds(e)
                delay = min(suggested, 8.0) if suggested is not None else _TRANSIENT_BACKOFF_SECONDS * (attempt + 1)
                time.sleep(delay)
                continue
            raise


class AIClient:
    """
    Talks to whichever AI provider is configured, and — when both a direct
    Gemini key and an OpenRouter key are available — automatically retries
    against the other provider if the first one fails, instead of surfacing
    a hard error or (for embeddings) silently returning noise.
    """

    def __init__(self):
        self._gemini_client = None

    # ── Provider key resolution ──────────────────────────────────────────
    def _gemini_key(self) -> str:
        key = (settings.GEMINI_API_KEY or "").strip()
        # A key pasted into GEMINI_API_KEY that is actually an OpenRouter key
        # (legacy setup) does not count as a usable direct-Gemini key.
        return key if key and not key.startswith("sk-or-") else ""

    def _openrouter_key(self) -> str:
        key = (settings.OPENROUTER_API_KEY or "").strip()
        if key:
            return key
        # Backward compatibility: an OpenRouter key pasted into GEMINI_API_KEY.
        legacy = (settings.GEMINI_API_KEY or "").strip()
        return legacy if legacy.startswith("sk-or-") else ""

    def _get_gemini_client(self):
        key = self._gemini_key()
        if not key:
            return None
        if self._gemini_client is None:
            self._gemini_client = genai.Client(api_key=key)
        return self._gemini_client

    def has_any_provider(self) -> bool:
        return bool(self._gemini_key() or self._openrouter_key())

    # ── Text generation ───────────────────────────────────────────────────
    def generate_content(
        self,
        prompt: str,
        response_mime_type: Optional[str] = None,
        system_instruction: Optional[str] = None,
        model: str = "gemini-2.5-flash",
    ) -> str:
        errors = []

        if self._gemini_key():
            try:
                return self._generate_gemini(prompt, response_mime_type, system_instruction, model)
            except Exception as e:
                errors.append(f"Gemini direct failed: {e}")
                print(f"[AIClient] {errors[-1]}")

        if self._openrouter_key():
            try:
                return self._generate_openrouter(prompt, response_mime_type, system_instruction, model)
            except Exception as e:
                errors.append(f"OpenRouter failed: {e}")
                print(f"[AIClient] {errors[-1]}")

        if not errors:
            raise AIProviderError(
                "No AI provider is configured. Set GEMINI_API_KEY (Google AI Studio) "
                "or OPENROUTER_API_KEY in backend/.env."
            )
        raise AIProviderError("All configured AI providers failed: " + " | ".join(errors))

    def _generate_gemini(self, prompt, response_mime_type, system_instruction, model) -> str:
        client = self._get_gemini_client()
        config = {}
        if response_mime_type:
            config["response_mime_type"] = response_mime_type
        if system_instruction:
            config["system_instruction"] = system_instruction

        # Prefer gemini-3.5-flash-lite for higher rate limits on free tier
        target_model = "gemini-3.5-flash-lite" if model == "gemini-2.5-flash" else model

        def _call(m):
            response = client.models.generate_content(
                model=m,
                contents=prompt,
                config=config if config else None,
            )
            usage = getattr(response, "usage_metadata", None)
            if usage is not None:
                _record_usage(
                    "gemini", m,
                    getattr(usage, "prompt_token_count", 0),
                    getattr(usage, "candidates_token_count", 0),
                )
            return response.text or ""

        try:
            return _with_retry(lambda: _call(target_model))
        except Exception as e:
            if target_model != "gemini-3.5-flash-lite":
                return _with_retry(lambda: _call("gemini-3.5-flash-lite"))
            raise e

    def _generate_openrouter(self, prompt, response_mime_type, system_instruction, model) -> str:
        or_model = "google/gemini-2.5-flash" if "gemini" in model else model
        headers = {
            "Authorization": f"Bearer {self._openrouter_key()}",
            "Content-Type": "application/json",
        }
        messages = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append({"role": "user", "content": prompt})

        payload = {"model": or_model, "messages": messages, "max_tokens": 1500}
        if response_mime_type == "application/json":
            payload["response_format"] = {"type": "json_object"}

        res = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            json=payload,
            headers=headers,
            timeout=60,
        )
        if res.status_code != 200:
            raise AIProviderError(f"OpenRouter {res.status_code}: {res.text[:300]}")
        data = res.json()
        usage = data.get("usage") or {}
        _record_usage("openrouter", or_model, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))
        return data["choices"][0]["message"]["content"]

    # ── Multimodal generation (OCR / vision) ─────────────────────────────
    def generate_multimodal(self, prompt: str, file_bytes: bytes, mime_type: str, model: str = "gemini-2.5-flash") -> str:
        errors = []

        if self._gemini_key():
            try:
                return self._generate_multimodal_gemini(prompt, file_bytes, mime_type, model)
            except Exception as e:
                errors.append(f"Gemini direct failed: {e}")
                print(f"[AIClient] {errors[-1]}")

        if self._openrouter_key():
            try:
                return self._generate_multimodal_openrouter(prompt, file_bytes, mime_type, model)
            except Exception as e:
                errors.append(f"OpenRouter failed: {e}")
                print(f"[AIClient] {errors[-1]}")

        if not errors:
            raise AIProviderError(
                "No AI provider is configured. Set GEMINI_API_KEY (Google AI Studio) "
                "or OPENROUTER_API_KEY in backend/.env."
            )
        raise AIProviderError("All configured AI providers failed: " + " | ".join(errors))

    def _generate_multimodal_gemini(self, prompt, file_bytes, mime_type, model) -> str:
        client = self._get_gemini_client()
        part = types.Part.from_bytes(data=file_bytes, mime_type=mime_type)

        def _call():
            response = client.models.generate_content(model=model, contents=[part, prompt])
            return response.text or ""

        return _with_retry(_call)

    def _generate_multimodal_openrouter(self, prompt, file_bytes, mime_type, model) -> str:
        or_model = "google/gemini-2.5-flash" if "gemini" in model else model
        headers = {
            "Authorization": f"Bearer {self._openrouter_key()}",
            "Content-Type": "application/json",
        }
        b64_data = base64.b64encode(file_bytes).decode("utf-8")
        payload = {
            "model": or_model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64_data}"}},
                    ],
                }
            ],
            "max_tokens": 1500,
        }
        res = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            json=payload,
            headers=headers,
            timeout=90,
        )
        if res.status_code != 200:
            raise AIProviderError(f"OpenRouter {res.status_code}: {res.text[:300]}")
        return res.json()["choices"][0]["message"]["content"]

    # ── Embeddings ─────────────────────────────────────────────────────────
    def embed_content(self, text: str) -> list:
        res = self.embed_contents([text])
        return res[0] if res else []

    def embed_contents(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []

        sub_batch_size = 100
        all_embeddings: List[List[float]] = []

        for idx_start in range(0, len(texts), sub_batch_size):
            sub_texts = texts[idx_start:idx_start + sub_batch_size]
            all_embeddings.extend(self._embed_batch(sub_texts))

        return all_embeddings

    def _embed_batch(self, sub_texts: List[str]) -> List[List[float]]:
        errors = []

        if self._gemini_key():
            try:
                return self._embed_gemini(sub_texts)
            except Exception as e:
                errors.append(f"Gemini direct failed: {e}")
                print(f"[AIClient] {errors[-1]}")

        if self._openrouter_key():
            try:
                return self._embed_openrouter(sub_texts)
            except Exception as e:
                errors.append(f"OpenRouter failed: {e}")
                print(f"[AIClient] {errors[-1]}")

        if not errors:
            raise AIProviderError(
                "No AI provider is configured. Set GEMINI_API_KEY (Google AI Studio) "
                "or OPENROUTER_API_KEY in backend/.env."
            )
        raise AIProviderError("All configured embedding providers failed: " + " | ".join(errors))

    def _embed_gemini(self, sub_texts: List[str]) -> List[List[float]]:
        client = self._get_gemini_client()

        def _call():
            res = client.models.embed_content(
                model="gemini-embedding-001",
                contents=sub_texts,
                config=types.EmbedContentConfig(output_dimensionality=GEMINI_EMBED_DIM),
            )
            if hasattr(res, "embeddings") and res.embeddings:
                return [emb.values for emb in res.embeddings]
            if hasattr(res, "embedding") and res.embedding:
                return [res.embedding.values]
            raise AIProviderError("Gemini embedding response contained no vectors")

        return _with_retry(_call)

    def _embed_openrouter(self, sub_texts: List[str]) -> List[List[float]]:
        headers = {
            "Authorization": f"Bearer {self._openrouter_key()}",
            "Content-Type": "application/json",
        }
        payload = {"model": "openai/text-embedding-3-small", "input": sub_texts}
        res = requests.post(
            "https://openrouter.ai/api/v1/embeddings",
            json=payload,
            headers=headers,
            timeout=30,
        )
        if res.status_code != 200:
            raise AIProviderError(f"OpenRouter {res.status_code}: {res.text[:300]}")
        res_json = res.json()
        if "data" not in res_json:
            raise AIProviderError(f"OpenRouter embedding response missing 'data': {res.text[:300]}")
        data_sorted = sorted(res_json["data"], key=lambda x: x.get("index", 0))
        return [item["embedding"][:GEMINI_EMBED_DIM] for item in data_sorted]


ai_client = AIClient()
