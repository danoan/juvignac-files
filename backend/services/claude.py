import json
import logging
from typing import Union
import anthropic

from backend.config import settings
from backend.services.extractor import prepare_for_claude

logger = logging.getLogger(__name__)

_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    return _client


def run_analysis(
    file_content: bytes,
    mime_type: str,
    prompt_text: str,
) -> str:
    """
    Run an LLM analysis on a file. Returns the raw JSON string from the model.
    """
    client = _get_client()
    prepared = prepare_for_claude(file_content, mime_type)

    if isinstance(prepared, str):
        # Text-based: include document content in the user message
        user_content = f"{prompt_text}\n\n---\nDocument content:\n{prepared}"
        messages = [{"role": "user", "content": user_content}]
    else:
        # Vision-based: send images + prompt
        messages = [
            {
                "role": "user",
                "content": prepared + [{"type": "text", "text": prompt_text}],
            }
        ]

    response = client.messages.create(
        model=settings.anthropic_model,
        max_tokens=8096,
        messages=messages,
    )

    if response.stop_reason == "max_tokens":
        logger.warning("run_analysis: output was truncated (hit max_tokens)")

    raw = response.content[0].text.strip()

    # Strip markdown code fences if the model wraps the JSON
    if raw.startswith("```"):
        lines = raw.split("\n")
        raw = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])

    return raw


def run_analysis_structured(
    file_content: bytes,
    mime_type: str,
    prompt_text: str,
    tool_definition: dict,
) -> str:
    """
    Run analysis using tool use to guarantee schema-conformant JSON output.
    Returns a JSON string of the tool input — always valid, no fences to strip.
    """
    client = _get_client()
    prepared = prepare_for_claude(file_content, mime_type)

    if isinstance(prepared, str):
        user_content = f"{prompt_text}\n\n---\nDocument content:\n{prepared}"
        messages = [{"role": "user", "content": user_content}]
    else:
        messages = [
            {
                "role": "user",
                "content": prepared + [{"type": "text", "text": prompt_text}],
            }
        ]

    response = client.messages.create(
        model=settings.anthropic_model,
        max_tokens=8096,
        tools=[tool_definition],
        tool_choice={"type": "tool", "name": tool_definition["name"]},
        messages=messages,
    )

    if response.stop_reason == "max_tokens":
        logger.warning("run_analysis_structured: output was truncated (hit max_tokens)")

    for block in response.content:
        if block.type == "tool_use":
            return json.dumps(block.input)

    raise ValueError("Model did not return a tool_use block")


_SNAP_TOOL = {
    "name": "create_snap",
    "description": "Extract a specific piece of information from the document as requested by the user.",
    "input_schema": {
        "type": "object",
        "properties": {
            "title": {
                "type": "string",
                "description": "Short descriptive title for this snap (max 60 chars)",
            },
            "content": {
                "type": "string",
                "description": "The extracted information, verbatim or summarised as needed",
            },
        },
        "required": ["title", "content"],
    },
}


def run_snap(file_content: bytes, mime_type: str, instructions: str) -> dict:
    """Extract a targeted piece of information from a document. Returns {"title": ..., "content": ...}."""
    client = _get_client()
    prepared = prepare_for_claude(file_content, mime_type)

    if isinstance(prepared, str):
        user_content = f"{instructions}\n\n---\nDocument content:\n{prepared}"
        messages = [{"role": "user", "content": user_content}]
    else:
        messages = [
            {
                "role": "user",
                "content": prepared + [{"type": "text", "text": instructions}],
            }
        ]

    response = client.messages.create(
        model=settings.anthropic_model,
        max_tokens=8096,
        tools=[_SNAP_TOOL],
        tool_choice={"type": "tool", "name": _SNAP_TOOL["name"]},
        messages=messages,
    )

    if response.stop_reason == "max_tokens":
        logger.warning("run_snap: output was truncated (hit max_tokens)")

    for block in response.content:
        if block.type == "tool_use":
            return block.input

    raise ValueError("Model did not return a tool_use block")


def parse_json_safe(raw: str) -> dict:
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"raw": raw}
