"""OpenAI-compatible LLM adapter with strict JSON parsing."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from .exceptions import LlmResponseError
from .io_utils import write_debug_artifact


@dataclass
class LlmChoice:
    target_id: Optional[str]
    rationale: str
    confidence: float
    raw_text: str
    status_code: int


@dataclass
class LlmResult:
    choice: Optional[LlmChoice]
    raw_text: str
    status_code: Optional[int]


class OpenAiClient:
    """OpenAI-compatible chat-completions client."""

    def __init__(self, api_key: str, base_url: str, model: str) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = httpx.Timeout(30.0, connect=10.0)

    def chat(self, messages: List[Dict[str, str]]) -> LlmResult:
        url = f"{self.base_url}/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        payload = {"model": self.model, "messages": messages, "temperature": 0}
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(url, headers=headers, json=payload)
        except httpx.HTTPError as exc:
            raise LlmResponseError(f"LLM request failed: {exc}") from exc

        status_code = response.status_code
        if response.status_code != 200:
            return LlmResult(choice=None, raw_text=response.text, status_code=status_code)

        try:
            data = response.json()
        except ValueError:
            return LlmResult(
                choice=None, raw_text=response.text, status_code=response.status_code
            )
        content = (
            data.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
            .strip()
        )
        return LlmResult(choice=None, raw_text=content, status_code=status_code)


def build_prompt(
    column: str,
    inferred_type: str,
    sample_values: List[str],
    candidates: List[Dict[str, Any]],
) -> List[Dict[str, str]]:
    candidate_lines = [
        f"- id={c['id']} | label={c['label']} | description={c.get('description', '')} | "
        f"expected_type={c.get('expected_type', '')}"
        for c in candidates
    ]
    system = (
        "You are a data mapping assistant. Select the single best candidate id for the "
        "source column or return null if no match. Respond with JSON only."
    )
    user = (
        f"Source column: {column}\n"
        f"Inferred type: {inferred_type}\n"
        f"Sample values: {sample_values}\n\n"
        "Candidates:\n"
        + "\n".join(candidate_lines)
        + "\n\n"
        "Return JSON ONLY with shape: "
        "{\"target_id\": <id or null>, \"rationale\": \"...\", \"confidence\": 0-1}"
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def build_repair_prompt(invalid_response: str) -> List[Dict[str, str]]:
    system = "You are repairing invalid JSON. Return JSON only, no markdown."
    user = (
        "The following response was invalid JSON. Fix it and return only JSON.\n"
        f"Invalid response:\n{invalid_response}"
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def parse_llm_json(raw_text: str) -> Dict[str, Any]:
    return json.loads(raw_text)


def call_llm_for_choice(
    client: OpenAiClient,
    column: str,
    inferred_type: str,
    sample_values: List[str],
    candidates: List[Dict[str, Any]],
    debug_dir: Optional[str] = None,
) -> LlmChoice:
    messages = build_prompt(column, inferred_type, sample_values, candidates)
    result = client.chat(messages)
    if result.status_code != 200:
        if debug_dir:
            write_debug_artifact(
                Path(debug_dir),
                "raw_llm_response.txt",
                f"Status: {result.status_code}\n{result.raw_text}",
            )
        raise LlmResponseError(
            f"LLM returned non-200 status {result.status_code}: {result.raw_text}"
        )

    try:
        payload = parse_llm_json(result.raw_text)
    except json.JSONDecodeError:
        repair_messages = build_repair_prompt(result.raw_text)
        repair_result = client.chat(repair_messages)
        if repair_result.status_code != 200:
            if debug_dir:
                write_debug_artifact(
                    Path(debug_dir),
                    "raw_llm_response.txt",
                    f"Status: {repair_result.status_code}\n{repair_result.raw_text}",
                )
            raise LlmResponseError(
                f"LLM returned non-200 status {repair_result.status_code}: "
                f"{repair_result.raw_text}"
            )
        try:
            payload = parse_llm_json(repair_result.raw_text)
        except json.JSONDecodeError as exc:
            if debug_dir:
                write_debug_artifact(
                    Path(debug_dir),
                    "raw_llm_response.txt",
                    f"Status: {repair_result.status_code}\n{repair_result.raw_text}",
                )
            raise LlmResponseError("LLM returned invalid JSON twice") from exc

    target_id = payload.get("target_id")
    confidence = payload.get("confidence")
    rationale = payload.get("rationale")
    if confidence is None or rationale is None:
        if debug_dir:
            write_debug_artifact(
                Path(debug_dir),
                "raw_llm_response.txt",
                f"Status: {result.status_code}\n{result.raw_text}",
            )
        raise LlmResponseError("LLM response missing required fields")

    if target_id is not None and not isinstance(target_id, str):
        if debug_dir:
            write_debug_artifact(
                Path(debug_dir),
                "raw_llm_response.txt",
                f"Status: {result.status_code}\n{result.raw_text}",
            )
        raise LlmResponseError("LLM response target_id must be string or null")

    return LlmChoice(
        target_id=target_id,
        rationale=str(rationale),
        confidence=float(confidence),
        raw_text=result.raw_text,
        status_code=result.status_code or 200,
    )


def build_client_from_env() -> OpenAiClient:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise LlmResponseError(
            "OPENAI_API_KEY is required when LLM is enabled")
    base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    return OpenAiClient(api_key=api_key, base_url=base_url, model=model)
