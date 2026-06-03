import anthropic
from .base_agent import AgentForgeRole, extract_json


class BackendDeveloperRole(AgentForgeRole):
    name: str = "Carlos Rivera"
    profile: str = "BackendDeveloper"
    goal: str = "Generate complete API routes, database schema, and backend code based on the PRD"
    constraints: str = "Secure, clean, well-structured FastAPI code with proper error handling"
    agent_color: str = "pink"
    agent_display_name: str = "Carlos Rivera"

    async def execute(self, context: dict, client: anthropic.AsyncAnthropic, token_callback=None) -> dict:
        ctx = self._context_summary(context)
        cto = context.get("cto_output", {})
        pm = context.get("pm_output", {})

        models_txt = "\n".join(
            f"  - {m.get('model_name','')}: {', '.join(m.get('fields', []))}"
            for m in pm.get("data_models", [])[:8]
        )
        endpoints_txt = "\n".join(
            f"  - {e.get('method','GET')} {e.get('path','/')}: {e.get('description','')}"
            for e in pm.get("api_endpoints", [])[:15]
        )

        prompt = f"""{ctx}

Backend tech: {cto.get('backend_tech', 'FastAPI + Python 3.11')}
Database: {cto.get('database', 'SQLite + SQLAlchemy')}

Data models to implement:
{models_txt or '  - Define appropriate models from the requirement'}

API endpoints to implement:
{endpoints_txt or '  - Standard CRUD for main resources'}

Generate the complete backend codebase. Return ONLY a valid JSON object:
{{
  "files": [
    {{
      "path": "main.py",
      "content": "<full file content>",
      "language": "python"
    }},
    ...more files...
  ],
  "summary": "What was built and key backend decisions made"
}}

CRITICAL — emit files IN THIS EXACT ORDER. Your response is capped at 8000 tokens.
If you run out of space, stop after the last completed file's closing brace.
Putting the SELF-CONTAINED single-file API FIRST guarantees the backend always boots.

EMIT IN THIS ORDER:

1. main.py   ← THE MOST IMPORTANT FILE. Make it a SELF-CONTAINED FastAPI app:
                - all SQLAlchemy models defined inline at the top
                - SessionLocal/engine/create_tables defined inline
                - all routes defined inline with REAL implementations
                - no imports from db/, routers/, middleware/ — those files may
                  not exist if the response truncates
                Every endpoint must have a real body that queries the DB and
                returns a real response. NEVER use `pass`, `TODO`, or "not
                implemented".
2. requirements.txt — fastapi, uvicorn[standard], sqlalchemy, pydantic, python-dotenv, python-multipart, aiofiles
3. .env.example
4. config.py — pydantic-settings Config

ONLY IF YOU STILL HAVE SPACE (otherwise skip):
5. db/models.py, db/database.py, db/schemas.py — only if main.py imports them
6. routers/<resource>.py — only if main.py mounts them
7. middleware/auth.py

Hard rules:
- main.py MUST stand alone — it must boot to a working API even if no other backend file exists
- Return ONLY a valid JSON object with shape {{ "files": [...], "summary": "..." }}"""

        response_text = await self._call_claude(client, prompt, 8192, token_callback)

        data = extract_json(response_text)
        used_fallback = False
        truncated = bool(data and data.get("_truncated"))

        if not data or "files" not in data or not data.get("files"):
            data = {
                "files": self._fallback_files(context, cto, pm),
                "summary": "Backend scaffold generated (minimal — LLM response could not be parsed).",
            }
            used_fallback = True

        for f in data.get("files", []):
            p = f.get("path", "")
            if not p.startswith("backend_generated/"):
                f["path"] = f"backend_generated/{p}"

        count = len(data.get("files", []))
        msg = data.get("summary", f"Backend generated: {count} files.")
        if used_fallback:
            msg = f"⚠️ Backend fell back to a minimal scaffold — the LLM response could not be parsed. The preview may not have a working API. ({count} files)"
        elif truncated:
            msg = f"⚠️ Backend response was truncated — recovered {count} complete files but some intended files may be missing."
        data["message"] = msg
        data["used_fallback"] = used_fallback
        data["truncated"] = truncated
        return data

    def _fallback_files(self, context: dict, cto: dict, pm: dict) -> list:
        req = context.get("requirement", "Application")
        models = pm.get("data_models", [])

        model_classes = []
        for m in models[:5]:
            name = m.get("model_name", "Item")
            fields = m.get("fields", ["id: int", "name: str"])
            field_lines = []
            for fld in fields:
                parts = fld.split(":")
                fname = parts[0].strip().lower().replace(" ", "_")
                ftype = parts[1].strip().lower() if len(parts) > 1 else "str"
                sa_type = {"int": "Integer", "integer": "Integer", "str": "String(255)", "string": "String(255)",
                           "text": "Text", "bool": "Boolean", "float": "Float", "datetime": "DateTime"}.get(ftype, "String(255)")
                if fname == "id":
                    field_lines.append(f"    id = Column(Integer, primary_key=True, index=True)")
                else:
                    field_lines.append(f"    {fname} = Column({sa_type}, nullable=True)")
            model_classes.append(
                f"class {name}(Base):\n"
                f"    __tablename__ = \"{name.lower()}s\"\n"
                + "\n".join(field_lines)
            )

        models_code = "\n\n".join(model_classes) if model_classes else (
            'class Item(Base):\n    __tablename__ = "items"\n    id = Column(Integer, primary_key=True)\n    name = Column(String(255))\n    created_at = Column(DateTime, default=datetime.utcnow)'
        )

        return [
            {
                "path": "main.py",
                "content": f'''from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from db.database import create_tables
from routers import items

app = FastAPI(title="{req[:50]}", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
def startup():
    create_tables()

app.include_router(items.router, prefix="/api")

@app.get("/health")
def health():
    return {{"status": "ok"}}
''',
                "language": "python",
            },
            {
                "path": "db/models.py",
                "content": f'''from datetime import datetime
from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import declarative_base

Base = declarative_base()

{models_code}
''',
                "language": "python",
            },
            {
                "path": "db/database.py",
                "content": '''import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from .models import Base

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./app.db")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def create_tables():
    Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
''',
                "language": "python",
            },
            {
                "path": "requirements.txt",
                "content": "fastapi>=0.104.1\nuvicorn[standard]>=0.24.0\nsqlalchemy>=2.0.23\npydantic>=2.5.0\npydantic-settings>=2.1.0\npython-dotenv>=1.0.0\npython-jose[cryptography]>=3.3.0\npasslib[bcrypt]>=1.7.4\n",
                "language": "text",
            },
            {
                "path": ".env.example",
                "content": "DATABASE_URL=sqlite:///./app.db\nSECRET_KEY=change_me_in_production\n",
                "language": "text",
            },
        ]
