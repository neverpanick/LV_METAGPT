import os
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from .models import Base, AppSettings

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./agentforge.db")

_connect_args = {"check_same_thread": False} if "sqlite" in DATABASE_URL else {}

engine = create_engine(DATABASE_URL, connect_args=_connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


_PROJECT_COLUMN_DDL = {
    "platform": "VARCHAR(40) DEFAULT 'web'",
    "tech_stack": "VARCHAR(60) DEFAULT 'nextjs_react'",
    "sub_options": "TEXT DEFAULT '{}'",
    "app_id": "VARCHAR(120) DEFAULT ''",
    "version_name": "VARCHAR(40) DEFAULT '1.0.0'",
    "version_code": "INTEGER DEFAULT 1",
    "backend_language": "VARCHAR(40) DEFAULT 'python'",
    "frontend_language": "VARCHAR(40) DEFAULT 'typescript'",
    "completed_at": "DATETIME",
    "build_data": "TEXT",
    "build_status": "VARCHAR(40) DEFAULT ''",
}


def _migrate_projects_table() -> None:
    """Add Day 7 columns to projects table if they don't already exist."""
    inspector = inspect(engine)
    if "projects" not in inspector.get_table_names():
        return
    existing = {c["name"] for c in inspector.get_columns("projects")}
    with engine.begin() as conn:
        for col, ddl in _PROJECT_COLUMN_DDL.items():
            if col not in existing:
                conn.execute(text(f"ALTER TABLE projects ADD COLUMN {col} {ddl}"))


def _ensure_settings_row() -> None:
    """Insert the singleton AppSettings row if it doesn't exist."""
    db = SessionLocal()
    try:
        row = db.query(AppSettings).filter(AppSettings.id == 1).first()
        if not row:
            db.add(AppSettings(id=1))
            db.commit()
    finally:
        db.close()


def create_tables() -> None:
    Base.metadata.create_all(bind=engine)
    _migrate_projects_table()
    _ensure_settings_row()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
