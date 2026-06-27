import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models import Task, Document, Tag
from backend.schemas import TaskCreate, TaskUpdate, TaskOut, TaskBulkTag
from backend.services.tags import get_or_create_tag

logger = logging.getLogger(__name__)

router = APIRouter()

VALID_STATUSES = {"todo", "in_progress", "done"}


def _enrich(task: Task) -> TaskOut:
    out = TaskOut.model_validate(task)
    out.document_name = task.document.name if task.document else None
    return out


@router.get("", response_model=list[TaskOut])
def list_tasks(
    status: Optional[str] = None,
    document_id: Optional[str] = None,
    tag: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = db.query(Task)
    if status:
        q = q.filter(Task.status == status)
    if document_id:
        q = q.filter(Task.document_id == document_id)
    if tag:
        q = q.filter(Task.tags.any(Tag.name == tag))
    tasks = q.order_by(Task.due_date.asc().nullslast(), Task.created_at.asc()).all()
    return [_enrich(t) for t in tasks]


@router.post("/bulk-tag")
def bulk_tag_tasks(body: TaskBulkTag, db: Session = Depends(get_db)):
    if not body.task_ids or not body.tag_names:
        raise HTTPException(status_code=400, detail="task_ids and tag_names are required")
    tags = [get_or_create_tag(db, n) for n in body.tag_names if n.strip()]
    updated = 0
    for task_id in body.task_ids:
        task = db.query(Task).filter_by(id=task_id).first()
        if not task:
            continue
        existing_names = {t.name for t in task.tags}
        for tag in tags:
            if tag.name not in existing_names:
                task.tags.append(tag)
        updated += 1
    db.commit()
    logger.info("Bulk-tagged %d tasks with %s", updated, body.tag_names)
    return {"updated": updated}


@router.post("", response_model=TaskOut, status_code=201)
def create_task(body: TaskCreate, db: Session = Depends(get_db)):
    doc = None
    if body.document_id:
        doc = db.query(Document).filter_by(id=body.document_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")

    task = Task(
        title=body.title,
        description=body.description,
        document_id=body.document_id,
        due_date=body.due_date,
        status="todo",
    )
    db.add(task)

    seen: set[str] = set()
    for name in body.tag_names:
        name = name.strip()
        if name and name not in seen:
            task.tags.append(get_or_create_tag(db, name))
            seen.add(name)

    db.commit()
    db.refresh(task)
    return _enrich(task)


@router.patch("/{task_id}", response_model=TaskOut)
def update_task(task_id: str, body: TaskUpdate, db: Session = Depends(get_db)):
    task = db.query(Task).filter_by(id=task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if body.title is not None:
        task.title = body.title
    if body.description is not None:
        task.description = body.description
    if body.status is not None:
        if body.status not in VALID_STATUSES:
            raise HTTPException(status_code=400, detail=f"Status must be one of {VALID_STATUSES}")
        task.status = body.status
    if body.due_date is not None:
        task.due_date = body.due_date
    if body.tag_names is not None:
        seen: set[str] = set()
        new_tags = []
        for name in body.tag_names:
            name = name.strip()
            if name and name not in seen:
                new_tags.append(get_or_create_tag(db, name))
                seen.add(name)
        task.tags = new_tags
    db.commit()
    db.refresh(task)
    return _enrich(task)


@router.delete("/{task_id}", status_code=204)
def delete_task(task_id: str, db: Session = Depends(get_db)):
    task = db.query(Task).filter_by(id=task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    db.delete(task)
    db.commit()
