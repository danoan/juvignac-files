import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from backend.database import get_db, SessionLocal
from backend.models import Document, Snap
from backend.schemas import SnapCreate, SnapUpdate, SnapOut
from backend.services import drive as drive_svc
from backend.services import claude as claude_svc
from backend.config import settings

logger = logging.getLogger(__name__)

router = APIRouter()


def _enrich(snap: Snap) -> SnapOut:
    out = SnapOut.model_validate(snap)
    out.document_name = snap.document.name if snap.document else None
    return out


@router.post("", response_model=SnapOut, status_code=201)
def create_snap(
    body: SnapCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter_by(id=body.document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    snap = Snap(
        document_id=doc.id,
        instructions=body.instructions,
        status="pending",
        model=settings.anthropic_model,
    )
    db.add(snap)
    db.commit()
    db.refresh(snap)

    background_tasks.add_task(
        _run_snap,
        snap.id,
        doc.drive_file_id,
        doc.mime_type,
        body.instructions,
    )

    return _enrich(snap)


def _run_snap(snap_id: str, drive_file_id: str, mime_type: str, instructions: str) -> None:
    db = SessionLocal()
    try:
        snap = db.query(Snap).filter_by(id=snap_id).first()
        if not snap:
            return

        snap.status = "running"
        db.commit()

        content = drive_svc.download_file(drive_file_id)
        result = claude_svc.run_snap(content, mime_type, instructions)

        snap.title = result.get("title", "Untitled snap")
        snap.content = result.get("content", "")
        snap.status = "done"
        db.commit()
        logger.info("Snap %s completed: %s", snap_id, snap.title)

    except Exception as e:
        logger.exception("Snap %s failed: %s", snap_id, e)
        s = db.query(Snap).filter_by(id=snap_id).first()
        if s:
            s.status = "error"
            s.content = str(e)
            db.commit()
    finally:
        db.close()


@router.get("", response_model=list[SnapOut])
def list_snaps(
    document_id: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = db.query(Snap)
    if document_id:
        q = q.filter(Snap.document_id == document_id)
    snaps = q.order_by(Snap.created_at.desc()).all()
    return [_enrich(s) for s in snaps]


@router.get("/{snap_id}", response_model=SnapOut)
def get_snap(snap_id: str, db: Session = Depends(get_db)):
    snap = db.query(Snap).filter_by(id=snap_id).first()
    if not snap:
        raise HTTPException(status_code=404, detail="Snap not found")
    return _enrich(snap)


@router.patch("/{snap_id}", response_model=SnapOut)
def update_snap(snap_id: str, body: SnapUpdate, db: Session = Depends(get_db)):
    snap = db.query(Snap).filter_by(id=snap_id).first()
    if not snap:
        raise HTTPException(status_code=404, detail="Snap not found")
    if body.title is not None:
        snap.title = body.title
    db.commit()
    db.refresh(snap)
    return _enrich(snap)


@router.delete("/{snap_id}", status_code=204)
def delete_snap(snap_id: str, db: Session = Depends(get_db)):
    snap = db.query(Snap).filter_by(id=snap_id).first()
    if not snap:
        raise HTTPException(status_code=404, detail="Snap not found")
    if snap.status == "running":
        raise HTTPException(status_code=409, detail="Cannot delete a running snap")
    db.delete(snap)
    db.commit()
    logger.info("Snap %s deleted", snap_id)
