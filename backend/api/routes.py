import datetime
import io
import json
import os
import shutil
import zipfile
from typing import List, Optional

import aiofiles
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from db.database import get_db, SessionLocal
from db.models import Project, ChatMessage
from pipeline.approval_gate import get_gate
from pipeline.orchestrator import PipelineOrchestrator, _orchestrators
from pipeline.runner import start_pipeline, cancel_pipeline, resume_pipeline, _pipeline_tasks

router = APIRouter()

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)


# ── helpers ───────────────────────────────────────────────────────────────────

def _project_to_dict(p: Project) -> dict:
    plan = None
    code = None
    screen_paths = None
    sub_options = {}
    try:
        plan = json.loads(p.plan_data) if p.plan_data else None
    except Exception:
        pass
    try:
        code = json.loads(p.code_data) if p.code_data else None
    except Exception:
        pass
    try:
        screen_paths = json.loads(p.screen_paths) if p.screen_paths else []
    except Exception:
        screen_paths = []
    try:
        sub_options = json.loads(p.sub_options) if p.sub_options else {}
    except Exception:
        sub_options = {}

    file_count = 0
    tests_passed = 0
    tests_total = 0
    if code:
        file_count = len(code.get("files") or [])
        qa = code.get("qa") or {}
        cases = qa.get("test_cases") or []
        tests_total = len(cases)
        tests_passed = sum(1 for c in cases if (c or {}).get("status") == "Pass")

    return {
        "id": p.id,
        "name": p.name,
        "requirement": p.requirement,
        "status": p.status,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "completed_at": p.completed_at.isoformat() if p.completed_at else None,
        "plan_data": plan,
        "code_data": code,
        "screen_paths": screen_paths,
        "platform": p.platform or "web",
        "tech_stack": p.tech_stack or "nextjs_react",
        "sub_options": sub_options,
        "app_id": p.app_id or "",
        "version_name": p.version_name or "1.0.0",
        "version_code": p.version_code or 1,
        "backend_language": p.backend_language or "python",
        "frontend_language": p.frontend_language or "typescript",
        "file_count": file_count,
        "tests_passed": tests_passed,
        "tests_total": tests_total,
    }


def _msg_to_dict(m: ChatMessage) -> dict:
    try:
        data = json.loads(m.msg_data or "{}")
    except Exception:
        data = {}
    return {
        "id": m.id,
        "project_id": m.project_id,
        "agent_role": m.agent_role,
        "agent_name": m.agent_name,
        "message": m.message,
        "type": m.msg_type,
        "color": m.color,
        "data": data,
        "timestamp": m.timestamp.isoformat() if m.timestamp else None,
    }


async def _save_upload(file: UploadFile, dest: str) -> str:
    async with aiofiles.open(dest, "wb") as f:
        content = await file.read()
        await f.write(content)
    return dest




# ── project CRUD ──────────────────────────────────────────────────────────────

@router.get("/projects")
def list_projects(db: Session = Depends(get_db)):
    projects = db.query(Project).order_by(Project.created_at.desc()).all()
    return [_project_to_dict(p) for p in projects]


@router.get("/projects/{project_id}")
def get_project(project_id: int, db: Session = Depends(get_db)):
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    return _project_to_dict(p)


@router.post("/projects")
async def create_project(
    requirement: str = Form(...),
    name: str = Form(default=""),
    platform: str = Form(default="web"),
    tech_stack: str = Form(default="nextjs_react"),
    sub_options: str = Form(default="{}"),
    app_id: str = Form(default=""),
    version_name: str = Form(default="1.0.0"),
    version_code: int = Form(default=1),
    backend_language: str = Form(default="python"),
    frontend_language: str = Form(default="typescript"),
    screens: Optional[List[UploadFile]] = File(default=None),
    db: Session = Depends(get_db),
):
    project_name = name.strip() or requirement[:60].strip()

    try:
        json.loads(sub_options or "{}")
    except Exception:
        sub_options = "{}"

    screen_paths: List[str] = []
    has_screens = bool(screens)
    initial_status = "screen_analysis" if has_screens else "pending"

    project = Project(
        name=project_name,
        requirement=requirement,
        status=initial_status,
        platform=platform,
        tech_stack=tech_stack,
        sub_options=sub_options,
        app_id=app_id,
        version_name=version_name,
        version_code=version_code,
        backend_language=backend_language,
        frontend_language=frontend_language,
    )
    db.add(project)
    db.commit()
    db.refresh(project)

    if has_screens:
        proj_upload_dir = os.path.join(UPLOAD_DIR, str(project.id))
        os.makedirs(proj_upload_dir, exist_ok=True)
        for i, screen in enumerate(screens, 1):
            ext = os.path.splitext(screen.filename or "screen.png")[1] or ".png"
            dest = os.path.join(proj_upload_dir, f"screen_{i}{ext}")
            await _save_upload(screen, dest)
            screen_paths.append(dest)
        project.screen_paths = json.dumps(screen_paths)
        db.commit()
    else:
        await start_pipeline(project.id, requirement, [])

    return _project_to_dict(project)


@router.post("/projects/{project_id}/stop")
async def stop_project(project_id: int, db: Session = Depends(get_db)):
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")

    await cancel_pipeline(project_id)

    if p.status not in ("stopped", "done", "error"):
        p.status = "stopped"
        if p.completed_at is None:
            p.completed_at = datetime.datetime.utcnow()
        db.commit()

    return {"ok": True}


@router.post("/projects/{project_id}/resume")
async def resume_project(project_id: int, db: Session = Depends(get_db)):
    """Restart / continue a stopped or failed project from its last checkpoint."""
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")

    existing = _pipeline_tasks.get(project_id)
    if existing and not existing.done():
        raise HTTPException(status_code=409, detail="This project is already running.")
    if p.status == "done":
        raise HTTPException(status_code=400, detail="Project is already complete — nothing to resume.")

    try:
        screen_paths = json.loads(p.screen_paths) if p.screen_paths else []
    except Exception:
        screen_paths = []

    await resume_pipeline(project_id, p.requirement, screen_paths)
    return {"ok": True, "resumed": True, "from_status": p.status}


@router.delete("/projects/{project_id}")
async def delete_project(project_id: int, db: Session = Depends(get_db)):
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")

    # Stop pipeline first
    await cancel_pipeline(project_id)

    # Delete uploaded files
    upload_dir = os.path.join(UPLOAD_DIR, str(project_id))
    if os.path.exists(upload_dir):
        shutil.rmtree(upload_dir, ignore_errors=True)

    # Delete messages
    db.query(ChatMessage).filter(ChatMessage.project_id == project_id).delete()

    # Delete project
    db.delete(p)
    db.commit()

    return {"ok": True}


# ── approval ──────────────────────────────────────────────────────────────────

@router.post("/projects/{project_id}/approve")
def approve_project(project_id: int, db: Session = Depends(get_db)):
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    if p.status != "awaiting_approval":
        raise HTTPException(status_code=400, detail="Project is not awaiting approval")
    get_gate(project_id).approve()
    return {"ok": True}


@router.post("/projects/{project_id}/revise")
def revise_project(project_id: int, notes: str = Form(...), db: Session = Depends(get_db)):
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    if p.status != "awaiting_approval":
        raise HTTPException(status_code=400, detail="Project is not awaiting approval")
    get_gate(project_id).request_revision(notes)
    return {"ok": True}


# ── agent chat ────────────────────────────────────────────────────────────────

@router.post("/projects/{project_id}/message")
async def send_message(
    project_id: int,
    agent_role: str = Form(...),
    message: str = Form(...),
    db: Session = Depends(get_db),
):
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")

    orchestrator = _orchestrators.get(project_id)
    if orchestrator is None:
        orchestrator = PipelineOrchestrator(project_id=project_id, db=db)

    response = await orchestrator.handle_direct_message(agent_role, message)
    return {"response": response}


# ── messages history ─────────────────────────────────────────────────────────

@router.get("/projects/{project_id}/messages")
def get_messages(project_id: int, db: Session = Depends(get_db)):
    msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.project_id == project_id)
        .order_by(ChatMessage.id.asc())
        .all()
    )
    return [_msg_to_dict(m) for m in msgs]


# ── download ──────────────────────────────────────────────────────────────────

@router.get("/projects/{project_id}/download")
def download_project(project_id: int, db: Session = Depends(get_db)):
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    if not p.code_data:
        raise HTTPException(status_code=400, detail="No generated code available yet")

    try:
        code_data = json.loads(p.code_data)
    except Exception:
        raise HTTPException(status_code=500, detail="Failed to read generated code")

    files = code_data.get("files", [])
    if not files:
        raise HTTPException(status_code=400, detail="No files in generated code")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            zf.writestr(f.get("path", "file.txt"), f.get("content", ""))

    buf.seek(0)
    filename = f"agentforge_{project_id}_{p.name[:20].replace(' ', '_')}.zip"
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
