import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "sqlite:///./socialstudio.db"
)

connect_args = {}

if DATABASE_URL.startswith("sqlite"):
    connect_args = {
        "check_same_thread": False}

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False
)

class Base(DeclarativeBase):
    pass

def ensure_sqlite_indexes(db_engine=engine) -> None:
    if db_engine.dialect.name == "sqlite":
        with db_engine.begin() as conn:
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_publish_attempts_success_key "
                    "ON publish_attempts (idempotency_key) WHERE status = 'success'"
                )
            )

def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()