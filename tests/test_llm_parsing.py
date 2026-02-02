from pathlib import Path

import pytest

from data_mapping_agent.llm import OpenAiClient, call_llm_for_choice
from data_mapping_agent.exceptions import LlmResponseError


class FakeClient(OpenAiClient):
    def __init__(self, responses):
        self.responses = responses
        self.calls = 0

    def chat(self, messages):
        response = self.responses[self.calls]
        self.calls += 1
        return response


class Response:
    def __init__(self, status_code: int, raw_text: str):
        self.status_code = status_code
        self.raw_text = raw_text


def test_markdown_wrapped_json_repair(tmp_path: Path) -> None:
    responses = [
        Response(
            200, "```json\n{\"target_id\": \"id1\", \"rationale\": \"ok\", \"confidence\": 0.7}\n`````"),
        Response(
            200, "{\"target_id\": \"id1\", \"rationale\": \"ok\", \"confidence\": 0.7}"),
    ]
    client = FakeClient(responses)
    choice = call_llm_for_choice(
        client,
        "Column",
        "string",
        ["value"],
        [{"id": "id1", "label": "Label", "description": "", "expected_type": "string"}],
        debug_dir=str(tmp_path),
    )
    assert choice.target_id == "id1"


def test_invalid_json_twice(tmp_path: Path) -> None:
    responses = [
        Response(200, "not json"),
        Response(200, "still bad"),
    ]
    client = FakeClient(responses)
    with pytest.raises(LlmResponseError):
        call_llm_for_choice(
            client,
            "Column",
            "string",
            ["value"],
            [{"id": "id1", "label": "Label",
                "description": "", "expected_type": "string"}],
            debug_dir=str(tmp_path),
        )
    raw = (tmp_path / "raw_llm_response.txt").read_text(encoding="utf-8")
    assert "Status" in raw
