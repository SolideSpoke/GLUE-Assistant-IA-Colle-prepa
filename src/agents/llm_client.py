from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Any, Optional, Dict

from utils.cost_tracker import CostTracker, UsageEvent


@dataclass
class LLMResponse:
    content: str
    raw: Any = None


class TokenCounter:
    """Token counting via tiktoken with a safe fallback."""

    def __init__(self, model_name: str):
        self.model_name = model_name
        self._encoding = None

    def count(self, text: str) -> int:
        if not text:
            return 0

        encoding = self._get_encoding()
        if encoding is None:
            raise RuntimeError("tiktoken library is not available for token counting.")

        try:
            return len(encoding.encode(text))
        except Exception:
            raise RuntimeError("Error occurred during token counting with tiktoken.")

    def _get_encoding(self):
        if self._encoding is not None:
            return self._encoding
        try:
            import tiktoken  # type: ignore

            try:
                self._encoding = tiktoken.encoding_for_model(self.model_name)
            except Exception:
                self._encoding = tiktoken.get_encoding("cl100k_base")
        except Exception:
            self._encoding = None
        return self._encoding


class BaseInferenceClient:
    inference_library: str = "unknown"

    def __init__(self, model_name: str, config: Optional[Dict[str, Any]] = None):
        self.model_name = model_name
        self.config = config or {}

    def respond(self, prompt: str) -> LLMResponse:  # pragma: no cover
        raise NotImplementedError


class LMStudioClient(BaseInferenceClient):
    inference_library = "lmstudio"

    def __init__(self, model_name: str, config: Optional[Dict[str, Any]] = None):
        super().__init__(model_name, config)
        self._client = None

    def _ensure_client(self):
        if self._client is not None:
            return
        import lmstudio as lms  # lazy import

        self._client = lms.llm(self.model_name)

    def respond(self, prompt: str) -> LLMResponse:
        self._ensure_client()
        raw = self._client.respond(prompt)
        content = raw.content if hasattr(raw, "content") else str(raw)
        return LLMResponse(content=content, raw=raw)


class OllamaClient(BaseInferenceClient):
    inference_library = "ollama"

    def __init__(self, model_name: str, config: Optional[Dict[str, Any]] = None):
        super().__init__(model_name, config)
        self.base_url = self.config.get("base_url", "http://localhost:11434")

    def respond(self, prompt: str) -> LLMResponse:
        import requests  # lazy import

        url = self.base_url.rstrip("/") + "/api/generate"
        payload = {
            "model": self.model_name,
            "prompt": prompt,
            "stream": False,
        }
        raw = requests.post(url, json=payload, timeout=self.config.get("timeout", 120))
        raw.raise_for_status()
        data = raw.json()
        content = data.get("response", "")
        return LLMResponse(content=content, raw=data)


class HuggingFaceInferenceClient(BaseInferenceClient):
    inference_library = "huggingface"

    def __init__(self, model_name: str, config: Optional[Dict[str, Any]] = None):
        super().__init__(model_name, config)
        self.api_key = (
            self.config.get("token")
            or os.getenv("HF_API_TOKEN")
            or os.getenv("HF_TOKEN")
            or os.getenv("HUGGINGFACEHUB_API_TOKEN")
            or os.getenv("HUGGING_FACE_HUB_TOKEN")
        )

        # With HF router, provider selection depends on your account settings.
        # 'auto' lets HF pick among configured providers.
        self.provider = self.config.get("provider", "auto")

        # If you have a dedicated HF Inference Endpoint, set base_url.
        self.base_url = self.config.get("base_url") or os.getenv("HF_BASE_URL")

        # Which HF API to call: 'chat_completion' (recommended) or 'text_generation'.
        self.api = str(self.config.get("api", "chat_completion")).strip().lower()

    def respond(self, prompt: str) -> LLMResponse:
        from huggingface_hub import InferenceClient  # lazy import
        from huggingface_hub.errors import HfHubHTTPError

        if not self.api_key:
            raise RuntimeError(
                "Clé/token Hugging Face manquant. Définis HF_API_TOKEN (ou HF_TOKEN), ou passe model.inference.token."
            )

        client = InferenceClient(
            api_key=self.api_key,
            provider=None if self.base_url else self.provider,
            base_url=self.base_url,
            timeout=self.config.get("timeout"),
        )

        # Keep it simple: text-generation style
        max_tokens = self.config.get("max_new_tokens", 512)
        temperature = self.config.get("temperature", 0.2)

        if self.api in {"chat", "chat_completion", "chat-completion"}:
            try:
                response = client.chat_completion(
                    model=self.model_name,
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=max_tokens,
                    temperature=temperature,
                )
                content = response.choices[0].message.content
                return LLMResponse(content=str(content), raw=response)
            except Exception:
                # Fallback to text_generation below
                raise RuntimeError("Erreur lors de l'appel chat_completion sur Hugging Face, le paramètre 'api' est peut-être incorrect.")

        try:
            generated = client.text_generation(
                prompt,
                model=self.model_name,
                max_new_tokens=max_tokens,
                temperature=temperature,
            )
            return LLMResponse(content=str(generated), raw=generated)
        except HfHubHTTPError as e:
            msg = str(e)
            if "404" in msg and "router.huggingface.co" in msg and not self.base_url:
                raise RuntimeError(
                    "Hugging Face router renvoie 404: ce modèle n'est pas servi via tes providers. "
                    "Essaie `model.inference.provider: auto` + un modèle compatible, ou configure un Inference Endpoint et `model.inference.base_url`."
                ) from e
            raise


class TrackedLLM:
    """LLM wrapper that preserves `.respond(prompt)` and logs token usage."""

    def __init__(
        self,
        client: BaseInferenceClient,
        tracker: Optional[CostTracker] = None,
        *,
        agent_name: str = "unknown",
        user_id: Optional[int] = None,
    ):
        self._client = client
        self._tracker = tracker or CostTracker()
        self._agent_name = agent_name
        self._user_id = user_id
        self._counter = TokenCounter(client.model_name)

    @property
    def inference_library(self) -> str:
        return getattr(self._client, "inference_library", "unknown")

    @property
    def model_name(self) -> str:
        return self._client.model_name

    def with_context(self, *, agent_name: Optional[str] = None, user_id: Optional[int] = None) -> "TrackedLLM":
        return TrackedLLM(
            self._client,
            self._tracker,
            agent_name=agent_name or self._agent_name,
            user_id=user_id if user_id is not None else self._user_id,
        )

    def respond(self, prompt: str) -> LLMResponse:
        start = time.time()
        status = "success"
        notes = self._agent_name  # Store agent context in notes
        resp = None
        
        try:
            resp = self._client.respond(prompt)
        except Exception as e:
            status = f"error:{type(e).__name__}"
            notes = f"{self._agent_name}|{str(e)[:100]}"
            raise
        finally:
            latency_ms = int((time.time() - start) * 1000)
            
            prompt_tokens = self._counter.count(prompt)
            completion_tokens = self._counter.count(resp.content) if resp else 0
            total_tokens = prompt_tokens + completion_tokens

            self._tracker.log(
                UsageEvent(
                    timestamp=CostTracker.now_iso(),
                    scenario_id=CostTracker.get_scenario_id(),
                    call_id=CostTracker.generate_call_id(),
                    model=self.model_name,
                    endpoint=self.inference_library,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=total_tokens,
                    latency_ms=latency_ms,
                    status=status,
                    notes=notes,
                    prompt_text_hash=CostTracker.hash_prompt(prompt),
                )
            )

        return resp


def build_llm_from_config(config: Dict[str, Any]) -> TrackedLLM:
    model_cfg = config.get("model", {}) if isinstance(config, dict) else {}

    model_name = model_cfg.get("name", "mistralai/ministral-3-3b")

    # Backward compatibility: `provider` previously stored LMStudio.
    inference_library = (
        model_cfg.get("inference_library")
        or model_cfg.get("provider")
        or model_cfg.get("library")
        or "lmstudio"
    )
    inference_library = str(inference_library).lower().strip()

    library_cfg = model_cfg.get("inference", {})

    if inference_library in {"lmstudio", "lm-studio", "llmstudio"}:
        client = LMStudioClient(model_name, library_cfg)
    elif inference_library == "ollama":
        client = OllamaClient(model_name, library_cfg)
    elif inference_library in {"huggingface", "hf", "huggingface_inference"}:
        client = HuggingFaceInferenceClient(model_name, library_cfg)
    else:
        raise ValueError(
            f"Unsupported inference_library '{inference_library}'. Expected one of: lmstudio, ollama, huggingface"
        )

    return TrackedLLM(client)
