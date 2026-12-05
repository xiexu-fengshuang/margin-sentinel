"""Vendor-neutral LLM adapter for datasheet extraction and remediation text.

Modes
-----
none      No model call. Only rule-template suggestions are produced.
fixture   Offline fixtures (clearly labelled as fixtures, not model output).
openai    Any OpenAI-compatible /chat/completions endpoint.
host      The CLI never calls a model; the host agent (Qoder / Claude Code /
          Codex ...) writes responses to a JSON file which is then applied.

No mode pretends that fixture data came from a real model.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

EXTRACTION_PROMPT = """You are an electronics datasheet extraction tool.
Return ONLY a JSON object with these keys:
  voltage_max_v (number or null), power_w (number or null),
  current_rating_a (number or null), evidence (short quote), confidence (0-1).
Use absolute maximum ratings or rated values. If a value is not stated, use null.
Do not guess. Part: {part}
Datasheet text:
---
{text}
---"""

SUGGESTION_PROMPT = """You are a hardware review assistant. Rewrite the remediation
advice for one review finding. Keep it under 80 Chinese characters, concrete,
and do not invent new measurements. Return plain text only.
Finding JSON: {finding}
"""


@dataclass
class LLMResult:
    values: dict[str, Any]
    source: str
    evidence: str = ""
    confidence: float | None = None
    raw: dict[str, Any] = field(default_factory=dict)


class LLMAdapter:
    mode = "none"

    def __init__(self, cfg: dict[str, Any], root: Path):
        self.cfg = cfg
        self.root = root

    # -- datasheet ---------------------------------------------------------
    def extract_ratings(self, part: str, text: str, request_id: str) -> LLMResult | None:
        return None

    def build_request(self, part: str, text: str, request_id: str) -> dict[str, Any] | None:
        return None

    # -- remediation -------------------------------------------------------
    def rewrite_suggestion(self, finding: dict[str, Any]) -> LLMResult | None:
        return None


class NoneAdapter(LLMAdapter):
    mode = "none"


class FixtureAdapter(LLMAdapter):
    mode = "fixture"

    def extract_ratings(self, part: str, text: str, request_id: str) -> LLMResult | None:
        path = self.root / "fixtures" / "extractions" / f"{part}.json"
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return LLMResult(
            values={
                "voltage_max_v": data.get("voltage_max_v"),
                "power_w": data.get("power_w"),
                "current_rating_a": data.get("current_rating_a"),
            },
            source="llm-fixture",
            evidence=data.get("evidence", ""),
            confidence=data.get("confidence"),
            raw=data,
        )

    def rewrite_suggestion(self, finding: dict[str, Any]) -> LLMResult | None:
        directory = self.root / "fixtures" / "suggestions"
        names = [f"{finding['id'].replace(':', '__')}.md"]
        if finding.get("designator"):
            names.append(f"{finding['rule']}__{finding['designator']}.md")
        for name in names:
            path = directory / name
            if path.exists():
                return LLMResult(
                    values={}, source="llm-fixture", evidence=path.read_text(encoding="utf-8").strip()
                )
        return None


class HostAdapter(LLMAdapter):
    """Model lives in the host agent; the CLI only prepares/consumes JSON."""

    mode = "host"

    def __init__(self, cfg: dict[str, Any], root: Path, responses_path: Path | None, requests_out: Path | None):
        super().__init__(cfg, root)
        self.responses_path = responses_path
        self.requests_out = requests_out
        self.responses: dict[str, Any] = {}
        if responses_path and responses_path.exists():
            self.responses = json.loads(responses_path.read_text(encoding="utf-8"))
        self.requests: list[dict[str, Any]] = []

    def build_request(self, part: str, text: str, request_id: str) -> dict[str, Any]:
        request = {
            "id": request_id,
            "type": "datasheet_extraction",
            "part": part,
            "prompt": EXTRACTION_PROMPT.format(part=part, text=text),
            "response_schema": {
                "voltage_max_v": "number|null",
                "power_w": "number|null",
                "current_rating_a": "number|null",
                "evidence": "string",
                "confidence": "0-1",
            },
        }
        self.requests.append(request)
        return request

    def extract_ratings(self, part: str, text: str, request_id: str) -> LLMResult | None:
        self.build_request(part, text, request_id)
        payload = self.responses.get(request_id)
        if payload is None:
            return None
        return LLMResult(
            values={
                "voltage_max_v": payload.get("voltage_max_v"),
                "power_w": payload.get("power_w"),
                "current_rating_a": payload.get("current_rating_a"),
            },
            source="llm-host",
            evidence=payload.get("evidence", ""),
            confidence=payload.get("confidence"),
            raw=payload,
        )

    def rewrite_suggestion(self, finding: dict[str, Any]) -> LLMResult | None:
        keys = [f"finding:{finding['id']}"]
        if finding.get("designator"):
            keys.append(f"finding:{finding['rule']}:{finding['designator']}")
        for key in keys:
            payload = self.responses.get(key)
            if payload:
                return LLMResult(values={}, source="llm-host", evidence=str(payload).strip())
        return None

    def flush_requests(self) -> Path | None:
        if not self.requests_out:
            return None
        self.requests_out.parent.mkdir(parents=True, exist_ok=True)
        self.requests_out.write_text(
            json.dumps({"requests": self.requests}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return self.requests_out


class OpenAICompatAdapter(LLMAdapter):
    mode = "openai"

    def _chat(self, prompt: str) -> str:
        base = (self.cfg.get("base_url") or "https://api.openai.com/v1").rstrip("/")
        api_key_env = self.cfg.get("api_key_env", "MARGIN_LLM_API_KEY")
        api_key = os.environ.get(api_key_env)
        if not api_key:
            raise RuntimeError(f"environment variable {api_key_env} is not set")
        body = json.dumps(
            {
                "model": self.cfg.get("model", "gpt-4o-mini"),
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            base + "/chat/completions",
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        timeout = float(self.cfg.get("timeout_s", 60))
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:400]
            raise RuntimeError(f"LLM HTTP {exc.code}: {detail}") from exc
        return data["choices"][0]["message"]["content"]

    @staticmethod
    def _parse_json(text: str) -> dict[str, Any]:
        match = re.search(r"\{.*\}", text, re.S)
        if not match:
            raise ValueError("LLM response did not contain a JSON object")
        return json.loads(match.group(0))

    def extract_ratings(self, part: str, text: str, request_id: str) -> LLMResult | None:
        prompt = EXTRACTION_PROMPT.format(part=part, text=text[:12000])
        payload = self._parse_json(self._chat(prompt))
        return LLMResult(
            values={
                "voltage_max_v": payload.get("voltage_max_v"),
                "power_w": payload.get("power_w"),
                "current_rating_a": payload.get("current_rating_a"),
            },
            source="llm-openai",
            evidence=str(payload.get("evidence", "")),
            confidence=payload.get("confidence"),
            raw=payload,
        )

    def rewrite_suggestion(self, finding: dict[str, Any]) -> LLMResult | None:
        text = self._chat(SUGGESTION_PROMPT.format(finding=json.dumps(finding, ensure_ascii=False)))
        return LLMResult(values={}, source="llm-openai", evidence=text.strip())


def build_adapter(
    mode: str,
    cfg: dict[str, Any],
    root: Path,
    responses_path: Path | None = None,
    requests_out: Path | None = None,
) -> LLMAdapter:
    mode = (mode or "none").lower()
    merged = dict(cfg)
    if mode == "fixture":
        return FixtureAdapter(merged, root)
    if mode == "host":
        return HostAdapter(merged, root, responses_path, requests_out)
    if mode == "openai":
        return OpenAICompatAdapter(merged, root)
    if mode == "none":
        return NoneAdapter(merged, root)
    raise ValueError(f"unknown LLM mode: {mode}")


def read_datasheet_text(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        try:
            result = subprocess.run(
                ["pdftotext", "-layout", str(path), "-"],
                capture_output=True,
                check=True,
                text=True,
            )
            return result.stdout
        except (OSError, subprocess.CalledProcessError) as exc:
            raise RuntimeError(f"failed to extract PDF text from {path}: {exc}") from exc
    return path.read_text(encoding="utf-8", errors="replace")
