"""OpenAI Responses API for one-shot datasheet extraction and suggestion rewrites."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .llm import ChatAdapter, VENDOR_REGISTRY, _post_json, _resolve_vendor_config


class OpenAIResponsesAdapter(ChatAdapter):
    mode = "openai-responses"
    vendor = "openai"
    vendor_label = VENDOR_REGISTRY[vendor].label
    protocol = "openai_responses"

    def __init__(
        self,
        cfg: dict[str, Any],
        root: Path,
        vendor: str = "openai",
        model: str | None = None,
        base_url: str | None = None,
        api_key_env: str | None = None,
        timeout_s: float | None = None,
        max_tokens: int | None = None,
    ):
        if vendor != self.vendor:
            raise ValueError("openai-responses requires vendor=openai")
        # Do not substitute the legacy Chat Completions model for a Responses model.
        model = model if model is not None else cfg.get("openai_model")
        if not isinstance(model, str) or not model.strip():
            raise ValueError("openai-responses requires --llm-model or llm.openai_model")
        settings = _resolve_vendor_config(
            vendor, cfg, model=model.strip(), base_url=base_url, api_key_env=api_key_env,
            timeout_s=timeout_s, max_tokens=max_tokens,
        )
        super().__init__(cfg, root, **settings)

    @property
    def endpoint(self) -> str:
        return self.base_url + "/responses"

    def _chat(self, prompt: str) -> str:
        data = _post_json(
            self.endpoint,
            {"model": self.model, "input": prompt, "max_output_tokens": self.max_tokens, "store": False},
            {"Authorization": f"Bearer {self._api_key()}"},
            self.timeout_s,
            user_agent=self.user_agent,
        )
        return _final_text(data)


def _final_text(data: Any) -> str:
    """Accept one complete assistant answer. Never echo raw model or server data on failure."""
    if not isinstance(data, dict) or data.get("error") is not None:
        raise RuntimeError("OpenAI Responses API returned an error or an invalid object")
    details = data.get("incomplete_details")
    if data.get("status") != "completed" or details is not None:
        if isinstance(details, dict) and details.get("reason") == "max_output_tokens":
            raise RuntimeError("OpenAI Responses output incomplete: max_output_tokens reached")
        raise RuntimeError("OpenAI Responses request did not complete")
    if not isinstance(data.get("output"), list):
        raise RuntimeError("OpenAI Responses output list is missing")

    answer = None
    for item in data["output"]:
        if not isinstance(item, dict):
            raise RuntimeError("Invalid OpenAI Responses output item")
        if item.get("type") == "reasoning":
            if item.get("status") not in (None, "completed"):
                raise RuntimeError("OpenAI Responses reasoning did not complete")
            continue
        if (item.get("type") != "message" or item.get("role") != "assistant"
                or item.get("status") != "completed" or not isinstance(item.get("content"), list)):
            raise RuntimeError("Expected a completed OpenAI Responses assistant message")
        parts = []
        for part in item["content"]:
            if isinstance(part, dict) and part.get("type") == "refusal":
                raise RuntimeError("OpenAI Responses model refused the request")
            if (not isinstance(part, dict) or part.get("type") != "output_text"
                    or not isinstance(part.get("text"), str)):
                raise RuntimeError("Unexpected non-text OpenAI Responses content")
            parts.append(part["text"])
        if item.get("phase") == "commentary":
            continue
        if item.get("phase") not in (None, "final_answer") or answer is not None:
            raise RuntimeError("Ambiguous OpenAI Responses final answer")
        answer = "".join(parts).strip()
    if not answer:
        raise RuntimeError("OpenAI Responses final text is missing")
    return answer
