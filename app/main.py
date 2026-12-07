from contextlib import asynccontextmanager
import os

from dotenv import load_dotenv
from fastapi import FastAPI

load_dotenv()

from app.database import Base, SessionLocal, engine, ensure_sqlite_indexes
from app.routers import posts, publish, variants
from app.services.scheduler import create_scheduler, recover_due_and_interrupted_slots

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    ensure_sqlite_indexes(engine)
    enable_scheduler = (os.getenv("ENABLE_SCHEDULER") or "true").strip().lower() in {
        "1",
        "true",
        "yes",
    }
    scheduler = None
    if enable_scheduler:
        scheduler = create_scheduler()
        scheduler.start()
        recover_due_and_interrupted_slots(session_factory=SessionLocal)
    app.state.scheduler = scheduler
    try:
        yield
    finally:
        if scheduler is not None and scheduler.running:
            scheduler.shutdown(wait=False)

app = FastAPI(title="Social Media Studio", lifespan=lifespan)
app.include_router(posts.router)
app.include_router(variants.router)
app.include_router(publish.router)