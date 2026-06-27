from sqlalchemy.orm import Session
from backend.models import Tag


def get_or_create_tag(db: Session, name: str) -> Tag:
    name = name.strip()
    if not name:
        raise ValueError("Tag name cannot be empty")
    tag = db.query(Tag).filter_by(name=name).first()
    if not tag:
        tag = Tag(name=name)
        db.add(tag)
    return tag
