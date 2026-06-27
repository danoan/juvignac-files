import json
import logging
from datetime import date
from typing import Any, Optional

from pydantic import BaseModel, ValidationError, field_validator

logger = logging.getLogger(__name__)

# ── Field alias tables ────────────────────────────────────────────────────────

TITLE_VARIANTS: frozenset[str] = frozenset({"title", "name", "task", "action", "item"})
DESC_VARIANTS: frozenset[str] = frozenset({"description", "desc", "details", "notes", "body"})
DUE_DATE_VARIANTS: frozenset[str] = frozenset({"due_date", "due", "deadline", "date", "target_date", "due_by"})

# Ordered by preference — first matching key wins when unwrapping a container dict
CONTAINER_KEYS: tuple[str, ...] = ("items", "action_points", "actions", "tasks", "results")


# ── Normalised task item ──────────────────────────────────────────────────────

class TaskItem(BaseModel):
    """Essential fields extracted from one LLM-produced task object."""

    title: str
    description: str = ""
    due_date: Optional[date] = None

    model_config = {"extra": "ignore"}

    @field_validator("due_date", mode="before")
    @classmethod
    def _coerce_date(cls, v: Any) -> Optional[date]:
        if v is None or v == "":
            return None
        if isinstance(v, date):
            return v
        try:
            return date.fromisoformat(str(v)[:10])
        except (ValueError, TypeError):
            logger.warning("Could not parse due_date value %r — storing as null", v)
            return None

    @classmethod
    def from_raw_dict(cls, raw: dict) -> "TaskItem":
        """Build a TaskItem by mapping variant field names to canonical names."""
        normalised: dict[str, Any] = {}
        for key, val in raw.items():
            k = key.lower().strip()
            if k in TITLE_VARIANTS and "title" not in normalised:
                normalised["title"] = val
            elif k in DESC_VARIANTS and "description" not in normalised:
                normalised["description"] = val
            elif k in DUE_DATE_VARIANTS and "due_date" not in normalised:
                normalised["due_date"] = val
            # All other keys are ignored (extra="ignore" handles any that slip through)
        return cls(**normalised)


# ── Parser ────────────────────────────────────────────────────────────────────

class TaskListParser:
    """
    Stateless parser that converts a raw LLM JSON string into a list of TaskItem.

    To add a new output type, create an analogous <X>Item model and <X>Parser
    following this same pattern.
    """

    TOOL_NAME = "extract_tasks"

    @classmethod
    def tool_definition(cls) -> dict:
        """Anthropic tool definition used to enforce structured output via tool use."""
        return {
            "name": cls.TOOL_NAME,
            "description": "Extract action items from the document as a structured list.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "items": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "title":       {"type": "string"},
                                "description": {"type": "string"},
                                "due_date":    {
                                    "type": ["string", "null"],
                                    "description": "ISO 8601 date (YYYY-MM-DD) or null",
                                },
                            },
                            "required": ["title", "description", "due_date"],
                        },
                    }
                },
                "required": ["items"],
            },
        }

    def parse(self, raw: str) -> list[TaskItem]:
        """Parse raw JSON string and return validated TaskItem list."""
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            raise ValueError(f"Output is not valid JSON: {e}") from e

        candidates = self._extract_list(data)

        result: list[TaskItem] = []
        for entry in candidates:
            if not isinstance(entry, dict):
                logger.warning("Skipping non-dict entry in task list: %r", entry)
                continue
            try:
                item = TaskItem.from_raw_dict(entry)
                if not item.title:
                    logger.warning("Skipping item with empty title: %r", entry)
                    continue
                result.append(item)
            except ValidationError as exc:
                logger.warning("Skipping item due to validation error (%s): %r", exc, entry)

        return result

    def _extract_list(self, data: Any) -> list:
        """Locate the list of task objects inside the parsed JSON."""
        if isinstance(data, list):
            return data

        if isinstance(data, dict):
            # Try known container keys in preference order
            for key in CONTAINER_KEYS:
                if key in data and isinstance(data[key], list):
                    return data[key]
            # Fallback: first list-valued key found
            for val in data.values():
                if isinstance(val, list):
                    return val

        raise ValueError(
            f"Could not locate a list of task objects in the output "
            f"(got {type(data).__name__})"
        )
