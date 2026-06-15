"""Day 10 — Flutter build + mobile artifact endpoints.

Trigger a (re)build of a mobile project, poll status/results, download the
produced APK / AAB / source, list connected ADB devices, and install on a device.
The heavy build runs in a background task and streams progress over the project
WebSocket using the same build_* events the pipeline emits.
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import zipfile
from pathlib import Path
from typing import List, Optional

import anthropic
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.websocket import manager as ws_manager
from config import ADB_PATH, OUTPUT_BASE, settings as env_settings
from db.database import get_db, SessionLocal
from db.models import AppSettings, BuildArtifact, Project

logger = logging.getLogger(__name__)

router = APIRouter()

# project_id → True while a build is running
_active_builds: dict[int, bool] = {}

_ARTIFACT_FOR_PATH = {
    "debug": "debug_apk",
    "release": "release_apk",
    "aab": "aab",
}
_DOWNLOAD_NAME = {
    "debug_apk": ("app-debug.apk", "application/vnd.android.package-archive"),
    "release_apk": ("app-release.apk", "application/vnd.android.package-archive"),
    "aab": ("app-release.aab", "application/octet-stream"),
    "portable_exe": ("app-portable.exe", "application/vnd.microsoft.portable-executable"),
    "installer_exe": ("app-setup.exe", "application/vnd.microsoft.portable-executable"),
}


class BuildRequest(BaseModel):
    build_types: Optional[List[str]] = None  # subset of debug_apk/release_apk/aab/web


class InstallRequest(BaseModel):
    serial: Optional[str] = None  # specific device; default = the only/first device


def _project_or_404(project_id: int, db: Session) -> Project:
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    return p


def _anthropic_client(db: Session) -> Optional[anthropic.AsyncAnthropic]:
    row = db.query(AppSettings).filter(AppSettings.id == 1).first()
    api_key = (row.anthropic_api_key if row else "") or env_settings.anthropic_api_key or ""
    return anthropic.AsyncAnthropic(api_key=api_key) if api_key else None


# ── trigger build ─────────────────────────────────────────────────────────────

@router.post("/projects/{project_id}/build/flutter")
async def build_flutter(
    project_id: int,
    req: BuildRequest,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    p = _project_or_404(project_id, db)
    if (p.platform or "").lower() != "mobile":
        raise HTTPException(status_code=400, detail="This project is not a mobile (Flutter) project.")
    if not p.code_data:
        raise HTTPException(status_code=400, detail="No generated code to build yet.")
    if _active_builds.get(project_id):
        raise HTTPException(status_code=409, detail="A build is already running for this project.")

    build_types = req.build_types or ["debug_apk", "release_apk", "aab", "web"]
    valid = {"debug_apk", "release_apk", "aab", "web"}
    build_types = [b for b in build_types if b in valid] or ["debug_apk"]

    background.add_task(_run_build_task, project_id, build_types)
    return {"build_id": project_id, "status": "started", "build_types": build_types}


async def _run_build_task(project_id: int, build_types: List[str]) -> None:
    """Background rebuild using the project's stored source. Streams build_* events."""
    from pipeline.flutter_builder import FlutterBuilder
    from pipeline.keystore_manager import KeystoreManager

    _active_builds[project_id] = True
    db = SessionLocal()
    try:
        p = db.query(Project).filter(Project.id == project_id).first()
        if not p or not p.code_data:
            return
        try:
            code = json.loads(p.code_data)
        except Exception:
            return
        files = code.get("files") or []

        # STRICT (fail-fast): never build incomplete/degraded code. If code-gen was
        # truncated (missing screens) or fell back to a minimal stub, block the build
        # and tell the user to regenerate.
        fe = code.get("frontend") or {}
        if isinstance(fe, dict) and (fe.get("truncated") or fe.get("used_fallback")):
            reason = ("code generation was truncated — some screens/files are missing"
                      if fe.get("truncated")
                      else "code generation fell back to a minimal stub")
            block_msg = (f"Build halted (fail-fast): {reason}. Regenerate the app so the code is "
                         f"complete, then build again.")
            logger.error("Build blocked for project %s — %s", project_id, block_msg)
            db.query(BuildArtifact).filter(BuildArtifact.project_id == project_id).delete()
            for bt in build_types:
                db.add(BuildArtifact(project_id=project_id, build_type=bt, status="failed",
                                     error=block_msg, file_path="", file_size="",
                                     file_size_bytes=0, duration_secs=0))
            p.build_status = "done"
            db.commit()
            await ws_manager.broadcast(project_id, {"type": "build_status", "stage": "error",
                                                    "message": block_msg})
            return

        app_id = (p.app_id or "").strip() or f"com.agentforge.app{project_id}"
        app_name = p.name or "App"

        await ws_manager.broadcast(project_id, {"type": "build_status", "stage": "start",
                                                "message": "Rebuild started…", "build_types": build_types})
        p.build_status = "building"
        p.output_path = str(OUTPUT_BASE / str(project_id))
        db.commit()

        keystore_info = None
        try:
            keystore_info = await KeystoreManager(db).get_or_create_keystore(app_id, app_name)
            await ws_manager.broadcast(project_id, {"type": "keystore_ready", "keystore": keystore_info.to_dict()})
        except Exception:
            logger.exception("Keystore setup failed during rebuild for project %s", project_id)

        async def emit(payload: dict) -> None:
            await ws_manager.broadcast(project_id, payload)

        builder = FlutterBuilder(
            project_id,
            app_meta={
                "app_id": app_id,
                "app_name": app_name,
                "version_name": p.version_name or "1.0.0",
                "version_code": p.version_code or 1,
                "project_name": app_id.split(".")[-1],
            },
            keystore_info=keystore_info,
            client=_anthropic_client(db),
            emit=emit,
        )
        build_results = await builder.build(files, build_types)

        # Persist artifacts + summary
        db.query(BuildArtifact).filter(BuildArtifact.project_id == project_id).delete()
        for bt, b in build_results.get("builds", {}).items():
            db.add(BuildArtifact(
                project_id=project_id,
                build_type=bt,
                status=b.get("status", "pending"),
                file_path=b.get("file_path", "") or "",
                file_size=b.get("file_size", "") or "",
                file_size_bytes=int(b.get("file_size_bytes", 0) or 0),
                error=b.get("error", "") or "",
                duration_secs=int(b.get("duration_secs", 0) or 0),
            ))
        code["build_results"] = build_results
        if keystore_info:
            code["keystore"] = keystore_info.to_dict()
        p.code_data = json.dumps(code)
        p.build_data = json.dumps(build_results)
        p.build_status = "done"
        db.commit()

        await ws_manager.broadcast(project_id, {"type": "build_all_complete", "builds": build_results.get("builds", {})})
    except Exception:
        logger.exception("Rebuild task failed for project %s", project_id)
        try:
            await ws_manager.broadcast(project_id, {"type": "build_status", "stage": "error",
                                                    "message": "Build task crashed — see server logs."})
        except Exception:
            pass
    finally:
        _active_builds.pop(project_id, None)
        db.close()


# ── desktop (.exe) build ──────────────────────────────────────────────────────

@router.post("/projects/{project_id}/build/desktop")
async def build_desktop(
    project_id: int,
    req: BuildRequest,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    p = _project_or_404(project_id, db)
    if (p.platform or "").lower() != "desktop":
        raise HTTPException(status_code=400, detail="This project is not a desktop project.")
    if not p.code_data:
        raise HTTPException(status_code=400, detail="No generated code to build yet.")
    if _active_builds.get(project_id):
        raise HTTPException(status_code=409, detail="A build is already running for this project.")

    valid = {"portable_exe", "installer_exe"}
    build_types = [b for b in (req.build_types or ["portable_exe", "installer_exe"]) if b in valid] or ["portable_exe"]
    background.add_task(_run_desktop_build_task, project_id, build_types)
    return {"build_id": project_id, "status": "started", "build_types": build_types}


async def _run_desktop_build_task(project_id: int, build_types: List[str]) -> None:
    from pipeline.desktop_builder import DesktopBuilder

    _active_builds[project_id] = True
    db = SessionLocal()
    try:
        p = db.query(Project).filter(Project.id == project_id).first()
        if not p or not p.code_data:
            return
        try:
            code = json.loads(p.code_data)
        except Exception:
            return
        files = code.get("files") or []
        app_id = (p.app_id or "").strip() or f"desktop.app{project_id}"

        await ws_manager.broadcast(project_id, {"type": "build_status", "stage": "start",
                                                "message": "Desktop rebuild started…", "build_types": build_types})
        p.build_status = "building"
        p.output_path = str(OUTPUT_BASE / str(project_id))
        db.commit()

        async def emit(payload: dict) -> None:
            await ws_manager.broadcast(project_id, payload)

        builder = DesktopBuilder(
            project_id,
            app_meta={"app_id": app_id, "app_name": p.name or "App",
                      "version_name": p.version_name or "1.0.0", "version_code": p.version_code or 1},
            client=_anthropic_client(db),
            emit=emit,
        )
        build_results = await builder.build(files, build_types)

        db.query(BuildArtifact).filter(BuildArtifact.project_id == project_id).delete()
        for bt, b in build_results.get("builds", {}).items():
            db.add(BuildArtifact(
                project_id=project_id, build_type=bt, status=b.get("status", "pending"),
                file_path=b.get("file_path", "") or "", file_size=b.get("file_size", "") or "",
                file_size_bytes=int(b.get("file_size_bytes", 0) or 0), error=b.get("error", "") or "",
                duration_secs=int(b.get("duration_secs", 0) or 0),
            ))
        code["build_results"] = build_results
        p.code_data = json.dumps(code)
        p.build_data = json.dumps(build_results)
        p.build_status = "done"
        db.commit()
        await ws_manager.broadcast(project_id, {"type": "build_all_complete", "builds": build_results.get("builds", {})})
    except Exception:
        logger.exception("Desktop rebuild task failed for project %s", project_id)
        try:
            await ws_manager.broadcast(project_id, {"type": "build_status", "stage": "error",
                                                    "message": "Desktop build task crashed — see server logs."})
        except Exception:
            pass
    finally:
        _active_builds.pop(project_id, None)
        db.close()


# ── status + results ────────────────────────────────────────────────────────--

@router.get("/projects/{project_id}/build/status")
def build_status(project_id: int, db: Session = Depends(get_db)):
    p = _project_or_404(project_id, db)
    return {
        "build_status": p.build_status or "",
        "running": bool(_active_builds.get(project_id)),
        "output_path": p.output_path or "",
    }


@router.get("/projects/{project_id}/build/results")
def build_results(project_id: int, db: Session = Depends(get_db)):
    _project_or_404(project_id, db)
    rows = db.query(BuildArtifact).filter(BuildArtifact.project_id == project_id).all()
    out: dict = {}
    for r in rows:
        out[r.build_type] = {
            "build_type": r.build_type,
            "status": r.status,
            "file_size": r.file_size,
            "file_size_bytes": r.file_size_bytes,
            "error": r.error,
            "duration_secs": r.duration_secs,
            "available": bool(r.file_path and os.path.exists(r.file_path)),
        }
    return {"builds": out, "running": bool(_active_builds.get(project_id))}


# ── downloads ─────────────────────────────────────────────────────────────────

def _artifact_path(project_id: int, build_type: str, db: Session) -> Path:
    row = (
        db.query(BuildArtifact)
        .filter(BuildArtifact.project_id == project_id, BuildArtifact.build_type == build_type)
        .first()
    )
    if not row or not row.file_path:
        raise HTTPException(status_code=404, detail=f"{build_type} has not been built yet.")
    path = Path(row.file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"{build_type} file is missing on disk — rebuild needed.")
    return path


@router.get("/projects/{project_id}/download/apk/debug")
def download_debug_apk(project_id: int, db: Session = Depends(get_db)):
    return _stream_artifact(project_id, "debug_apk", db)


@router.get("/projects/{project_id}/download/apk/release")
def download_release_apk(project_id: int, db: Session = Depends(get_db)):
    return _stream_artifact(project_id, "release_apk", db)


@router.get("/projects/{project_id}/download/aab")
def download_aab(project_id: int, db: Session = Depends(get_db)):
    return _stream_artifact(project_id, "aab", db)


@router.get("/projects/{project_id}/download/exe/portable")
def download_portable_exe(project_id: int, db: Session = Depends(get_db)):
    return _stream_artifact(project_id, "portable_exe", db)


@router.get("/projects/{project_id}/download/exe/installer")
def download_installer_exe(project_id: int, db: Session = Depends(get_db)):
    return _stream_artifact(project_id, "installer_exe", db)


def _stream_artifact(project_id: int, build_type: str, db: Session):
    p = _project_or_404(project_id, db)
    path = _artifact_path(project_id, build_type, db)
    base, media = _DOWNLOAD_NAME[build_type]
    safe = "".join(c for c in (p.name or "app")[:24] if c.isalnum() or c in "-_") or "app"
    ext = base.rsplit(".", 1)[-1]
    filename = f"{safe}-{build_type}.{ext}"
    return FileResponse(str(path), media_type=media, filename=filename)


@router.get("/projects/{project_id}/download/source")
def download_source(project_id: int, db: Session = Depends(get_db)):
    """Zip the complete, compilable Flutter project (excludes build/.dart_tool/.gradle)."""
    p = _project_or_404(project_id, db)
    out_dir = Path(p.output_path) if p.output_path else (OUTPUT_BASE / str(project_id))
    if not out_dir.exists():
        raise HTTPException(status_code=404, detail="No compiled project on disk — run a build first.")

    skip_dirs = {"build", ".dart_tool", ".gradle", ".idea", "node_modules",
                 "dist", "__pycache__", "_buildenv", "venv", ".venv"}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, fnames in os.walk(out_dir):
            dirs[:] = [d for d in dirs if d not in skip_dirs]
            for fn in fnames:
                if fn.endswith((".spec", ".pyc")):
                    continue
                full = Path(root) / fn
                try:
                    arc = full.relative_to(out_dir)
                except ValueError:
                    continue
                try:
                    zf.write(full, str(arc))
                except Exception:
                    continue
    buf.seek(0)
    safe = "".join(c for c in (p.name or "app")[:24] if c.isalnum() or c in "-_") or "app"
    return StreamingResponse(
        buf, media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{safe}-flutter-source.zip"'},
    )


# ── ADB devices + install ──────────────────────────────────────────────────---

@router.get("/projects/{project_id}/build/devices")
def list_devices(project_id: int, db: Session = Depends(get_db)):
    _project_or_404(project_id, db)
    from pipeline.preview_manager import _adb_devices
    return {"adb_available": bool(ADB_PATH), "devices": _adb_devices()}


@router.post("/projects/{project_id}/install-device")
async def install_on_device(project_id: int, req: InstallRequest, db: Session = Depends(get_db)):
    _project_or_404(project_id, db)
    if not ADB_PATH:
        raise HTTPException(status_code=400, detail="ADB not found on this machine.")
    from pipeline.preview_manager import _adb_devices
    devices = _adb_devices()
    if not devices:
        raise HTTPException(status_code=400, detail="No Android device connected via USB.")
    serial = req.serial or devices[0]["serial"]

    path = _artifact_path(project_id, "debug_apk", db)

    cmd = [ADB_PATH, "-s", serial, "install", "-r", str(path)]
    await ws_manager.broadcast(project_id, {"type": "adb_install_started", "serial": serial})
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=180.0)
        out = (stdout or b"").decode("utf-8", errors="replace")
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="adb install timed out.")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"adb install failed: {exc}")

    success = "Success" in out
    model = next((d["model"] for d in devices if d["serial"] == serial), serial)
    await ws_manager.broadcast(project_id, {
        "type": "adb_install_complete", "serial": serial, "model": model,
        "success": success, "output": out[-400:],
    })
    if not success:
        raise HTTPException(status_code=500, detail=f"Install failed: {out[-300:]}")
    return {"ok": True, "serial": serial, "model": model, "message": f"App installed successfully on {model}"}
