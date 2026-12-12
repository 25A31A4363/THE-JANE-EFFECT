"""Provider-independent AI Engine supporting Ollama (local), Gemini, OpenAI, and Retrieval-Only mode."""

from __future__ import annotations

import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import httpx

from app.config import get_settings
from app.database.schemas import AIStatusResponse


@dataclass
class AIProviderHealth:
    provider: str
    model: str
    available: bool
    execution_mode: str  # local | cloud | retrieval_only
    errors: List[str] = field(default_factory=list)


@dataclass
class AIResponse:
    text: str
    provider: str
    model: str
    execution_mode: str
    used_fallback: bool = False
    error: Optional[str] = None


class AIProviderError(RuntimeError):
    """Explicit provider failure with user-safe diagnostic message."""


class AIProvider(ABC):
    """Unified provider interface."""

    @abstractmethod
    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
    ) -> AIResponse:
        raise NotImplementedError

    @abstractmethod
    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def health_check(self) -> AIProviderHealth:
        raise NotImplementedError

    @abstractmethod
    def get_capabilities(self) -> Dict[str, Any]:
        raise NotImplementedError


def _request_with_backoff(fn, max_retries: int = 2) -> httpx.Response:
    delay = 0.5
    last_exc: Optional[Exception] = None
    for attempt in range(max_retries + 1):
        try:
            resp = fn()
            if resp.status_code in {429, 502, 503, 504} and attempt < max_retries:
                time.sleep(delay)
                delay *= 2
                continue
            return resp
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            last_exc = exc
            if attempt < max_retries:
                time.sleep(delay)
                delay *= 2
                continue
            raise AIProviderError(f"AI provider connection/timeout error: {exc}") from exc
    raise AIProviderError(f"AI provider request failed: {last_exc}")


class OllamaProvider(AIProvider):
    """Local AI inference using Ollama with primary + smaller fallback model detection."""

    def __init__(
        self,
        base_url: str,
        model: str,
        fallback_model: Optional[str] = None,
        timeout: float = 45.0,
        max_retries: int = 2,
    ):
        self.base_url = base_url.rstrip("/")
        self.primary_model = model
        self.fallback_model = fallback_model
        self.model = model
        self.timeout = timeout
        self.max_retries = max_retries

    def get_capabilities(self) -> Dict[str, Any]:
        return {
            "text_generation": True,
            "structured_json": True,
            "local_execution": True,
            "streaming": True,
            "fallback_model": self.fallback_model,
        }

    def health_check(self) -> AIProviderHealth:
        try:
            with httpx.Client(trust_env=False, timeout=3.0) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
            models = [m.get("name", "") for m in resp.json().get("models", [])]

            def _has_model(target: Optional[str]) -> bool:
                if not target:
                    return False
                if ":" in target:
                    return any(m == target for m in models)
                return any(m == target or m.split(":")[0] == target for m in models)

            if _has_model(self.primary_model):
                self.model = self.primary_model
                return AIProviderHealth(
                    provider="ollama",
                    model=self.primary_model,
                    available=True,
                    execution_mode="local",
                )

            if _has_model(self.fallback_model):
                self.model = str(self.fallback_model)
                return AIProviderHealth(
                    provider="ollama",
                    model=self.model,
                    available=True,
                    execution_mode="local",
                    errors=[
                        f"Primary model '{self.primary_model}' not pulled; using fallback '{self.model}'."
                    ],
                )

            return AIProviderHealth(
                provider="ollama",
                model=self.primary_model,
                available=False,
                execution_mode="local",
                errors=[
                    f"Ollama server is running, but neither '{self.primary_model}' nor fallback "
                    f"'{self.fallback_model}' is pulled. Run: ollama pull {self.primary_model}"
                ],
            )
        except Exception as exc:
            return AIProviderHealth(
                provider="ollama",
                model=self.primary_model,
                available=False,
                execution_mode="local",
                errors=[f"Ollama unavailable at {self.base_url}: Start Ollama or continue in retrieval-only mode. ({exc})"],
            )

    def generate(self, system_prompt: str, user_prompt: str, temperature: float = 0.0) -> AIResponse:
        def _call():
            with httpx.Client(trust_env=False, timeout=self.timeout) as client:
                return client.post(
                    f"{self.base_url}/api/chat",
                    json={
                        "model": self.model,
                        "stream": False,
                        "options": {"temperature": temperature, "num_ctx": 4096},
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )

        resp = _request_with_backoff(_call, self.max_retries)
        if resp.status_code == 404:
            raise AIProviderError(f"Ollama model '{self.model}' not found. Run: ollama pull {self.model}")
        resp.raise_for_status()
        content = resp.json().get("message", {}).get("content", "")
        return AIResponse(text=content, provider="ollama", model=self.model, execution_mode="local")

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        fmt: Any = schema if schema else "json"
        def _call():
            with httpx.Client(trust_env=False, timeout=self.timeout) as client:
                return client.post(
                    f"{self.base_url}/api/chat",
                    json={
                        "model": self.model,
                        "stream": False,
                        "format": fmt,
                        "options": {"temperature": 0.0, "num_ctx": 4096},
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )

        resp = _request_with_backoff(_call, self.max_retries)
        resp.raise_for_status()
        raw = resp.json().get("message", {}).get("content", "{}")
        return json.loads(raw)


class GeminiProvider(AIProvider):
    """Google Gemini cloud provider (requires ALLOW_CLOUD_PROCESSING=true and GEMINI_API_KEY)."""

    def __init__(self, api_key: Optional[str], model: str, allow_cloud: bool, timeout: float = 45.0, max_retries: int = 2):
        self.api_key = api_key
        self.model = model
        self.allow_cloud = allow_cloud
        self.timeout = timeout
        self.max_retries = max_retries

    def get_capabilities(self) -> Dict[str, Any]:
        return {
            "text_generation": True,
            "structured_json": True,
            "local_execution": False,
            "streaming": True,
        }

    def health_check(self) -> AIProviderHealth:
        errors: List[str] = []
        if not self.allow_cloud:
            errors.append(
                "Cloud processing is disabled (ALLOW_CLOUD_PROCESSING=false). "
                "Explicit authorization is required before sending case records to Gemini."
            )
        if not self.api_key:
            errors.append("GEMINI_API_KEY is not configured.")
        return AIProviderHealth(
            provider="gemini",
            model=self.model,
            available=len(errors) == 0,
            execution_mode="cloud",
            errors=errors,
        )

    def _ensure_authorized(self) -> None:
        health = self.health_check()
        if not health.available:
            raise AIProviderError("; ".join(health.errors))

    def generate(self, system_prompt: str, user_prompt: str, temperature: float = 0.0) -> AIResponse:
        self._ensure_authorized()
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"

        def _call():
            return httpx.post(
                url,
                params={"key": self.api_key},
                json={
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                    "generationConfig": {"temperature": temperature},
                },
                timeout=self.timeout,
            )

        resp = _request_with_backoff(_call, self.max_retries)
        if resp.status_code in {401, 403}:
            raise AIProviderError("Gemini API key is invalid or unauthorized.")
        if resp.status_code == 429:
            raise AIProviderError("Gemini API rate limit or quota exceeded.")
        resp.raise_for_status()
        candidates = resp.json().get("candidates", [])
        text = ""
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in parts)
        return AIResponse(text=text, provider="gemini", model=self.model, execution_mode="cloud")

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        self._ensure_authorized()
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        gen_cfg: Dict[str, Any] = {
            "temperature": 0.0,
            "responseMimeType": "application/json",
        }
        if schema:
            gen_cfg["responseSchema"] = schema

        def _call():
            return httpx.post(
                url,
                params={"key": self.api_key},
                json={
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                    "generationConfig": gen_cfg,
                },
                timeout=self.timeout,
            )

        resp = _request_with_backoff(_call, self.max_retries)
        resp.raise_for_status()
        candidates = resp.json().get("candidates", [])
        raw = ""
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            raw = "".join(p.get("text", "") for p in parts)
        return json.loads(raw or "{}")


class OpenAIProvider(AIProvider):
    """OpenAI or OpenAI-compatible provider (cloud requires ALLOW_CLOUD_PROCESSING=true)."""

    def __init__(
        self,
        api_key: Optional[str],
        model: str,
        base_url: Optional[str],
        allow_cloud: bool,
        timeout: float = 45.0,
        max_retries: int = 2,
    ):
        self.api_key = api_key
        self.model = model
        self.base_url = (base_url or "https://api.openai.com/v1").rstrip("/")
        self.allow_cloud = allow_cloud
        self.timeout = timeout
        self.max_retries = max_retries
        self.is_local = "localhost" in self.base_url or "127.0.0.1" in self.base_url

    def get_capabilities(self) -> Dict[str, Any]:
        return {
            "text_generation": True,
            "structured_json": True,
            "local_execution": self.is_local,
            "streaming": True,
        }

    def health_check(self) -> AIProviderHealth:
        errors: List[str] = []
        if not self.is_local and not self.allow_cloud:
            errors.append(
                "Cloud processing is disabled (ALLOW_CLOUD_PROCESSING=false). "
                "Explicit authorization is required before sending case records to OpenAI."
            )
        if not self.is_local and not self.api_key:
            errors.append("OPENAI_API_KEY is not configured.")
        return AIProviderHealth(
            provider="openai",
            model=self.model,
            available=len(errors) == 0,
            execution_mode="local" if self.is_local else "cloud",
            errors=errors,
        )

    def _ensure_authorized(self) -> None:
        health = self.health_check()
        if not health.available:
            raise AIProviderError("; ".join(health.errors))

    def generate(self, system_prompt: str, user_prompt: str, temperature: float = 0.0) -> AIResponse:
        self._ensure_authorized()
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        def _call():
            return httpx.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json={
                    "model": self.model,
                    "temperature": temperature,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                timeout=self.timeout,
            )

        resp = _request_with_backoff(_call, self.max_retries)
        if resp.status_code in {401, 403}:
            raise AIProviderError("OpenAI API key is invalid or unauthorized.")
        if resp.status_code == 429:
            raise AIProviderError("OpenAI rate limit or quota exceeded.")
        resp.raise_for_status()
        text = resp.json()["choices"][0]["message"]["content"]
        return AIResponse(
            text=text,
            provider="openai",
            model=self.model,
            execution_mode="local" if self.is_local else "cloud",
        )

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        self._ensure_authorized()
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        def _call():
            return httpx.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json={
                    "model": self.model,
                    "temperature": 0.0,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                timeout=self.timeout,
            )

        resp = _request_with_backoff(_call, self.max_retries)
        resp.raise_for_status()
        raw = resp.json()["choices"][0]["message"]["content"]
        return json.loads(raw or "{}")


class RetrievalOnlyProvider(AIProvider):
    """Deterministic retrieval-only fallback when no generative AI model is configured/available."""

    def get_capabilities(self) -> Dict[str, Any]:
        return {
            "text_generation": False,
            "structured_json": False,
            "retrieval_only": True,
            "local_execution": True,
            "streaming": True,
        }

    def health_check(self) -> AIProviderHealth:
        return AIProviderHealth(
            provider="retrieval_only",
            model="extractive-retrieval-v2",
            available=True,
            execution_mode="retrieval_only",
            errors=[],
        )

    def generate(self, system_prompt: str, user_prompt: str, temperature: float = 0.0) -> AIResponse:
        return AIResponse(
            text="",
            provider="retrieval_only",
            model="extractive-retrieval-v2",
            execution_mode="retrieval_only",
        )

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return {}


def get_ai_provider() -> AIProvider:
    settings = get_settings()
    provider_name = settings.llm_provider.lower().strip()
    if provider_name == "ollama":
        return OllamaProvider(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            fallback_model=settings.ollama_fallback_model,
            timeout=settings.ai_timeout_seconds,
            max_retries=settings.ai_max_retries,
        )
    if provider_name == "gemini":
        return GeminiProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            allow_cloud=settings.allow_cloud_processing,
            timeout=settings.ai_timeout_seconds,
            max_retries=settings.ai_max_retries,
        )
    if provider_name in {"openai", "openai_compatible"}:
        return OpenAIProvider(
            api_key=settings.openai_api_key,
            model=settings.openai_model,
            base_url=settings.openai_base_url,
            allow_cloud=settings.allow_cloud_processing,
            timeout=settings.ai_timeout_seconds,
            max_retries=settings.ai_max_retries,
        )
    return RetrievalOnlyProvider()


def get_ai_status() -> AIStatusResponse:
    settings = get_settings()
    provider = get_ai_provider()
    health = provider.health_check()
    return AIStatusResponse(
        active_provider=health.provider,
        model_name=health.model,
        available=health.available,
        execution_mode=health.execution_mode,
        cloud_processing_allowed=settings.allow_cloud_processing,
        capabilities=provider.get_capabilities(),
        configuration_errors=health.errors,
    )
