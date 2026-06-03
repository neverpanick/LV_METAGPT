import datetime
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

import anthropic
from config import settings
from db.database import get_db
from db.models import Project, ScreenSummary, AppUnderstandingModel, ProjectFlowchart
from pipeline.screen_parser import ScreenAnalyser

router = APIRouter()


def _get_client() -> anthropic.AsyncAnthropic:
    return anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)


def _summary_to_dict(s: ScreenSummary) -> dict:
    try:
        summary = json.loads(s.summary_json or "{}")
    except Exception:
        summary = {}
    return {
        "id": s.id,
        "project_id": s.project_id,
        "screen_number": s.screen_number,
        "screen_name": s.screen_name,
        "image_path": s.image_path,
        "summary": summary,
        "confirmed": s.confirmed,
        "correction": s.correction or "",
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
    }


# ── Schemas ───────────────────────────────────────────────────────────────────

class AnalyseOneRequest(BaseModel):
    screen_number: int


class CorrectRequest(BaseModel):
    correction: str


class AnswerQuestionsRequest(BaseModel):
    answers: dict  # {"q1": "answer", "q2": "answer"}


class ConfirmFlowchartRequest(BaseModel):
    mermaid_code: str


class UpdateDocumentSectionRequest(BaseModel):
    section: str
    content: str  # JSON-encoded new content for that section key


# ── helpers ───────────────────────────────────────────────────────────────────

def _get_project_or_404(project_id: int, db: Session) -> Project:
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    return p


def _get_confirmed_summaries(project_id: int, db: Session) -> list[dict]:
    rows = (
        db.query(ScreenSummary)
        .filter(ScreenSummary.project_id == project_id, ScreenSummary.confirmed == True)
        .order_by(ScreenSummary.screen_number.asc())
        .all()
    )
    return [json.loads(r.summary_json or "{}") for r in rows]


# ── endpoints ─────────────────────────────────────────────────────────────────

@router.get("/projects/{project_id}/screens")
def list_screens(project_id: int, db: Session = Depends(get_db)):
    _get_project_or_404(project_id, db)
    rows = (
        db.query(ScreenSummary)
        .filter(ScreenSummary.project_id == project_id)
        .order_by(ScreenSummary.screen_number.asc())
        .all()
    )
    return [_summary_to_dict(r) for r in rows]


@router.post("/projects/{project_id}/screens/analyse-one")
async def analyse_one(
    project_id: int,
    body: AnalyseOneRequest,
    db: Session = Depends(get_db),
):
    p = _get_project_or_404(project_id, db)
    screen_paths = json.loads(p.screen_paths or "[]")
    n = body.screen_number

    if n < 1 or n > len(screen_paths):
        raise HTTPException(400, f"Invalid screen number {n}. Project has {len(screen_paths)} screens.")

    image_path = screen_paths[n - 1]

    # Get or create ScreenSummary row
    row = (
        db.query(ScreenSummary)
        .filter(ScreenSummary.project_id == project_id, ScreenSummary.screen_number == n)
        .first()
    )
    if not row:
        row = ScreenSummary(
            project_id=project_id,
            screen_number=n,
            screen_name=f"Screen {n}",
            image_path=image_path,
        )
        db.add(row)
        db.commit()
        db.refresh(row)

    analyser = ScreenAnalyser(_get_client())
    summary = await analyser.analyse_single_screen(
        image_path=image_path,
        screen_name=row.screen_name,
        screen_number=n,
        total_screens=len(screen_paths),
        user_correction=None,
    )

    row.summary_json = json.dumps(summary)
    row.updated_at = datetime.datetime.utcnow()
    db.commit()

    return _summary_to_dict(row)


@router.post("/projects/{project_id}/screens/{screen_number}/confirm")
def confirm_screen(
    project_id: int,
    screen_number: int,
    db: Session = Depends(get_db),
):
    row = (
        db.query(ScreenSummary)
        .filter(ScreenSummary.project_id == project_id, ScreenSummary.screen_number == screen_number)
        .first()
    )
    if not row:
        raise HTTPException(404, "Screen summary not found — analyse it first")
    row.confirmed = True
    row.updated_at = datetime.datetime.utcnow()

    # Rename screen from summary if name wasn't set yet
    summary = json.loads(row.summary_json or "{}")
    if summary.get("screen_name") and row.screen_name == f"Screen {screen_number}":
        pass  # keep user-set name

    db.commit()
    return _summary_to_dict(row)


@router.post("/projects/{project_id}/screens/{screen_number}/rename")
def rename_screen(
    project_id: int,
    screen_number: int,
    name: str,
    db: Session = Depends(get_db),
):
    row = (
        db.query(ScreenSummary)
        .filter(ScreenSummary.project_id == project_id, ScreenSummary.screen_number == screen_number)
        .first()
    )
    if not row:
        raise HTTPException(404, "Screen summary not found")
    row.screen_name = name.strip()
    # Update screen_name inside summary_json too
    summary = json.loads(row.summary_json or "{}")
    summary["screen_name"] = row.screen_name
    row.summary_json = json.dumps(summary)
    row.updated_at = datetime.datetime.utcnow()
    db.commit()
    return _summary_to_dict(row)


@router.post("/projects/{project_id}/screens/{screen_number}/correct")
async def correct_screen(
    project_id: int,
    screen_number: int,
    body: CorrectRequest,
    db: Session = Depends(get_db),
):
    p = _get_project_or_404(project_id, db)
    screen_paths = json.loads(p.screen_paths or "[]")

    row = (
        db.query(ScreenSummary)
        .filter(ScreenSummary.project_id == project_id, ScreenSummary.screen_number == screen_number)
        .first()
    )
    if not row:
        raise HTTPException(404, "Screen summary not found")

    old_summary = json.loads(row.summary_json or "{}")

    analyser = ScreenAnalyser(_get_client())
    new_summary = await analyser.analyse_single_screen(
        image_path=screen_paths[screen_number - 1],
        screen_name=row.screen_name,
        screen_number=screen_number,
        total_screens=len(screen_paths),
        user_correction=body.correction,
    )

    row.summary_json = json.dumps(new_summary)
    row.correction = body.correction
    row.confirmed = False
    row.updated_at = datetime.datetime.utcnow()
    db.commit()

    return {
        "old_summary": old_summary,
        "new_summary": new_summary,
        "screen": _summary_to_dict(row),
    }


@router.post("/projects/{project_id}/screens/connect")
async def connect_screens(project_id: int, db: Session = Depends(get_db)):
    p = _get_project_or_404(project_id, db)
    confirmed = _get_confirmed_summaries(project_id, db)

    if not confirmed:
        raise HTTPException(400, "No confirmed screens found")

    analyser = ScreenAnalyser(_get_client())
    document = await analyser.connect_all_screens(confirmed)

    # Upsert AppUnderstandingModel
    row = db.query(AppUnderstandingModel).filter(AppUnderstandingModel.project_id == project_id).first()
    if not row:
        row = AppUnderstandingModel(project_id=project_id)
        db.add(row)

    questions = document.get("questions", [])
    row.document_json = json.dumps(document)
    row.questions_json = json.dumps(questions)
    row.answers_json = "{}"
    row.confirmed = False
    row.updated_at = datetime.datetime.utcnow()
    db.commit()

    # Update project status
    p.status = "app_understanding"
    db.commit()

    return {
        "document": document,
        "questions": questions,
    }


@router.post("/projects/{project_id}/screens/answer-questions")
def answer_questions(
    project_id: int,
    body: AnswerQuestionsRequest,
    db: Session = Depends(get_db),
):
    row = db.query(AppUnderstandingModel).filter(AppUnderstandingModel.project_id == project_id).first()
    if not row:
        raise HTTPException(404, "App understanding not generated yet")
    row.answers_json = json.dumps(body.answers)
    row.updated_at = datetime.datetime.utcnow()
    db.commit()
    return {"ok": True}


@router.post("/projects/{project_id}/screens/update-section")
def update_document_section(
    project_id: int,
    body: UpdateDocumentSectionRequest,
    db: Session = Depends(get_db),
):
    row = db.query(AppUnderstandingModel).filter(AppUnderstandingModel.project_id == project_id).first()
    if not row:
        raise HTTPException(404, "App understanding not found")
    document = json.loads(row.document_json or "{}")
    try:
        document[body.section] = json.loads(body.content)
    except json.JSONDecodeError:
        document[body.section] = body.content
    row.document_json = json.dumps(document)
    row.updated_at = datetime.datetime.utcnow()
    db.commit()
    return {"ok": True, "document": document}


@router.post("/projects/{project_id}/screens/confirm-understanding")
def confirm_understanding(project_id: int, db: Session = Depends(get_db)):
    p = _get_project_or_404(project_id, db)
    row = db.query(AppUnderstandingModel).filter(AppUnderstandingModel.project_id == project_id).first()
    if not row:
        raise HTTPException(404, "App understanding not found")
    row.confirmed = True
    row.updated_at = datetime.datetime.utcnow()

    db.query(ProjectFlowchart).filter(ProjectFlowchart.project_id == project_id).delete()

    p.status = "flowchart_review"
    db.commit()
    return {"ok": True}


@router.get("/projects/{project_id}/app-understanding")
def get_app_understanding(project_id: int, db: Session = Depends(get_db)):
    row = db.query(AppUnderstandingModel).filter(AppUnderstandingModel.project_id == project_id).first()
    if not row:
        raise HTTPException(404, "App understanding not generated yet")
    return {
        "document": json.loads(row.document_json or "{}"),
        "questions": json.loads(row.questions_json or "[]"),
        "answers": json.loads(row.answers_json or "{}"),
        "confirmed": row.confirmed,
    }


@router.post("/projects/{project_id}/screens/generate-flowchart")
async def generate_flowchart(project_id: int, db: Session = Depends(get_db)):
    p = _get_project_or_404(project_id, db)
    au_row = db.query(AppUnderstandingModel).filter(AppUnderstandingModel.project_id == project_id).first()
    if not au_row:
        raise HTTPException(400, "App understanding must be generated first")

    confirmed = _get_confirmed_summaries(project_id, db)
    app_doc = json.loads(au_row.document_json or "{}")

    analyser = ScreenAnalyser(_get_client())
    mermaid_code = await analyser.generate_flowchart(app_doc, confirmed)

    # Upsert ProjectFlowchart
    fc_row = db.query(ProjectFlowchart).filter(ProjectFlowchart.project_id == project_id).first()
    if not fc_row:
        fc_row = ProjectFlowchart(project_id=project_id)
        db.add(fc_row)
    fc_row.mermaid_code = mermaid_code
    fc_row.confirmed = False
    fc_row.updated_at = datetime.datetime.utcnow()
    db.commit()

    # Update project status
    p.status = "flowchart_review"
    db.commit()

    return {"mermaid_code": mermaid_code}


@router.post("/projects/{project_id}/screens/confirm-flowchart")
async def confirm_flowchart(
    project_id: int,
    body: ConfirmFlowchartRequest,
    db: Session = Depends(get_db),
):
    p = _get_project_or_404(project_id, db)

    fc_row = db.query(ProjectFlowchart).filter(ProjectFlowchart.project_id == project_id).first()
    if not fc_row:
        fc_row = ProjectFlowchart(project_id=project_id)
        db.add(fc_row)
    fc_row.mermaid_code = body.mermaid_code
    fc_row.confirmed = True
    fc_row.updated_at = datetime.datetime.utcnow()
    db.commit()

    # Build screen_context for the pipeline
    confirmed_summaries = _get_confirmed_summaries(project_id, db)
    au_row = db.query(AppUnderstandingModel).filter(AppUnderstandingModel.project_id == project_id).first()
    app_doc = json.loads(au_row.document_json) if au_row else {}
    answers = json.loads(au_row.answers_json) if au_row else {}

    screen_context = {
        "confirmed_summaries": confirmed_summaries,
        "app_understanding": app_doc,
        "answers": answers,
        "flowchart": body.mermaid_code,
    }

    # Update project status and start the pipeline
    p.status = "planning"
    db.commit()

    screen_paths = json.loads(p.screen_paths or "[]")
    from pipeline.runner import start_pipeline
    await start_pipeline(p.id, p.requirement, screen_paths, screen_context=screen_context)

    return {"ok": True}


@router.get("/projects/{project_id}/flowchart")
def get_flowchart(project_id: int, db: Session = Depends(get_db)):
    row = db.query(ProjectFlowchart).filter(ProjectFlowchart.project_id == project_id).first()
    if not row:
        raise HTTPException(404, "Flowchart not generated yet")
    return {"mermaid_code": row.mermaid_code, "confirmed": row.confirmed}
