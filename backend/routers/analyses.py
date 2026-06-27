import logging
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models import Document, Analysis, AnalysisTemplate, PromptVersion, Task
from backend.schemas import AnalysisTrigger, AnalysisOut
from backend.services import drive as drive_svc
from backend.services import claude as claude_svc
from backend.services.parsers import TaskListParser
from backend.config import settings

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/documents/{doc_id}/analyses", response_model=AnalysisOut)
def trigger_analysis(
    doc_id: str,
    body: AnalysisTrigger,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter_by(id=doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    template = db.query(AnalysisTemplate).filter_by(id=body.template_id).first()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")

    active_version = (
        db.query(PromptVersion)
        .filter_by(template_id=template.id, is_active=True)
        .first()
    )
    if not active_version:
        raise HTTPException(status_code=400, detail="Template has no active prompt version")

    analysis = Analysis(
        document_id=doc.id,
        template_id=template.id,
        prompt_version_id=active_version.id,
        status="pending",
        model=settings.anthropic_model,
    )
    db.add(analysis)
    db.commit()
    db.refresh(analysis)

    background_tasks.add_task(
        _run_analysis,
        analysis.id,
        doc.drive_file_id,
        doc.mime_type,
        active_version.prompt_text,
        template.produces_tasks,
    )

    out = AnalysisOut.model_validate(analysis)
    out.template_name = template.name
    return out


def _run_analysis(
    analysis_id: str,
    drive_file_id: str,
    mime_type: str,
    prompt_text: str,
    produces_tasks: bool,
) -> None:
    from backend.database import SessionLocal
    db = SessionLocal()
    try:
        analysis = db.query(Analysis).filter_by(id=analysis_id).first()
        if not analysis:
            return

        analysis.status = "running"
        db.commit()

        content = drive_svc.download_file(drive_file_id)
        if produces_tasks:
            raw = claude_svc.run_analysis_structured(
                content, mime_type, prompt_text,
                TaskListParser.tool_definition(),
            )
        else:
            raw = claude_svc.run_analysis(content, mime_type, prompt_text)

        analysis.status = "done"
        analysis.content = raw
        db.commit()
        logger.info("Analysis %s completed", analysis_id)

        if produces_tasks:
            count = _create_tasks_from_analysis(db, analysis_id, raw)
            logger.info("Analysis %s created %d task(s)", analysis_id, count)

    except Exception as e:
        logger.exception("Analysis %s failed: %s", analysis_id, e)
        a = db.query(Analysis).filter_by(id=analysis_id).first()
        if a:
            a.status = "error"
            a.content = str(e)
            db.commit()
    finally:
        db.close()


def _create_tasks_from_analysis(db: Session, analysis_id: str, raw: str) -> int:
    """Parse JSON output via TaskListParser and persist Task records."""
    items = TaskListParser().parse(raw)

    if not items:
        logger.warning("Analysis %s: no valid task items found in output", analysis_id)
        return 0

    analysis = db.query(Analysis).filter_by(id=analysis_id).first()
    if not analysis:
        raise ValueError(f"Analysis {analysis_id} not found")

    for item in items:
        task = Task(
            document_id=analysis.document_id,
            analysis_id=analysis.id,
            title=item.title,
            description=item.description,
            due_date=item.due_date,
            status="todo",
        )
        db.add(task)

    db.commit()
    return len(items)


@router.post("/analyses/{analysis_id}/tasks")
def create_tasks_from_analysis(analysis_id: str, db: Session = Depends(get_db)):
    analysis = db.query(Analysis).filter_by(id=analysis_id).first()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")
    if analysis.status != "done" or not analysis.content:
        raise HTTPException(status_code=400, detail="Analysis is not complete")
    try:
        count = _create_tasks_from_analysis(db, analysis_id, analysis.content)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    logger.info("Manual task creation for analysis %s: %d task(s)", analysis_id, count)
    return {"created": count}


@router.get("/documents/{doc_id}/analyses", response_model=list[AnalysisOut])
def list_analyses(doc_id: str, db: Session = Depends(get_db)):
    doc = db.query(Document).filter_by(id=doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    analyses = (
        db.query(Analysis)
        .filter_by(document_id=doc_id)
        .order_by(Analysis.created_at.desc())
        .all()
    )
    result = []
    for a in analyses:
        out = AnalysisOut.model_validate(a)
        out.template_name = a.template.name if a.template else None
        result.append(out)
    return result


@router.get("/analyses/{analysis_id}", response_model=AnalysisOut)
def get_analysis(analysis_id: str, db: Session = Depends(get_db)):
    analysis = db.query(Analysis).filter_by(id=analysis_id).first()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")
    out = AnalysisOut.model_validate(analysis)
    out.template_name = analysis.template.name if analysis.template else None
    return out


@router.delete("/analyses/{analysis_id}", status_code=204)
def delete_analysis(analysis_id: str, db: Session = Depends(get_db)):
    analysis = db.query(Analysis).filter_by(id=analysis_id).first()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")
    if analysis.status == "running":
        raise HTTPException(status_code=409, detail="Cannot delete a running analysis")
    for task in analysis.tasks:
        task.analysis_id = None
    db.delete(analysis)
    db.commit()
    logger.info("Analysis %s deleted", analysis_id)
