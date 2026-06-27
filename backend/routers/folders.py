from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models import Folder, Document
from backend.schemas import FolderNode

router = APIRouter()


def _build_tree(folders: list[Folder], doc_counts: dict[str, int], parent_id: str | None) -> list[FolderNode]:
    nodes = []
    for f in folders:
        if f.parent_id == parent_id:
            children = _build_tree(folders, doc_counts, f.id)
            # Count includes documents in all descendant folders
            total = doc_counts.get(f.id, 0) + sum(c.document_count for c in children)
            node = FolderNode(
                id=f.id,
                name=f.name,
                drive_folder_id=f.drive_folder_id,
                children=children,
                document_count=total,
            )
            nodes.append(node)
    nodes.sort(key=lambda n: n.name.lower())
    return nodes


@router.get("", response_model=list[FolderNode])
def get_folder_tree(db: Session = Depends(get_db)):
    folders = db.query(Folder).all()
    counts_rows = (
        db.query(Document.folder_id, Document.id)
        .filter(Document.folder_id.isnot(None))
        .all()
    )
    doc_counts: dict[str, int] = {}
    for folder_id, _ in counts_rows:
        doc_counts[folder_id] = doc_counts.get(folder_id, 0) + 1

    return _build_tree(folders, doc_counts, None)
