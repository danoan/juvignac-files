from datetime import datetime, date
from typing import Optional
from pydantic import BaseModel


# --- Folder ---

class FolderNode(BaseModel):
    id: str
    name: str
    drive_folder_id: str
    children: list["FolderNode"] = []
    document_count: int = 0

    model_config = {"from_attributes": True}


# --- Document ---

class DocumentOut(BaseModel):
    id: str
    drive_file_id: str
    name: str
    folder_id: Optional[str]
    mime_type: str
    drive_url: str
    page_count: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    analysis_count: int = 0

    model_config = {"from_attributes": True}


# --- Analysis Template ---

class TemplateCreate(BaseModel):
    name: str
    description: str = ""
    produces_tasks: bool = False


class TemplateUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    produces_tasks: Optional[bool] = None


class PromptVersionOut(BaseModel):
    id: str
    version_number: int
    prompt_text: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class TemplateOut(BaseModel):
    id: str
    name: str
    description: str
    produces_tasks: bool
    is_builtin: bool
    created_at: datetime
    updated_at: datetime
    versions: list[PromptVersionOut] = []

    model_config = {"from_attributes": True}


class PromptVersionCreate(BaseModel):
    prompt_text: str


# --- Analysis ---

class AnalysisTrigger(BaseModel):
    template_id: str


class AnalysisOut(BaseModel):
    id: str
    document_id: str
    template_id: str
    prompt_version_id: str
    status: str
    content: Optional[str]
    model: str
    created_at: datetime
    template_name: Optional[str] = None

    model_config = {"from_attributes": True}


# --- Tag ---

class TagOut(BaseModel):
    id: str
    name: str

    model_config = {"from_attributes": True}


# --- Task ---

class TaskCreate(BaseModel):
    title: str
    description: str = ""
    document_id: Optional[str] = None
    due_date: Optional[date] = None
    tag_names: list[str] = []


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    due_date: Optional[date] = None
    tag_names: Optional[list[str]] = None


class TaskBulkTag(BaseModel):
    task_ids: list[str]
    tag_names: list[str]


class TaskOut(BaseModel):
    id: str
    document_id: Optional[str]
    analysis_id: Optional[str]
    title: str
    description: str
    status: str
    due_date: Optional[date]
    created_at: datetime
    updated_at: datetime
    document_name: Optional[str] = None
    tags: list[TagOut] = []

    model_config = {"from_attributes": True}


# --- Snap ---

class SnapCreate(BaseModel):
    document_id: str
    instructions: str


class SnapUpdate(BaseModel):
    title: Optional[str] = None


class SnapOut(BaseModel):
    id: str
    document_id: str
    instructions: str
    title: Optional[str]
    content: Optional[str]
    status: str
    model: str
    created_at: datetime
    updated_at: datetime
    document_name: Optional[str] = None

    model_config = {"from_attributes": True}


# --- Sync status ---

class SyncStatus(BaseModel):
    last_synced_at: Optional[datetime]
