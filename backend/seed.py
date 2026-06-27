from sqlalchemy.orm import Session
from backend.database import SessionLocal
from backend.models import AnalysisTemplate, PromptVersion

BUILTIN_TEMPLATES = [
    {
        "name": "Summary",
        "description": "Produces a concise summary of the document covering purpose, key figures, parties involved, and validity period.",
        "produces_tasks": False,
        "prompt_text": (
            "You are reviewing a project document. "
            "Produce a concise summary (max 200 words) covering: purpose of the document, "
            "key figures or amounts, parties involved, and validity period if applicable. "
            "Return your response as JSON: {\"summary\": \"...\"}"
        ),
    },
    {
        "name": "Action Points",
        "description": "Extracts every action item, deadline, or follow-up required from the document.",
        "produces_tasks": True,
        "prompt_text": (
            "You are reviewing a project document. "
            "Extract every action item, deadline, or follow-up required. "
            "Return a JSON object with a single key 'items', containing an array where each element has: "
            "title (string), description (string), due_date (ISO 8601 date string or null). "
            "Example: {\"items\": [{\"title\": \"Sign contract\", \"description\": \"...\", \"due_date\": \"2024-09-01\"}]}"
        ),
    },
]


def seed_templates() -> None:
    db: Session = SessionLocal()
    try:
        for tpl in BUILTIN_TEMPLATES:
            existing = db.query(AnalysisTemplate).filter_by(name=tpl["name"]).first()
            if existing:
                continue
            template = AnalysisTemplate(
                name=tpl["name"],
                description=tpl["description"],
                produces_tasks=tpl["produces_tasks"],
                is_builtin=True,
            )
            db.add(template)
            db.flush()
            version = PromptVersion(
                template_id=template.id,
                version_number=1,
                prompt_text=tpl["prompt_text"],
                is_active=True,
            )
            db.add(version)
        db.commit()
    finally:
        db.close()
