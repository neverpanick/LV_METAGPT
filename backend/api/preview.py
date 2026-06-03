"""Live-preview HTTP endpoints. Delegates to PreviewManager singleton."""
import json
import os
import shutil
import socket
import subprocess
from pathlib import Path
from typing import Optional

import anthropic
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from api.websocket import manager as ws_manager
from config import settings as env_settings
from db.database import get_db
from db.models import AppSettings, Project
from pipeline.preview_manager import preview_manager, WORKSPACE_ROOT, _materialise, _port_is_free

router = APIRouter()


def _pick_local_backend_port() -> int:
    """Pick a port the user's generated backend can use locally. Avoids 8000
    (AgentForge itself), 3000 (Next.js dev), and the preview pool 3100-3199."""
    for candidate in (8001, 8080, 8888, 8765, 4000, 5050, 9000):
        if _port_is_free(candidate):
            return candidate
    # Last resort — pick any free high port
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _pick_local_frontend_port() -> int:
    """Pick a port for the user's generated frontend. Avoids 3000 (AgentForge UI)
    and the preview pool 3100-3199."""
    for candidate in (5173, 4321, 4000, 5050, 9000, 8800):
        if _port_is_free(candidate):
            return candidate
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _anthropic_client(db: Session) -> Optional[anthropic.AsyncAnthropic]:
    api_key = ""
    row = db.query(AppSettings).filter(AppSettings.id == 1).first()
    if row and row.anthropic_api_key:
        api_key = row.anthropic_api_key
    if not api_key:
        api_key = env_settings.anthropic_api_key or ""
    if not api_key:
        return None
    return anthropic.AsyncAnthropic(api_key=api_key)


def _project_or_404(project_id: int, db: Session) -> Project:
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    return p


@router.post("/projects/{project_id}/preview/start")
async def start_preview(project_id: int, db: Session = Depends(get_db)):
    p = _project_or_404(project_id, db)
    if not p.code_data:
        raise HTTPException(status_code=400, detail="No generated code available to preview")

    try:
        code = json.loads(p.code_data)
    except Exception:
        raise HTTPException(status_code=500, detail="Failed to parse generated code")

    files = code.get("files") or []
    info = await preview_manager.start(
        project_id=project_id,
        platform=p.platform or "web",
        tech_stack=p.tech_stack or "nextjs_react",
        files=files,
        anthropic_client=_anthropic_client(db),
    )
    await ws_manager.broadcast(project_id, {
        "type": "preview_ready" if info.get("status") == "ready" else "preview_failed",
        "preview": info,
    })
    return info


@router.post("/projects/{project_id}/preview/stop")
async def stop_preview(project_id: int):
    res = await preview_manager.stop(project_id)
    return res


@router.post("/projects/{project_id}/preview/restart")
async def restart_preview(project_id: int):
    await ws_manager.broadcast(project_id, {"type": "preview_restarting"})
    info = await preview_manager.restart(project_id)
    await ws_manager.broadcast(project_id, {
        "type": "preview_ready" if info.get("status") == "ready" else "preview_failed",
        "preview": info,
    })
    return info


@router.get("/projects/{project_id}/preview/status")
async def get_preview_status(project_id: int):
    return preview_manager.status(project_id)


@router.post("/projects/{project_id}/preview/screenshot")
async def screenshot(project_id: int):
    res = await preview_manager.take_screenshot(project_id)
    if res.get("ok"):
        await ws_manager.broadcast(project_id, {"type": "preview_screenshot", "image": res["image"]})
    return res


# ── Run on local machine — view-only instructions, no process management ──────

def _ensure_workspace(project_id: int, db: Session) -> Path:
    """Materialise the project's files to workspaces/<id>/ if not already there."""
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    if not p.code_data:
        raise HTTPException(status_code=400, detail="No generated code available yet")
    try:
        code = json.loads(p.code_data)
    except Exception:
        raise HTTPException(status_code=500, detail="Failed to parse generated code")
    files = code.get("files") or []
    workspace = WORKSPACE_ROOT / str(project_id)
    if not workspace.exists() or not any(workspace.iterdir()):
        _materialise(project_id, files)
    return workspace


def _detect_layout(workspace: Path) -> dict:
    """Find frontend/backend subdirs in the workspace."""
    fe_dir = None
    be_dir = None
    for name in ("frontend", "web", "client", "app"):
        if (workspace / name / "package.json").exists():
            fe_dir = workspace / name
            break
    if fe_dir is None and (workspace / "package.json").exists():
        fe_dir = workspace
    for name in ("backend", "backend_generated", "server", "api"):
        cand = workspace / name
        if cand.exists() and (cand / "main.py").exists() or (cand / "requirements.txt").exists():
            be_dir = cand
            break
    return {"workspace": workspace, "fe_dir": fe_dir, "be_dir": be_dir}


_PY_VERSION_RE = __import__("re").compile(r"\b3\.\d+\.\d+\b")


def _detect_python_command() -> tuple[str, Optional[str]]:
    """Return (cmd, note) for the Python launcher that actually works on this PC.
    Probes each candidate and only accepts one whose output contains a real
    `3.X.Y` version string (rejects the Microsoft Store alias which prints
    'Python was not found...' but returns code 0)."""
    alias_detected = False
    for cmd in ("py", "python3", "python"):
        which = shutil.which(cmd)
        if which is None:
            continue
        try:
            res = subprocess.run([cmd, "-c", "import sys; print(sys.version)"],
                                 capture_output=True, text=True, timeout=6)
        except Exception:
            continue
        combined = (res.stdout or "") + (res.stderr or "")
        if res.returncode == 0 and _PY_VERSION_RE.search(combined):
            note = None
            if alias_detected:
                note = (
                    f"`python` on your PATH is the Microsoft Store alias. "
                    f"Using `{cmd}` instead — that's what the commands below use. "
                    f"To remove the alias permanently: Settings → Apps → Advanced app settings → "
                    f"App execution aliases → turn off `python.exe` and `python3.exe`."
                )
            return cmd, note
        # Output didn't include a real version — this is likely the Store alias
        if "was not found" in combined or "Microsoft Store" in combined:
            alias_detected = True
    # Nothing worked — point the user at the install link
    return "py", (
        "No working Python was detected on your PATH. Install Python 3.11+ from python.org, "
        "then re-open the terminal. The commands below use `py` (Python Launcher) which is "
        "bundled with the official installer."
    )


def _detect_venv_activate(be_dir: Path) -> str:
    """Return the platform-appropriate venv activation command."""
    if os.name == "nt":
        return r"venv\Scripts\activate"
    return "source venv/bin/activate"


@router.get("/projects/{project_id}/run-locally")
def run_locally(project_id: int, db: Session = Depends(get_db)):
    """Return everything the user needs to run this project on their own machine —
    no process management, no port collisions."""
    workspace = _ensure_workspace(project_id, db)
    layout = _detect_layout(workspace)
    fe_dir = layout["fe_dir"]
    be_dir = layout["be_dir"]
    py_cmd, py_note = _detect_python_command()
    activate = _detect_venv_activate(be_dir) if be_dir else r"venv\Scripts\activate"

    # AgentForge itself runs on 8000 + 3000 — pick non-conflicting ports for
    # the generated app so the user never hits WinError 10013 / EADDRINUSE.
    backend_port = _pick_local_backend_port() if be_dir else None
    frontend_port = _pick_local_frontend_port() if fe_dir else None

    steps: list[dict] = []

    if fe_dir and be_dir:
        # Tell the frontend where the backend lives. Write .env.local so the
        # generated frontend's `lib/api.ts` (which uses NEXT_PUBLIC_API_URL)
        # finds the user's backend at the alternate port.
        env_local = fe_dir / ".env.local"
        try:
            env_local.write_text(
                f"NEXT_PUBLIC_API_URL=http://localhost:{backend_port}\n",
                encoding="utf-8",
            )
        except Exception:
            pass

    if be_dir:
        steps.append({
            "id": "backend",
            "title": f"Terminal 1 — Backend (port {backend_port})",
            "cwd": str(be_dir),
            "commands": [
                f"{py_cmd} -m venv venv",
                activate,
                f"{py_cmd} -m pip install -r requirements.txt",
                f"{py_cmd} -m uvicorn main:app --reload --port {backend_port}",
            ],
            "open_url": f"http://localhost:{backend_port}/docs",
        })
    if fe_dir:
        steps.append({
            "id": "frontend",
            "title": f"Terminal 2 — Frontend (port {frontend_port})",
            "cwd": str(fe_dir),
            "commands": [
                "npm install",
                f"npm run dev -- --port {frontend_port}",
            ],
            "open_url": f"http://localhost:{frontend_port}",
        })
    if not steps:
        steps.append({
            "id": "open",
            "title": "Open the project folder",
            "cwd": str(workspace),
            "commands": [],
            "open_url": None,
        })

    port_note = (
        f"AgentForge itself uses ports 8000 (backend) and 3000 (frontend). Your generated "
        f"app is configured for port {backend_port} (backend) and {frontend_port} (frontend) "
        f"to avoid conflicts. A `.env.local` file has been placed in the frontend folder so "
        f"it knows where the backend lives."
    ) if be_dir and fe_dir else None

    return {
        "workspace": str(workspace),
        "frontend_dir": str(fe_dir) if fe_dir else None,
        "backend_dir": str(be_dir) if be_dir else None,
        "python_command": py_cmd,
        "python_note": py_note,
        "backend_port": backend_port,
        "frontend_port": frontend_port,
        "port_note": port_note,
        "steps": steps,
    }


@router.post("/projects/{project_id}/open-folder")
def open_folder(project_id: int, db: Session = Depends(get_db)):
    """Open the project's workspace folder in Windows Explorer (or platform default)."""
    workspace = _ensure_workspace(project_id, db)
    try:
        if os.name == "nt":
            os.startfile(str(workspace))  # type: ignore[attr-defined]
        elif shutil.which("open"):
            subprocess.Popen(["open", str(workspace)])
        elif shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", str(workspace)])
        else:
            raise HTTPException(status_code=500, detail="No file manager opener available on this OS")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not open folder: {exc}")
    return {"ok": True, "workspace": str(workspace)}


@router.post("/projects/{project_id}/open-terminal")
def open_terminal(project_id: int, step: str = "frontend", db: Session = Depends(get_db)):
    """Open a Windows Terminal (or fallback to cmd) in the chosen step's folder.
    `step` is one of: frontend (default), backend, workspace."""
    workspace = _ensure_workspace(project_id, db)
    layout = _detect_layout(workspace)
    if step == "backend":
        target = layout["be_dir"] or workspace
    elif step == "workspace":
        target = workspace
    else:
        target = layout["fe_dir"] or workspace
    try:
        if os.name == "nt":
            wt = shutil.which("wt")
            if wt:
                subprocess.Popen([wt, "-d", str(target)])
            else:
                subprocess.Popen(["cmd.exe", "/k"], cwd=str(target))
        elif shutil.which("gnome-terminal"):
            subprocess.Popen(["gnome-terminal", f"--working-directory={target}"])
        elif shutil.which("open"):
            subprocess.Popen(["open", "-a", "Terminal", str(target)])
        else:
            raise HTTPException(status_code=500, detail="No terminal opener available on this OS")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not open terminal: {exc}")
    return {"ok": True, "cwd": str(target)}
