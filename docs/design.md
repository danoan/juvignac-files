# Juvignac — Dashboard Design Document

## 1. Overview

A web dashboard for managing and analyzing documents stored in Google Drive. Files live in Google Drive (folder: **Juvignac**); the app indexes them, mirrors the Drive folder hierarchy as navigation, runs LLM-powered analyses, and provides a centralized task board extracted from those analyses.

---

## 2. Architecture

```
Browser (HTML / CSS / JS)
        │  HTTP REST
        ▼
FastAPI + Uvicorn (Python)
   ├── Google Drive API  ──►  "Juvignac" folder (OAuth2, read-only)
   ├── Anthropic Claude API  ──►  analysis (summary, action points)
   └── SQLite (via SQLAlchemy)  ──►  folders, documents, analyses, tasks
```

No files are stored permanently on the server. File content is fetched from Drive on-demand (temporarily in memory) and discarded after analysis.

---

## 3. Data Model

### 3.1 Folder

Mirrors the Drive folder hierarchy under "Juvignac". Synced on demand alongside documents.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `drive_folder_id` | TEXT UNIQUE | Google Drive folder ID |
| `name` | TEXT | folder name as it appears in Drive |
| `parent_id` | UUID FK → Folder (nullable) | null = direct child of Juvignac root |
| `created_at` | DATETIME | |
| `updated_at` | DATETIME | |

### 3.2 Document

Mirrors a file in the "Juvignac" Drive folder tree. Synced on demand.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `drive_file_id` | TEXT UNIQUE | Google Drive file ID |
| `name` | TEXT | filename |
| `folder_id` | UUID FK → Folder (nullable) | null = file sits at Juvignac root |
| `mime_type` | TEXT | `application/pdf`, `image/*` |
| `drive_url` | TEXT | direct link to Drive |
| `created_at` | DATETIME | |
| `updated_at` | DATETIME | |

### 3.3 Settings

A key/value store for app-level state.

| Column | Type | Notes |
|---|---|---|
| `key` | TEXT PK | e.g. `last_synced_at` |
| `value` | TEXT | serialized value |

### 3.4 AnalysisTemplate

Defines a type of analysis the user can run on documents. Built-in templates (Summary, Action Points) are seeded on first run; the user can add custom ones.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `name` | TEXT | e.g. "Summary", "Risk Flags" |
| `description` | TEXT | short explanation of what it produces |
| `produces_tasks` | BOOL | if true, output is parsed to create Task records |
| `is_builtin` | BOOL | built-in templates cannot be deleted |
| `created_at` | DATETIME | |
| `updated_at` | DATETIME | |

### 3.5 PromptVersion

Each edit to a template's prompt creates a new version. The active version is used for all new analyses.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `template_id` | UUID FK → AnalysisTemplate | |
| `version_number` | INT | auto-incremented per template |
| `prompt_text` | TEXT | full prompt sent to the LLM |
| `is_active` | BOOL | only one active version per template |
| `created_at` | DATETIME | |

### 3.6 Analysis

One document can have multiple analyses, each tied to the prompt version that produced it.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `document_id` | UUID FK → Document | |
| `template_id` | UUID FK → AnalysisTemplate | |
| `prompt_version_id` | UUID FK → PromptVersion | snapshot of the prompt used |
| `status` | ENUM | `pending`, `running`, `done`, `error` |
| `content` | TEXT (JSON) | structured result |
| `model` | TEXT | e.g. `claude-sonnet-4-6` |
| `created_at` | DATETIME | |

### 3.7 Task

Action points extracted from analyses, plus manually created tasks.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `document_id` | UUID FK → Document (nullable) | source document |
| `analysis_id` | UUID FK → Analysis (nullable) | source analysis |
| `title` | TEXT | |
| `description` | TEXT | |
| `status` | ENUM | `todo`, `in_progress`, `done` |
| `due_date` | DATE (nullable) | |
| `created_at` | DATETIME | |
| `updated_at` | DATETIME | |

---

## 4. Google Drive Integration

**Auth flow**: OAuth2 with `google-auth-oauthlib`. Scope: `drive.readonly`.  
Token is persisted locally (`token.json`). On first run, the user is redirected to Google consent screen.

**Sync**: `POST /documents/sync` recursively traverses the "Juvignac" folder. It upserts the full folder tree first, then upserts all files into their corresponding `Folder` records. Renamed or moved items are updated; deleted items are soft-deleted. `last_synced_at` is written to `Settings` on completion.

**File reading**: Content is downloaded in-memory at analysis time only. PDFs and images are the two supported types.

---

## 5. LLM Analysis Pipeline

Model: `claude-sonnet-4-6` (supports vision for image/scanned-PDF inputs).

### 5.1 File Extraction

| MIME type | Strategy |
|---|---|
| `application/pdf` | Extract text with `pypdf`. If text layer is empty (scanned), fall back to sending the PDF pages as images via Claude vision. |
| `image/*` | Send directly as base64 to Claude vision. |

### 5.2 Built-in Templates (seeded on first run)

**Summary**
> Default prompt: "You are reviewing a project document. Produce a concise summary (max 200 words) covering: purpose of the document, key figures or amounts, parties involved, and validity period if applicable."

Output: `{ "summary": "..." }`

**Action Points** (`produces_tasks: true`)
> Default prompt: "You are reviewing a project document. Extract every action item, deadline, or follow-up required. Return a JSON array where each item has: title, description, and due_date (ISO 8601 or null)."

Output: `{ "items": [{ "title": "...", "description": "...", "due_date": "..." }] }`

### 5.3 Running an Analysis

When an analysis is triggered, the backend uses the **active `PromptVersion`** of the selected template. The `prompt_version_id` is stored on the `Analysis` record so results are always traceable to the exact prompt that produced them.

If `produces_tasks` is true on the template, the backend parses the output and creates `Task` records after the analysis completes.

---

## 6. REST API

### Auth
| Method | Path | Description |
|---|---|---|
| `GET` | `/auth/login` | Redirect to Google OAuth2 consent |
| `GET` | `/auth/callback` | OAuth2 redirect handler |
| `GET` | `/auth/status` | Returns `{ authenticated: bool }` |

### Folders
| Method | Path | Description |
|---|---|---|
| `GET` | `/folders` | Returns the full folder tree (nested JSON) |

### Documents
| Method | Path | Description |
|---|---|---|
| `GET` | `/documents` | List documents (filter: `folder_id`, `search`) |
| `POST` | `/documents/sync` | Re-sync folders + files from Drive |
| `GET` | `/documents/sync/status` | Returns `{ last_synced_at: ISO8601 \| null }` |
| `GET` | `/documents/{id}` | Document detail + list of analyses |

### Analysis Templates
| Method | Path | Description |
|---|---|---|
| `GET` | `/templates` | List all templates |
| `POST` | `/templates` | Create a new template |
| `GET` | `/templates/{id}` | Template detail + version history |
| `PATCH` | `/templates/{id}` | Update name / description / produces_tasks |
| `DELETE` | `/templates/{id}` | Delete (non-built-in only) |
| `POST` | `/templates/{id}/versions` | Save a new prompt version (becomes active) |
| `PATCH` | `/templates/{id}/versions/{vid}` | Set a past version as active |

### Analyses
| Method | Path | Description |
|---|---|---|
| `POST` | `/documents/{id}/analyses` | Trigger analysis `{ "template_id": "..." }` |
| `GET` | `/documents/{id}/analyses` | List analyses for a document |
| `GET` | `/analyses/{id}` | Get single analysis result |

### Tasks
| Method | Path | Description |
|---|---|---|
| `GET` | `/tasks` | List tasks (filter: `status`, `document_id`) |
| `POST` | `/tasks` | Create manual task |
| `PATCH` | `/tasks/{id}` | Update task (status, due_date, title, description) |
| `DELETE` | `/tasks/{id}` | Delete task |

---

## 7. Frontend Structure

Three views, served as static HTML pages by FastAPI (`StaticFiles`).

### 7.1 Document Library (`/`)

Two-panel layout:
- **Left sidebar**: collapsible folder tree mirroring Drive, built from `GET /folders`. Clicking a folder filters the document list to that folder (includes files in sub-folders).
- **Right panel**: document cards for the selected folder. Each card shows filename, mime type icon, and number of analyses run.
- **Header**: "Sync Drive" button + sync status label ("Last synced: X minutes ago", from `GET /documents/sync/status`). Label turns amber if last sync was more than 7 days ago.

### 7.2 Document Detail (`/document.html?id=...`)
- Left: embedded Drive preview (iframe using the Drive preview URL)
- Right:
  - "Run Analysis" buttons: **Summary**, **Action Points**
  - Analysis results accordion (most recent first)
  - Tasks sourced from this document

### 7.3 Task Board (`/tasks.html`)
- Three columns: **To Do · In Progress · Done**
- Cards show: title, source document (linked), due date
- Status dropdown on each card to move it between columns
- "New Task" button for manual entries

### 7.4 Analysis Templates (`/templates.html`)
- List of all templates (built-in marked with a lock icon)
- "New Template" button
- Per template: name, description, `produces_tasks` toggle, active prompt preview
- **Version history panel**: list of all prompt versions with timestamps; click to preview; button to set as active
- **Edit prompt**: opens a textarea to write a new version — saving creates a new `PromptVersion` and sets it active

---

## 8. Project Structure

```
juvignac/
├── .env                      # local secrets — gitignored
├── .env.example              # committed template
├── backend/
│   ├── main.py               # FastAPI app, mounts routers + static files
│   ├── config.py             # pydantic-settings Settings class + singleton
│   ├── database.py           # SQLAlchemy engine + session factory
│   ├── models.py             # SQLAlchemy ORM models
│   ├── schemas.py            # Pydantic request/response schemas
│   ├── seed.py               # Seeds built-in analysis templates on startup
│   ├── routers/
│   │   ├── auth.py
│   │   ├── folders.py
│   │   ├── documents.py
│   │   ├── analyses.py
│   │   ├── templates.py
│   │   └── tasks.py
│   ├── services/
│   │   ├── drive.py          # Google Drive API client + sync logic
│   │   ├── claude.py         # Anthropic API client
│   │   ├── extractor.py      # PDF/image content extraction
│   │   └── notifier.py       # Email notification (due date alerts)
│   └── requirements.txt
└── frontend/
    ├── index.html            # Document library
    ├── document.html         # Document detail
    ├── tasks.html            # Task board
    ├── templates.html        # Analysis template management
    ├── css/
    │   └── style.css
    └── js/
        ├── api.js            # Fetch wrapper for all REST calls
        ├── library.js        # Folder tree + document list
        ├── document.js
        ├── tasks.js
        └── templates.js
```

---

## 9. Configuration

All settings are defined in a single `pydantic-settings` class (`backend/config.py`) and loaded from a `.env` file. A `.env.example` is committed to the repo as a template; `.env` is gitignored.

### 9.1 Settings class (backend/config.py)

```python
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Google OAuth2
    google_client_id: str
    google_client_secret: str
    google_redirect_uri: str = "http://localhost:8000/auth/callback"

    # Google Drive
    drive_root_folder_name: str = "Juvignac"

    # Anthropic
    anthropic_api_key: str
    anthropic_model: str = "claude-sonnet-4-6"

    # Database
    database_url: str = "sqlite:///./juvignac.db"

    # Email notifications
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str
    smtp_password: str           # Gmail app password
    notify_recipient_email: str
    notify_days_ahead: int = 3   # alert when task due within N days

    # App
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    debug: bool = False

settings = Settings()
```

A single `settings` singleton is imported wherever configuration is needed — no `os.getenv()` calls scattered through the codebase.

### 9.2 .env.example

```dotenv
# Google OAuth2 — https://console.cloud.google.com/
GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=your-client-secret
GOOGLE_REDIRECT_URI=http://localhost:8000/auth/callback

# Google Drive
DRIVE_ROOT_FOLDER_NAME=Juvignac

# Anthropic — https://console.anthropic.com/
ANTHROPIC_API_KEY=sk-ant-...
ANTHROPIC_MODEL=claude-sonnet-4-6

# Database (SQLite file path)
DATABASE_URL=sqlite:///./juvignac.db

# Email notifications (Gmail SMTP with an App Password)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=you@gmail.com
SMTP_PASSWORD=your-app-password
NOTIFY_RECIPIENT_EMAIL=you@gmail.com
NOTIFY_DAYS_AHEAD=3

# App server
APP_HOST=127.0.0.1
APP_PORT=8000
DEBUG=false
```

---

## 10. Key Dependencies

| Package | Purpose |
|---|---|
| `fastapi` | Web framework |
| `uvicorn` | ASGI server |
| `sqlalchemy` | ORM + SQLite |
| `pydantic-settings` | Settings class loaded from `.env` |
| `google-auth-oauthlib` | OAuth2 flow |
| `google-api-python-client` | Drive API |
| `anthropic` | Claude API |
| `pypdf` | PDF text extraction |
| `pillow` | Image handling |
| `apscheduler` | In-process scheduler for daily due-date email checks |

---

## 11. Open Items / Future Enhancements

- **Background tasks**: Use FastAPI `BackgroundTasks` (asyncio, zero infrastructure) for analysis jobs. Upgrade to `arq` + Redis only if job persistence across server restarts becomes necessary.
- **Email notifications**: APScheduler runs a daily job that finds tasks due within 3 days and sends an alert via Gmail SMTP. SMTP credentials are configured via environment variables. Notification recipient is the single app user.
- Additional analysis types: **Risk Flags**, **Cost Comparison**
