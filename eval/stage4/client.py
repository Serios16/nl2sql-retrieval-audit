"""
eval/stage4/client.py — provider-agnostic model client.

One protocol, one method. The orchestrator receives a client, never constructs one; it passes
a rendered string and reads fields whose names are provider-neutral. Every provider-specific
concept — the usage_metadata attribute path, the FinishReason enum, the SDK exception types —
is mapped inside the adapter, so no provider type crosses this boundary. A second provider
implements complete() and nothing in the orchestrator changes.

Token counts are read from the response and never computed. A field the provider did not
report records None and sets usage_reported False. A computed substitute (len(prompt)/4, or
total minus prompt) is indistinguishable from a measured value once it is in the file, and
every cost figure downstream would silently inherit it.
"""
import time
from dataclasses import dataclass, field
from typing import Optional, Protocol

# Failure classes, provider-neutral. The orchestrator's retry policy keys on these: only the
# transport classes are retried, because they are the ones where the model never produced an
# answer. See stage4_design.md D-10.
TRANSPORT = "ERROR_TRANSPORT"
RATE_LIMIT = "ERROR_RATE_LIMIT"
UNAVAILABLE = "ERROR_UNAVAILABLE"
RETRYABLE = frozenset({TRANSPORT, RATE_LIMIT, UNAVAILABLE})

REFUSAL = "MODEL_REFUSAL"
EMPTY = "EMPTY_RESPONSE"
TRUNCATED = "TRUNCATED"

# FinishReason values that mean the model declined to produce content. MAX_TOKENS is NOT
# among them: it is recorded distinctly because truncated SQL is a real and different failure.
_REFUSAL_REASONS = {"SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII",
                    "IMAGE_SAFETY", "IMAGE_PROHIBITED_CONTENT", "IMAGE_RECITATION"}


@dataclass(frozen=True)
class Completion:
    """What every adapter returns. Only latency_ms is measured by the client."""
    text: Optional[str] = None
    # The model's deliberation, when the provider returns it. Both reasoning slots billed for
    # thinking tokens and kept only the COUNT: slot B never asked for the content, slot C was
    # sent it and read past it. ~$1.78 was paid for reasoning nobody can now read
    # (docs/validator_deep_dive.md §1). Captured here so a future run keeps what it buys.
    reasoning_text: Optional[str] = None
    model_version: Optional[str] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    thinking_tokens: Optional[int] = None
    cached_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    latency_ms: float = 0.0
    finish_reason: Optional[str] = None
    response_id: Optional[str] = None
    error_class: Optional[str] = None      # one of the constants above, or None on success
    error_detail: Optional[str] = None

    @property
    def usage_reported(self):
        """False when the provider reported no token counts at all. Any report that sums
        tokens states how many calls this was true for, so a total over partial data cannot
        be mistaken for a total over all of them."""
        return self.prompt_tokens is not None or self.completion_tokens is not None


class ModelClient(Protocol):
    def complete(self, *, prompt: str, model: str) -> Completion: ...


def _classify(exc):
    """Map an SDK exception onto a provider-neutral failure class.

    Status code first, message text only as a fallback: matching on message text alone would
    reclassify silently the moment the provider rewords an error.
    """
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code is None:
        response = getattr(exc, "response", None)
        code = getattr(response, "status_code", None)
    if code == 429:
        return RATE_LIMIT
    if code in (500, 502, 503, 504):
        return UNAVAILABLE
    text = str(exc).lower()
    if "429" in text or "resource_exhausted" in text or "rate limit" in text:
        return RATE_LIMIT
    if "503" in text or "unavailable" in text or "overloaded" in text:
        return UNAVAILABLE
    return TRANSPORT


class GeminiClient:
    """Real adapter. Attribute paths below were read from the installed google-genai type
    definitions (types.GenerateContentResponse / GenerateContentResponseUsageMetadata), not
    from documentation. Every usage field is Optional there, so absence is a normal case.

    Sampling parameters are deliberately not set. temperature/top_p/top_k are deprecated on
    this model family, and setting them would make the run depend on values the project
    cannot characterise. The consequence is recorded in D-3: five runs measure dispersion
    under the provider's default sampler, not a confidence interval.
    """

    def __init__(self, api_key=None, client=None):
        if client is not None:
            self._client = client
            return
        import os
        from google import genai
        key = api_key or os.environ.get("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY is not set; load it from .env")
        self._client = genai.Client(api_key=key)

    def list_models(self):
        """Model ids with any `models/` prefix stripped. Used by the startup check."""
        return [m.name.split("/", 1)[-1] if m.name.startswith("models/") else m.name
                for m in self._client.models.list()]

    def complete(self, *, prompt, model):
        t0 = time.perf_counter()
        try:
            # Gemini returns thought content ONLY when it is explicitly requested. Without
            # include_thoughts the deliberation is billed and never delivered.
            from google.genai import types as _gtypes
            cfg = _gtypes.GenerateContentConfig(
                thinking_config=_gtypes.ThinkingConfig(include_thoughts=True))
            response = self._client.models.generate_content(
                model=model, contents=prompt, config=cfg)
        except Exception as exc:
            # The latency of a failed call is still recorded: a transport failure that took
            # 30s is a different observation from one that failed immediately.
            return Completion(latency_ms=(time.perf_counter() - t0) * 1000,
                              error_class=_classify(exc),
                              error_detail=f"{type(exc).__name__}: {exc}")
        latency_ms = (time.perf_counter() - t0) * 1000

        usage = getattr(response, "usage_metadata", None)
        candidates = getattr(response, "candidates", None) or []
        finish = None
        if candidates:
            raw = getattr(candidates[0], "finish_reason", None)
            finish = getattr(raw, "name", None) or (str(raw) if raw is not None else None)

        try:
            text = response.text
        except Exception:
            text = None

        # Thought parts carry thought=True and are NOT included in response.text. Answer parts
        # are collected separately so that requesting thoughts cannot change what gets graded.
        reasoning_text = None
        try:
            thoughts, answer = [], []
            for part in (candidates[0].content.parts if candidates else []):
                (thoughts if getattr(part, "thought", False) else answer).append(
                    getattr(part, "text", None) or "")
            reasoning_text = "\n".join(t for t in thoughts if t) or None
            if reasoning_text and not (text or "").strip():
                text = "\n".join(a for a in answer if a) or text
        except Exception:
            pass

        error_class = None
        error_detail = None
        if finish in _REFUSAL_REASONS:
            error_class, error_detail = REFUSAL, f"finish_reason={finish}"
        elif not candidates:
            error_class = REFUSAL if getattr(response, "prompt_feedback", None) else EMPTY
            error_detail = str(getattr(response, "prompt_feedback", None) or "no candidates")
        elif not (text or "").strip():
            error_class, error_detail = EMPTY, f"empty text, finish_reason={finish}"
        elif finish == "MAX_TOKENS":
            # Not an error class that stops grading — the partial SQL is still graded, and
            # will fail on its own merits. Recorded so truncation is visible in the records.
            error_detail = "finish_reason=MAX_TOKENS (response truncated)"

        return Completion(
            text=text,
            reasoning_text=reasoning_text,
            model_version=getattr(response, "model_version", None),
            prompt_tokens=getattr(usage, "prompt_token_count", None),
            completion_tokens=getattr(usage, "candidates_token_count", None),
            thinking_tokens=getattr(usage, "thoughts_token_count", None),
            cached_tokens=getattr(usage, "cached_content_token_count", None),
            total_tokens=getattr(usage, "total_token_count", None),
            latency_ms=latency_ms,
            finish_reason=finish,
            response_id=getattr(response, "response_id", None),
            error_class=error_class,
            error_detail=error_detail,
        )


class ZaiClient:
    """Slot C adapter — Z.ai (Zhipu), OpenAI-compatible endpoint.

    Written to the same protocol as GeminiClient and returning the same Completion, which is
    the claim stage4_design.md section C made about a second provider: the orchestrator
    receives a client, reads provider-neutral field names, and does not change. This is the
    first time that claim has been exercised.

    Provider-specific mappings that stay inside this adapter:
      * reasoning tokens live at usage.completion_tokens_details.reasoning_tokens, where
        Gemini puts them at usage_metadata.thoughts_token_count;
      * error code 1211 means the model id is absent and 1305 means it is present but busy —
        measured with a fake-id control, see CLAUDE.md. 1305 maps to UNAVAILABLE so the
        orchestrator retries it; 1211 maps to TRANSPORT and is not worth retrying, but it is
        the startup catalogue check that should catch it first.
    """

    BASE = "https://api.z.ai/api/paas/v4"

    def __init__(self, api_key=None):
        import os
        self._key = api_key or os.environ.get("ZAI_API_KEY")
        if not self._key:
            raise RuntimeError("ZAI_API_KEY is not set; load it from .env")

    def _post(self, path, payload, timeout):
        import json as _json
        import urllib.request
        req = urllib.request.Request(
            f"{self.BASE}{path}", data=_json.dumps(payload).encode(),
            headers={"Authorization": f"Bearer {self._key}",
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return _json.load(r)

    def list_models(self):
        """Ids from GET /models. NOTE: this listing is incomplete on this provider —
        glm-4.7-flash is callable and absent from it — so it can confirm an id but must not
        be used to refute one."""
        import json as _json
        import urllib.request
        req = urllib.request.Request(f"{self.BASE}/models",
                                     headers={"Authorization": f"Bearer {self._key}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return [m["id"] for m in _json.load(r).get("data", [])]

    def complete(self, *, prompt, model):
        t0 = time.perf_counter()
        try:
            resp = self._post("/chat/completions",
                              {"model": model,
                               "messages": [{"role": "user", "content": prompt}]},
                              timeout=600)
        except Exception as exc:
            body = ""
            try:
                body = exc.read().decode(errors="replace")
            except Exception:
                pass
            klass = _classify(exc)
            if "1305" in body or "overload" in body.lower():
                klass = UNAVAILABLE
            elif "1211" in body:
                klass = TRANSPORT
            return Completion(latency_ms=(time.perf_counter() - t0) * 1000,
                              error_class=klass,
                              error_detail=f"{type(exc).__name__}: {body[:200] or exc}")
        latency_ms = (time.perf_counter() - t0) * 1000

        usage = resp.get("usage") or {}
        det = usage.get("completion_tokens_details") or {}
        pdet = usage.get("prompt_tokens_details") or {}
        choices = resp.get("choices") or []
        msg = (choices[0].get("message") if choices else None) or {}
        text = msg.get("content")
        # Z.ai's thinking models return the deliberation in a SEPARATE field of the same
        # payload. The previous adapter read content only, so every thinking token slot C
        # billed for was delivered and dropped on the floor.
        reasoning_text = msg.get("reasoning_content") or None
        finish = choices[0].get("finish_reason") if choices else None

        error_class = error_detail = None
        if not choices:
            error_class, error_detail = EMPTY, "no choices in response"
        elif not (text or "").strip():
            error_class, error_detail = EMPTY, f"empty content, finish_reason={finish}"

        return Completion(
            text=text,
            reasoning_text=reasoning_text,
            model_version=resp.get("model"),
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            thinking_tokens=det.get("reasoning_tokens"),
            cached_tokens=pdet.get("cached_tokens"),
            total_tokens=usage.get("total_tokens"),
            latency_ms=latency_ms,
            finish_reason=finish,
            response_id=resp.get("id"),
            error_class=error_class,
            error_detail=error_detail,
        )


@dataclass
class StubClient:
    """Scripted adapter. Makes no network call and costs nothing.

    Constructed with a list of Completions or callables taking the prompt. Records every
    prompt it was handed, which is what lets a test assert that what render() produced is
    byte-identical to what the client received.
    """
    scripted: list = field(default_factory=list)
    prompts: list = field(default_factory=list)
    models: list = field(default_factory=list)
    calls: int = 0

    def complete(self, *, prompt, model):
        self.prompts.append(prompt)
        self.models.append(model)
        item = self.scripted[self.calls % len(self.scripted)] if self.scripted else Completion()
        self.calls += 1
        if callable(item):
            item = item(prompt)
        return item
