import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
from fastapi.staticfiles import StaticFiles
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from backend.database import engine
from backend.models import Base
from backend.seed import seed_templates
from backend.services.notifier import check_and_notify
from backend.routers import auth, folders, documents, analyses, templates, tasks, tags, snaps


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    seed_templates()

    scheduler = AsyncIOScheduler()
    scheduler.add_job(check_and_notify, "cron", hour=8, minute=0)
    scheduler.start()

    yield

    scheduler.shutdown()


app = FastAPI(title="Juvignac Dashboard", lifespan=lifespan)

app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(folders.router, prefix="/api/folders", tags=["folders"])
app.include_router(documents.router, prefix="/api/documents", tags=["documents"])
app.include_router(analyses.router, prefix="/api", tags=["analyses"])
app.include_router(templates.router, prefix="/api/templates", tags=["templates"])
app.include_router(tasks.router, prefix="/api/tasks", tags=["tasks"])
app.include_router(tags.router, prefix="/api/tags", tags=["tags"])
app.include_router(snaps.router, prefix="/api/snaps", tags=["snaps"])

app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
