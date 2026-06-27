from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models import Document, Folder, Setting
from backend.schemas import DocumentOut, SyncStatus
from backend.services import drive as drive_svc
from backend.services.extractor import count_pdf_pages

router = APIRouter()


# --- Sync status (must be defined before /{id} to avoid route shadowing) ---

@router.get("/sync/status", response_model=SyncStatus)
def sync_status(db: Session = Depends(get_db)):
    row = db.query(Setting).filter_by(key="last_synced_at").first()
    if row:
        return SyncStatus(last_synced_at=datetime.fromisoformat(row.value))
    return SyncStatus(last_synced_at=None)


# --- List ---

@router.get("", response_model=list[DocumentOut])
def list_documents(
    folder_id: Optional[str] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = db.query(Document)
    if folder_id:
        q = q.filter(Document.folder_id == folder_id)
    if search:
        q = q.filter(Document.name.ilike(f"%{search}%"))
    docs = q.order_by(Document.name).all()
    result = []
    for doc in docs:
        out = DocumentOut.model_validate(doc)
        out.analysis_count = len(doc.analyses)
        result.append(out)
    return result


# --- Sync ---

@router.post("/sync")
def sync_drive(background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    if not drive_svc.is_authenticated():
        raise HTTPException(status_code=401, detail="Not authenticated with Google Drive")
    background_tasks.add_task(_do_sync_then_count_pages, db)
    return {"status": "sync started"}


def _do_sync(db: Session) -> None:
    root = drive_svc.find_root_folder()
    if not root:
        return

    existing_folder_ids: set[str] = set()
    existing_file_ids: set[str] = set()

    def _sync_folder(drive_id: str, parent_db_id: Optional[str]) -> None:
        folder_row = db.query(Folder).filter_by(drive_folder_id=drive_id).first()
        if not folder_row:
            # This should only happen for the root's children; root itself isn't stored
            pass

        subfolders, files = drive_svc.list_folder_contents(drive_id)

        for sf in subfolders:
            existing_folder_ids.add(sf["id"])
            row = db.query(Folder).filter_by(drive_folder_id=sf["id"]).first()
            if row:
                row.name = sf["name"]
                row.parent_id = folder_row.id if folder_row else None
            else:
                row = Folder(
                    drive_folder_id=sf["id"],
                    name=sf["name"],
                    parent_id=folder_row.id if folder_row else None,
                )
                db.add(row)
            db.flush()
            _sync_folder(sf["id"], row.id)

        for f in files:
            existing_file_ids.add(f["id"])
            doc = db.query(Document).filter_by(drive_file_id=f["id"]).first()
            if doc:
                doc.name = f["name"]
                doc.mime_type = f["mimeType"]
                doc.drive_url = f.get("webViewLink", "")
                doc.folder_id = folder_row.id if folder_row else None
            else:
                doc = Document(
                    drive_file_id=f["id"],
                    name=f["name"],
                    mime_type=f["mimeType"],
                    drive_url=f.get("webViewLink", ""),
                    folder_id=folder_row.id if folder_row else None,
                )
                db.add(doc)

    # Sync top-level folders under root
    top_subfolders, top_files = drive_svc.list_folder_contents(root["id"])

    for sf in top_subfolders:
        existing_folder_ids.add(sf["id"])
        row = db.query(Folder).filter_by(drive_folder_id=sf["id"]).first()
        if row:
            row.name = sf["name"]
            row.parent_id = None
        else:
            row = Folder(drive_folder_id=sf["id"], name=sf["name"], parent_id=None)
            db.add(row)
        db.flush()
        _sync_folder(sf["id"], row.id)

    for f in top_files:
        existing_file_ids.add(f["id"])
        doc = db.query(Document).filter_by(drive_file_id=f["id"]).first()
        if doc:
            doc.name = f["name"]
            doc.mime_type = f["mimeType"]
            doc.drive_url = f.get("webViewLink", "")
            doc.folder_id = None
        else:
            doc = Document(
                drive_file_id=f["id"],
                name=f["name"],
                mime_type=f["mimeType"],
                drive_url=f.get("webViewLink", ""),
                folder_id=None,
            )
            db.add(doc)

    # Record sync time
    setting = db.query(Setting).filter_by(key="last_synced_at").first()
    if setting:
        setting.value = datetime.utcnow().isoformat()
    else:
        db.add(Setting(key="last_synced_at", value=datetime.utcnow().isoformat()))

    db.commit()


def _do_sync_then_count_pages(db: Session) -> None:
    _do_sync(db)
    _fetch_page_counts()


def _fetch_page_counts() -> None:
    from backend.database import SessionLocal
    db = SessionLocal()
    try:
        pdfs = (
            db.query(Document)
            .filter(Document.mime_type == "application/pdf", Document.page_count.is_(None))
            .all()
        )
        for doc in pdfs:
            try:
                content = drive_svc.download_file(doc.drive_file_id)
                doc.page_count = count_pdf_pages(content)
                db.commit()
            except Exception:
                pass
    finally:
        db.close()


# --- Detail ---

@router.get("/{doc_id}", response_model=DocumentOut)
def get_document(doc_id: str, db: Session = Depends(get_db)):
    doc = db.query(Document).filter_by(id=doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    out = DocumentOut.model_validate(doc)
    out.analysis_count = len(doc.analyses)
    return out
