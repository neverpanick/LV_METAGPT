"""Settings + connection tests + integration suggestions."""
import asyncio
import datetime
import os
import shutil
from typing import Optional

import anthropic
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from config import settings as env_settings
from db.database import get_db
from db.models import AppSettings, IntegrationSuggestion

router = APIRouter()


# ── schemas ───────────────────────────────────────────────────────────────────

class SettingsPayload(BaseModel):
    anthropic_api_key: Optional[str] = None
    default_model: Optional[str] = None
    max_tokens_per_agent: Optional[int] = None

    default_platform: Optional[str] = None
    default_backend: Optional[str] = None
    default_frontend: Optional[str] = None
    flutter_sdk_path: Optional[str] = None
    android_sdk_path: Optional[str] = None
    default_app_id_prefix: Optional[str] = None

    theme: Optional[str] = None
    conversation_speed: Optional[str] = None
    auto_approve_brainstorm: Optional[bool] = None
    max_bug_fix_iterations: Optional[int] = None
    notification_sound: Optional[bool] = None
    save_conversation_history: Optional[bool] = None
    auto_save_interval_secs: Optional[int] = None


class TestConnectionPayload(BaseModel):
    api_key: Optional[str] = None
    model: Optional[str] = None


class SuggestionPayload(BaseModel):
    text: str


def _settings_to_dict(row: AppSettings) -> dict:
    return {
        "anthropic_api_key": row.anthropic_api_key or "",
        "default_model": row.default_model,
        "max_tokens_per_agent": row.max_tokens_per_agent,
        "default_platform": row.default_platform,
        "default_backend": row.default_backend,
        "default_frontend": row.default_frontend,
        "flutter_sdk_path": row.flutter_sdk_path or "",
        "android_sdk_path": row.android_sdk_path or "",
        "default_app_id_prefix": row.default_app_id_prefix or "",
        "theme": row.theme,
        "conversation_speed": row.conversation_speed,
        "auto_approve_brainstorm": bool(row.auto_approve_brainstorm),
        "max_bug_fix_iterations": row.max_bug_fix_iterations,
        "notification_sound": bool(row.notification_sound),
        "save_conversation_history": bool(row.save_conversation_history),
        "auto_save_interval_secs": row.auto_save_interval_secs,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _get_row(db: Session) -> AppSettings:
    row = db.query(AppSettings).filter(AppSettings.id == 1).first()
    if not row:
        row = AppSettings(id=1)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


# ── settings CRUD ─────────────────────────────────────────────────────────────

@router.get("/settings")
def get_settings(db: Session = Depends(get_db)):
    row = _get_row(db)
    return _settings_to_dict(row)


@router.put("/settings")
def update_settings(payload: SettingsPayload, db: Session = Depends(get_db)):
    row = _get_row(db)
    data = payload.model_dump(exclude_none=True)
    for key, value in data.items():
        setattr(row, key, value)
    row.updated_at = datetime.datetime.utcnow()
    db.commit()
    db.refresh(row)
    return _settings_to_dict(row)


# ── connection + tooling checks ───────────────────────────────────────────────

@router.post("/settings/test-connection")
async def test_connection(payload: TestConnectionPayload, db: Session = Depends(get_db)):
    row = _get_row(db)
    api_key = (payload.api_key or row.anthropic_api_key or env_settings.anthropic_api_key or "").strip()
    model = (payload.model or row.default_model or "claude-sonnet-4-6").strip()
    if not api_key:
        return {"ok": False, "model": model, "error": "No API key configured"}
    try:
        client = anthropic.AsyncAnthropic(api_key=api_key)
        resp = await client.messages.create(
            model=model,
            max_tokens=8,
            messages=[{"role": "user", "content": "ping"}],
        )
        return {
            "ok": True,
            "model": model,
            "id": resp.id,
            "stop_reason": resp.stop_reason,
        }
    except anthropic.AuthenticationError as exc:
        return {"ok": False, "model": model, "error": f"Authentication failed: {exc}"}
    except anthropic.NotFoundError as exc:
        return {"ok": False, "model": model, "error": f"Model not found: {exc}"}
    except anthropic.APIError as exc:
        return {"ok": False, "model": model, "error": f"API error: {exc}"}
    except Exception as exc:
        return {"ok": False, "model": model, "error": str(exc)}


async def _run_subprocess(cmd: list[str], timeout: float = 10.0) -> dict:
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            return {"ok": False, "exit_code": -1, "stdout": "", "stderr": "timeout"}
        return {
            "ok": proc.returncode == 0,
            "exit_code": proc.returncode,
            "stdout": stdout.decode("utf-8", errors="replace"),
            "stderr": stderr.decode("utf-8", errors="replace"),
        }
    except FileNotFoundError:
        return {"ok": False, "exit_code": -1, "stdout": "", "stderr": "executable not found"}
    except Exception as exc:
        return {"ok": False, "exit_code": -1, "stdout": "", "stderr": str(exc)}


@router.post("/settings/verify-flutter")
async def verify_flutter(db: Session = Depends(get_db)):
    row = _get_row(db)
    flutter = (row.flutter_sdk_path or "flutter").strip()
    if os.path.isdir(flutter):
        flutter = os.path.join(flutter, "flutter")
    elif not os.path.basename(flutter):
        flutter = "flutter"
    result = await _run_subprocess([flutter, "--version"], timeout=15.0)
    return {"path": flutter, **result}


@router.post("/settings/verify-android")
async def verify_android(db: Session = Depends(get_db)):
    row = _get_row(db)
    sdk = (row.android_sdk_path or "").strip()
    if not sdk:
        return {"ok": False, "error": "Android SDK path not configured"}
    adb = shutil.which("adb")
    if not adb and os.path.isdir(sdk):
        candidate = os.path.join(sdk, "platform-tools", "adb")
        if os.path.exists(candidate) or os.path.exists(candidate + ".exe"):
            adb = candidate
    if not adb:
        return {"ok": False, "error": f"adb not found in {sdk}"}
    result = await _run_subprocess([adb, "version"], timeout=10.0)
    return {"path": adb, **result}


# ── integration suggestions ───────────────────────────────────────────────────

@router.post("/integrations/suggest")
def suggest_integration(payload: SuggestionPayload, db: Session = Depends(get_db)):
    text = (payload.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Suggestion text is required")
    if len(text) > 500:
        raise HTTPException(status_code=400, detail="Suggestion is too long (max 500 chars)")
    row = IntegrationSuggestion(text=text)
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "text": row.text, "created_at": row.created_at.isoformat()}


@router.get("/integrations/suggestions")
def list_suggestions(db: Session = Depends(get_db)):
    rows = (
        db.query(IntegrationSuggestion)
        .order_by(IntegrationSuggestion.created_at.desc())
        .limit(100)
        .all()
    )
    return [
        {"id": r.id, "text": r.text, "created_at": r.created_at.isoformat() if r.created_at else None}
        for r in rows
    ]
