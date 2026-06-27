import uuid
from datetime import datetime, date
from sqlalchemy import String, Boolean, Integer, DateTime, Date, ForeignKey, Text, Table, Column
from sqlalchemy.orm import Mapped, mapped_column, relationship
from backend.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


task_tags = Table(
    "task_tags",
    Base.metadata,
    Column("task_id", String(36), ForeignKey("tasks.id"), primary_key=True),
    Column("tag_id",  String(36), ForeignKey("tags.id"),  primary_key=True),
)


class Folder(Base):
    __tablename__ = "folders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    drive_folder_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    name: Mapped[str] = mapped_column(String)
    parent_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("folders.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    parent: Mapped["Folder | None"] = relationship("Folder", back_populates="children", remote_side="Folder.id")
    children: Mapped[list["Folder"]] = relationship("Folder", back_populates="parent")
    documents: Mapped[list["Document"]] = relationship("Document", back_populates="folder")


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    drive_file_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    name: Mapped[str] = mapped_column(String)
    folder_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("folders.id"), nullable=True)
    mime_type: Mapped[str] = mapped_column(String)
    drive_url: Mapped[str] = mapped_column(String)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    folder: Mapped["Folder | None"] = relationship("Folder", back_populates="documents")
    analyses: Mapped[list["Analysis"]] = relationship("Analysis", back_populates="document", cascade="all, delete-orphan")
    tasks: Mapped[list["Task"]] = relationship("Task", back_populates="document")
    snaps: Mapped[list["Snap"]] = relationship("Snap", back_populates="document", cascade="all, delete-orphan")


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[str] = mapped_column(Text)


class AnalysisTemplate(Base):
    __tablename__ = "analysis_templates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String, unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    produces_tasks: Mapped[bool] = mapped_column(Boolean, default=False)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    versions: Mapped[list["PromptVersion"]] = relationship(
        "PromptVersion", back_populates="template", order_by="PromptVersion.version_number", cascade="all, delete-orphan"
    )
    analyses: Mapped[list["Analysis"]] = relationship("Analysis", back_populates="template")


class PromptVersion(Base):
    __tablename__ = "prompt_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    template_id: Mapped[str] = mapped_column(String(36), ForeignKey("analysis_templates.id"))
    version_number: Mapped[int] = mapped_column(Integer)
    prompt_text: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    template: Mapped["AnalysisTemplate"] = relationship("AnalysisTemplate", back_populates="versions")
    analyses: Mapped[list["Analysis"]] = relationship("Analysis", back_populates="prompt_version")


class Analysis(Base):
    __tablename__ = "analyses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(String(36), ForeignKey("documents.id"))
    template_id: Mapped[str] = mapped_column(String(36), ForeignKey("analysis_templates.id"))
    prompt_version_id: Mapped[str] = mapped_column(String(36), ForeignKey("prompt_versions.id"))
    status: Mapped[str] = mapped_column(String, default="pending")
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    model: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    document: Mapped["Document"] = relationship("Document", back_populates="analyses")
    template: Mapped["AnalysisTemplate"] = relationship("AnalysisTemplate", back_populates="analyses")
    prompt_version: Mapped["PromptVersion"] = relationship("PromptVersion", back_populates="analyses")
    tasks: Mapped[list["Task"]] = relationship("Task", back_populates="analysis")


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    document_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("documents.id"), nullable=True)
    analysis_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("analyses.id"), nullable=True)
    title: Mapped[str] = mapped_column(String)
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String, default="todo")
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    document: Mapped["Document | None"] = relationship("Document", back_populates="tasks")
    analysis: Mapped["Analysis | None"] = relationship("Analysis", back_populates="tasks")
    tags: Mapped[list["Tag"]] = relationship("Tag", secondary=task_tags, back_populates="tasks")


class Snap(Base):
    __tablename__ = "snaps"

    id:           Mapped[str]      = mapped_column(String(36), primary_key=True, default=_uuid)
    document_id:  Mapped[str]      = mapped_column(String(36), ForeignKey("documents.id"))
    instructions: Mapped[str]      = mapped_column(Text)
    title:        Mapped[str|None] = mapped_column(String, nullable=True)
    content:      Mapped[str|None] = mapped_column(Text, nullable=True)
    status:       Mapped[str]      = mapped_column(String, default="pending")
    model:        Mapped[str]      = mapped_column(String)
    created_at:   Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at:   Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    document: Mapped["Document"] = relationship("Document", back_populates="snaps")


class Tag(Base):
    __tablename__ = "tags"

    id:   Mapped[str]      = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str]      = mapped_column(String, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    tasks: Mapped[list["Task"]] = relationship("Task", secondary=task_tags, back_populates="tags")
