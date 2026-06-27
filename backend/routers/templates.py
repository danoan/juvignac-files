from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models import AnalysisTemplate, PromptVersion
from backend.schemas import TemplateCreate, TemplateUpdate, TemplateOut, PromptVersionCreate, PromptVersionOut

router = APIRouter()


@router.get("", response_model=list[TemplateOut])
def list_templates(db: Session = Depends(get_db)):
    return db.query(AnalysisTemplate).order_by(AnalysisTemplate.name).all()


@router.post("", response_model=TemplateOut, status_code=201)
def create_template(body: TemplateCreate, db: Session = Depends(get_db)):
    template = AnalysisTemplate(
        name=body.name,
        description=body.description,
        produces_tasks=body.produces_tasks,
        is_builtin=False,
    )
    db.add(template)
    db.commit()
    db.refresh(template)
    return template


@router.get("/{template_id}", response_model=TemplateOut)
def get_template(template_id: str, db: Session = Depends(get_db)):
    t = db.query(AnalysisTemplate).filter_by(id=template_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Template not found")
    return t


@router.patch("/{template_id}", response_model=TemplateOut)
def update_template(template_id: str, body: TemplateUpdate, db: Session = Depends(get_db)):
    t = db.query(AnalysisTemplate).filter_by(id=template_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Template not found")
    if body.name is not None:
        t.name = body.name
    if body.description is not None:
        t.description = body.description
    if body.produces_tasks is not None:
        t.produces_tasks = body.produces_tasks
    db.commit()
    db.refresh(t)
    return t


@router.delete("/{template_id}", status_code=204)
def delete_template(template_id: str, db: Session = Depends(get_db)):
    t = db.query(AnalysisTemplate).filter_by(id=template_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Template not found")
    if t.is_builtin:
        raise HTTPException(status_code=400, detail="Built-in templates cannot be deleted")
    db.delete(t)
    db.commit()


@router.post("/{template_id}/versions", response_model=PromptVersionOut, status_code=201)
def create_version(template_id: str, body: PromptVersionCreate, db: Session = Depends(get_db)):
    t = db.query(AnalysisTemplate).filter_by(id=template_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Template not found")

    max_num = db.query(func.max(PromptVersion.version_number)).filter_by(template_id=template_id).scalar() or 0

    # Deactivate all existing versions
    db.query(PromptVersion).filter_by(template_id=template_id, is_active=True).update({"is_active": False})

    version = PromptVersion(
        template_id=template_id,
        version_number=max_num + 1,
        prompt_text=body.prompt_text,
        is_active=True,
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    return version


@router.patch("/{template_id}/versions/{version_id}", response_model=PromptVersionOut)
def set_active_version(template_id: str, version_id: str, db: Session = Depends(get_db)):
    version = db.query(PromptVersion).filter_by(id=version_id, template_id=template_id).first()
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")

    db.query(PromptVersion).filter_by(template_id=template_id, is_active=True).update({"is_active": False})
    version.is_active = True
    db.commit()
    db.refresh(version)
    return version
