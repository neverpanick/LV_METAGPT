"""PreviewManager — extracts generated code to a workspace, starts the right
dev server / preview strategy for the chosen platform, and exposes status/QR/screenshot.

Designed to fail soft: every platform has a fallback "manual instructions" path
so the user is never stuck."""
from __future__ import annotations

import asyncio
import base64
import datetime
import io
import json
import logging
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

WORKSPACE_ROOT = Path(os.getenv("AGENTFORGE_WORKSPACE", "workspaces")).resolve()
WORKSPACE_ROOT.mkdir(parents=True, exist_ok=True)

PORT_POOL_START = 3100
PORT_POOL_END = 3199


# ── strategy detection ───────────────────────────────────────────────────────

def _detect_strategy(platform: str, tech_stack: str, files: List[dict]) -> str:
    """Return one of: 'web_dev', 'html', 'api', 'mobile_manual', 'desktop_manual', 'manual'."""
    paths = [f.get("path", "").lower() for f in files]
    has_package_json = any(p.endswith("package.json") for p in paths)
    has_html = any(p.endswith(".html") and "/docs/" not in p for p in paths)
    has_python = any(p.endswith(".py") for p in paths)
    has_flutter = any("pubspec.yaml" in p for p in paths)
    has_electron = any("electron" in p for p in paths)

    if platform == "mobile" or has_flutter:
        return "mobile_manual"
    if platform == "desktop" or has_electron:
        return "desktop_manual"
    if tech_stack in ("nextjs_react", "vuejs_nuxt", "angular") or has_package_json:
        return "web_dev"
    if tech_stack == "html_css_js" or (has_html and not has_package_json):
        return "html"
    if tech_stack.startswith("api_") or (has_python and not has_package_json and not has_html):
        return "api"
    return "manual"


def _port_listener_pid(port: int) -> Optional[int]:
    """Return the PID of any process LISTENING on `port`, else None."""
    try:
        import psutil
    except Exception:
        return None
    try:
        for c in psutil.net_connections("inet"):
            if c.status == "LISTEN" and getattr(c.laddr, "port", None) == port:
                return c.pid
    except Exception:
        pass
    return None


def _port_is_free(port: int) -> bool:
    """Definitive check: does ANY process listen on this port (IPv4 or IPv6)?"""
    return _port_listener_pid(port) is None


def _find_free_port(start: int = PORT_POOL_START, end: int = PORT_POOL_END) -> int:
    for port in range(start, end + 1):
        if _port_is_free(port):
            return port
    raise RuntimeError(f"No free port in range {start}-{end}")


def _preempt_port(port: int, only_project_id: Optional[int] = None) -> Optional[int]:
    """Kill any process currently listening on `port` if it belongs to OUR project's workspace.
    `only_project_id` scopes the match to `backend/workspaces/<id>/` so we never kill another
    project's running preview. Returns the killed PID or None."""
    pid = _port_listener_pid(port)
    if pid is None:
        return None
    try:
        import psutil
        proc = psutil.Process(pid)
        cmd = " ".join(proc.cmdline() or [])
        norm = cmd.replace(os.sep, "/")
        if only_project_id is not None:
            target_marker = f"backend/workspaces/{only_project_id}/"
            if target_marker not in norm:
                return None
        else:
            if "backend/workspaces" not in norm:
                return None
        _kill_process_tree(pid)
        return pid
    except Exception:
        return None


def _kill_process_tree(pid: int) -> None:
    """Kill a process and all its descendants. Works around Windows npm.cmd not propagating signals."""
    try:
        import psutil
    except Exception:
        try:
            os.kill(pid, 9)
        except Exception:
            pass
        return
    try:
        parent = psutil.Process(pid)
        children = parent.children(recursive=True)
        for child in children:
            try:
                child.kill()
            except Exception:
                pass
        try:
            parent.kill()
        except Exception:
            pass
        psutil.wait_procs([parent, *children], timeout=5)
    except Exception:
        pass


def _adb_devices() -> List[dict]:
    """Return connected ADB devices: [{serial, model, state}]. Empty on any failure."""
    from config import ADB_PATH
    if not ADB_PATH:
        return []
    try:
        proc = subprocess.run(
            [ADB_PATH, "devices", "-l"],
            capture_output=True, text=True, timeout=10,
        )
    except Exception:
        return []
    devices: List[dict] = []
    for line in (proc.stdout or "").splitlines()[1:]:
        line = line.strip()
        if not line or "offline" in line:
            continue
        parts = line.split()
        if len(parts) < 2 or parts[1] != "device":
            continue
        serial = parts[0]
        model = serial
        for tok in parts[2:]:
            if tok.startswith("model:"):
                model = tok.split(":", 1)[1].replace("_", " ")
                break
        devices.append({"serial": serial, "model": model, "state": "device"})
    return devices


def _local_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


# ── workspace extraction ────────────────────────────────────────────────────

def _materialise(project_id: int, files: List[dict]) -> Path:
    """Write the in-memory code_data files to disk under workspaces/<id>/."""
    workspace = WORKSPACE_ROOT / str(project_id)
    if workspace.exists():
        shutil.rmtree(workspace, ignore_errors=True)
    workspace.mkdir(parents=True, exist_ok=True)
    for f in files:
        rel = (f.get("path") or "").lstrip("/\\").replace("\\", "/")
        if not rel:
            continue
        target = workspace / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f.get("content") or "", encoding="utf-8")
    return workspace


def _find_frontend_dir(workspace: Path) -> Path:
    """Return the directory containing package.json; prefer subdirs named 'frontend' or 'web'."""
    for candidate in ("frontend", "web", "client", "app", "."):
        p = workspace / candidate
        if (p / "package.json").exists():
            return p
    for pj in workspace.rglob("package.json"):
        if "node_modules" in pj.parts:
            continue
        return pj.parent
    return workspace


def _find_index_html(workspace: Path) -> Optional[Path]:
    direct = workspace / "index.html"
    if direct.exists():
        return direct
    for html in workspace.rglob("index.html"):
        if "node_modules" in html.parts or "/docs/" in str(html).replace("\\", "/"):
            continue
        return html
    return None


# ── QR code (optional dep) ──────────────────────────────────────────────────

def _qr_base64(url: str) -> Optional[str]:
    try:
        import qrcode  # type: ignore
        from PIL import Image  # type: ignore  # noqa: F401
    except Exception:
        return None
    buf = io.BytesIO()
    img = qrcode.make(url)
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


# ── PreviewManager singleton ────────────────────────────────────────────────

class _Preview:
    def __init__(self, project_id: int, strategy: str, **fields):
        self.project_id = project_id
        self.strategy = strategy
        self.process: Optional[subprocess.Popen] = None
        self.port: Optional[int] = None
        self.url: Optional[str] = None
        self.qr_code: Optional[str] = None
        self.status: str = "starting"
        self.message: str = ""
        self.instructions: List[str] = []
        self.started_at = datetime.datetime.utcnow()
        for k, v in fields.items():
            setattr(self, k, v)

    def to_dict(self) -> dict:
        uptime = (datetime.datetime.utcnow() - self.started_at).total_seconds() if self.status == "ready" else 0
        return {
            "preview_type": self.strategy,
            "preview_url": self.url,
            "local_url": getattr(self, "local_url", None),
            "lan_url": getattr(self, "lan_url", None),
            "qr_code": self.qr_code,
            "port": self.port,
            "status": self.status,
            "message": self.message,
            "instructions": self.instructions,
            "devices": getattr(self, "devices", []),
            "uptime_secs": int(uptime),
            "running": self.status == "ready",
        }


class PreviewManager:
    def __init__(self) -> None:
        self._previews: Dict[int, _Preview] = {}
        self._configs: Dict[int, dict] = {}
        self._monitors: Dict[int, asyncio.Task] = {}
        self._fix_attempts: Dict[int, int] = {}

    # ── lifecycle ────────────────────────────────────────────────────────────

    async def start(self, project_id: int, platform: str, tech_stack: str, files: List[dict], anthropic_client=None) -> dict:
        """Stop any existing preview, materialise files, and start the chosen strategy."""
        await self.stop(project_id)
        if not files:
            preview = _Preview(project_id, "manual", status="failed", message="No generated code to preview yet.")
            self._previews[project_id] = preview
            return preview.to_dict()

        workspace = _materialise(project_id, files)
        strategy = _detect_strategy(platform, tech_stack, files)
        self._configs[project_id] = {
            "platform": platform,
            "tech_stack": tech_stack,
            "files": files,
            "anthropic_client": anthropic_client,
        }
        self._fix_attempts[project_id] = 0

        if strategy == "web_dev":
            preview = await self._start_web_dev(project_id, workspace)
        elif strategy == "html":
            preview = await self._start_html_static(project_id, workspace)
        elif strategy == "api":
            preview = self._start_api_swagger(project_id, workspace)
        elif strategy == "mobile_manual":
            preview = self._mobile_manual(project_id, workspace)
        elif strategy == "desktop_manual":
            preview = self._desktop_manual(project_id, workspace)
        else:
            preview = self._manual(project_id, workspace)

        # Preview is intentionally view-only — no auto-monitoring or auto-fixing.
        # The user can request changes through the feedback bar in the UI, which
        # routes a message to the chosen agent through the standard chat path.
        return preview.to_dict()

    async def stop(self, project_id: int) -> dict:
        # Cancel monitor task first so it doesn't fight the kill
        mon = self._monitors.pop(project_id, None)
        if mon and not mon.done():
            mon.cancel()
            try:
                await asyncio.wait_for(mon, timeout=2.0)
            except (asyncio.CancelledError, asyncio.TimeoutError):
                pass

        preview = self._previews.pop(project_id, None)
        if preview and preview.process:
            pid = preview.process.pid
            try:
                await asyncio.to_thread(_kill_process_tree, pid)
            except Exception:
                logger.exception("Failed to kill preview process tree for project %s", project_id)
            try:
                await asyncio.to_thread(preview.process.wait, 2.0)
            except Exception:
                pass
        return {"stopped": True}

    async def restart(self, project_id: int) -> dict:
        cfg = self._configs.get(project_id)
        if not cfg:
            return {"error": "No preview configuration on record."}
        await self.stop(project_id)
        return await self.start(project_id, cfg["platform"], cfg["tech_stack"], cfg["files"])

    def status(self, project_id: int) -> dict:
        preview = self._previews.get(project_id)
        if not preview:
            return {"running": False, "status": "stopped"}
        return preview.to_dict()

    async def shutdown_all(self) -> None:
        ids = list(self._previews.keys())
        for pid in ids:
            await self.stop(pid)

    async def take_screenshot(self, project_id: int) -> dict:
        try:
            import pyautogui  # type: ignore
        except Exception:
            return {"ok": False, "error": "pyautogui not installed — `pip install pyautogui` to enable desktop screenshots."}
        try:
            img = pyautogui.screenshot()
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            return {"ok": True, "image": base64.b64encode(buf.getvalue()).decode("ascii")}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ── strategies ───────────────────────────────────────────────────────────

    async def _start_web_dev(self, project_id: int, workspace: Path) -> _Preview:
        fe_dir = _find_frontend_dir(workspace)
        # Pre-empt only OUR project's leaked process (e.g. from a previous restart).
        # Crucially, we do NOT kill other projects' previews.
        for candidate in range(PORT_POOL_START, PORT_POOL_END + 1):
            killed = _preempt_port(candidate, only_project_id=project_id)
            if killed:
                logger.info("Killed our own leaked preview pid=%s on port %s", killed, candidate)
        await asyncio.sleep(0.3)
        port = _find_free_port()
        npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
        npm_path = shutil.which(npm_cmd) or shutil.which("npm")
        if not npm_path:
            return self._fallback(project_id, "web_dev_manual",
                "Node.js / npm not found on PATH.",
                [
                    f"cd {fe_dir}",
                    "npm install",
                    f"npm run dev -- --port {port}",
                ])

        try:
            install = await asyncio.create_subprocess_exec(
                npm_path, "install", "--no-audit", "--no-fund",
                cwd=str(fe_dir),
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            try:
                await asyncio.wait_for(install.wait(), timeout=240.0)
            except asyncio.TimeoutError:
                install.kill()
                return self._fallback(project_id, "web_dev_manual",
                    "`npm install` timed out after 4 minutes.",
                    [f"cd {fe_dir}", "npm install", f"npm run dev -- --port {port}"])
            if install.returncode != 0:
                stderr = (await install.stderr.read()).decode("utf-8", errors="replace")
                return self._fallback(project_id, "web_dev_manual",
                    f"`npm install` failed: {stderr[:200]}",
                    [f"cd {fe_dir}", "npm install", f"npm run dev -- --port {port}"])
        except Exception as exc:
            return self._fallback(project_id, "web_dev_manual",
                f"npm install error: {exc}",
                [f"cd {fe_dir}", "npm install", f"npm run dev -- --port {port}"])

        log_path = WORKSPACE_ROOT / str(project_id) / "preview.log"
        try:
            proc = subprocess.Popen(
                [npm_path, "run", "dev", "--", "--port", str(port)],
                cwd=str(fe_dir),
                stdout=open(log_path, "w", encoding="utf-8"),
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
            )
        except Exception as exc:
            return self._fallback(project_id, "web_dev_manual",
                f"Could not start dev server: {exc}",
                [f"cd {fe_dir}", "npm install", f"npm run dev -- --port {port}"])

        preview = _Preview(
            project_id, "web",
            process=proc, port=port,
            url=f"http://localhost:{port}",
            status="starting",
            message=f"Dev server starting on port {port}…",
            workspace=str(workspace),
            fe_dir=str(fe_dir),
            log_path=str(log_path),
        )
        self._previews[project_id] = preview

        # Wait for OUR dev server to print a real ready marker. We do NOT trust
        # a port-open probe because a leaked old workspace process may be
        # answering on the same port and give a false positive.
        ready = False
        deadline = asyncio.get_event_loop().time() + 120.0
        fatal_patterns = ("EADDRINUSE", "Failed to compile", "Error: Cannot find module", "Module not found:")
        ready_patterns = ("Ready in", "ready -", "started server on", "Local:")
        last_size = 0
        while asyncio.get_event_loop().time() < deadline:
            await asyncio.sleep(0.5)
            try:
                size = log_path.stat().st_size
            except FileNotFoundError:
                continue
            if size <= last_size:
                continue
            last_size = size
            try:
                text = log_path.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            if any(p in text for p in fatal_patterns):
                err_line = next((ln for ln in text.splitlines()[-30:] if any(p in ln for p in fatal_patterns)), "")
                preview.status = "failed"
                preview.message = err_line.strip()[:300] or "Dev server failed to start."
                preview.instructions = [f"cd {fe_dir}", "npm install", f"npm run dev -- --port {port}"]
                return preview
            if any(p in text for p in ready_patterns):
                ready = True
                break

        if ready:
            preview.status = "ready"
            preview.message = f"Live at http://localhost:{port}"
        else:
            preview.status = "failed"
            preview.message = "Dev server did not respond within 120s — see preview.log."
            preview.instructions = [f"cd {fe_dir}", "npm install", f"npm run dev -- --port {port}", "tail -f preview.log"]
        return preview

    async def _start_html_static(self, project_id: int, workspace: Path) -> _Preview:
        index = _find_index_html(workspace)
        if not index:
            return self._fallback(project_id, "manual", "No index.html found in the project.", [])
        port = _find_free_port()
        root = index.parent
        py = sys.executable or "python"
        log_path = WORKSPACE_ROOT / str(project_id) / "preview.log"
        try:
            proc = subprocess.Popen(
                [py, "-m", "http.server", str(port)],
                cwd=str(root),
                stdout=open(log_path, "w", encoding="utf-8"),
                stderr=subprocess.STDOUT,
            )
        except Exception as exc:
            return self._fallback(project_id, "manual", f"Could not start static server: {exc}", [])

        preview = _Preview(
            project_id, "html",
            process=proc, port=port,
            url=f"http://localhost:{port}",
            status="starting",
            message="Static HTML preview starting…",
        )
        self._previews[project_id] = preview
        if await _wait_for_port(port, timeout=10.0):
            preview.status = "ready"
            preview.message = f"Open at http://localhost:{port}"
        else:
            preview.status = "failed"
            preview.message = "Static server failed to start."
        return preview

    def _start_api_swagger(self, project_id: int, workspace: Path) -> _Preview:
        preview = _Preview(
            project_id, "api",
            status="ready",
            url="http://localhost:8000/docs",
            message="API-only project — open the OpenAPI docs once the backend is running.",
            instructions=[
                "cd backend",
                "uvicorn main:app --reload --port 8000",
                "Then open http://localhost:8000/docs in a browser.",
            ],
        )
        self._previews[project_id] = preview
        return preview

    async def start_mobile(self, project_id: int, output_path) -> dict:
        """Serve the compiled Flutter web build on the LAN with a QR code + ADB info.

        This is the Day 10 mobile live-preview: a real served Flutter-web build the
        user can open in a phone-framed iframe, scan from their phone (same WiFi),
        or install on a connected device via ADB.
        """
        await self.stop(project_id)
        output_path = Path(output_path)
        web_dir = output_path / "build" / "web"
        ip = _local_ip()
        devices = _adb_devices()

        if not (web_dir / "index.html").exists():
            preview = _Preview(
                project_id, "mobile_manual",
                status="ready", url=None, qr_code=None,
                message="Flutter web build not available — download the APK to run on your device.",
                instructions=[
                    "Download the Debug APK below",
                    "Enable 'Install unknown apps' on your Android phone",
                    "Transfer + install the APK, or use 'Install on device' if connected via USB",
                ],
            )
            preview.devices = devices
            self._previews[project_id] = preview
            return preview.to_dict()

        try:
            port = _find_free_port(8090, 8099)
        except RuntimeError:
            port = _find_free_port(8100, 8199)

        py = sys.executable or "python"
        log_path = output_path / "preview_web.log"
        try:
            proc = subprocess.Popen(
                [py, "-m", "http.server", str(port), "--directory", str(web_dir)],
                cwd=str(web_dir),
                stdout=open(log_path, "w", encoding="utf-8"),
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
            )
        except Exception as exc:  # noqa: BLE001
            preview = _Preview(project_id, "mobile_manual", status="failed",
                               message=f"Could not start preview server: {exc}", instructions=[])
            preview.devices = devices
            self._previews[project_id] = preview
            return preview.to_dict()

        lan_url = f"http://{ip}:{port}"
        local_url = f"http://localhost:{port}"
        qr = _qr_base64(lan_url)

        preview = _Preview(
            project_id, "mobile",
            process=proc, port=port,
            url=local_url, qr_code=qr,
            status="starting",
            message="Starting Flutter web preview…",
        )
        preview.local_url = local_url
        preview.devices = devices
        # The QR points at the LAN address so a phone on the same WiFi can open it.
        preview.url = local_url
        self._previews[project_id] = preview

        if await _wait_for_port(port, timeout=12.0):
            preview.status = "ready"
            preview.message = "Live preview ready. Scan the QR with your phone (same WiFi) or install the APK."
            preview.instructions = [
                f"Phone (same WiFi): open {lan_url}",
                "Or scan the QR code on the QR tab",
                "Or install the Debug APK on a USB-connected device",
            ]
            preview.lan_url = lan_url
        else:
            preview.status = "failed"
            preview.message = "Preview server did not start — download the APK instead."
        return preview.to_dict()

    def _mobile_manual(self, project_id: int, workspace: Path) -> _Preview:
        ip = _local_ip()
        url = f"http://{ip}:8080"
        qr = _qr_base64(url)
        preview = _Preview(
            project_id, "mobile_qr" if qr else "mobile_manual",
            status="ready",
            url=url,
            qr_code=qr,
            message="Run `flutter build web --profile`, serve on :8080, then scan the QR with your phone." if qr else
                    "Run on a device or emulator using the Flutter SDK.",
            instructions=[
                "flutter pub get",
                "flutter build web --profile",
                f"cd build/web && python -m http.server 8080",
                f"Scan the QR code with your phone (URL: {url})" if qr else "Open http://localhost:8080 in your browser.",
            ],
        )
        self._previews[project_id] = preview
        return preview

    def _desktop_manual(self, project_id: int, workspace: Path) -> _Preview:
        preview = _Preview(
            project_id, "desktop_manual",
            status="ready",
            url=None,
            message="Desktop preview — launch the app on your PC.",
            instructions=[
                "cd frontend (or wherever package.json lives)",
                "npm install",
                "npm run electron:dev",
                "Use the Screenshot button to capture the running window.",
            ],
        )
        self._previews[project_id] = preview
        return preview

    def _manual(self, project_id: int, workspace: Path) -> _Preview:
        preview = _Preview(
            project_id, "manual",
            status="ready",
            url=None,
            message="Automatic preview not available for this stack — see SETUP_AND_RUN.md.",
            instructions=[
                "Open docs/SETUP_AND_RUN.md from the downloaded ZIP",
                "Follow the listed steps for your platform",
                "Use the chat above to ask the agents for help if stuck",
            ],
        )
        self._previews[project_id] = preview
        return preview

    def _fallback(self, project_id: int, strategy: str, message: str, instructions: List[str]) -> _Preview:
        preview = _Preview(
            project_id, strategy,
            status="failed",
            message=message,
            instructions=instructions,
        )
        self._previews[project_id] = preview
        return preview

    # ── monitoring + agent-driven auto-fix ───────────────────────────────────

    MAX_FIX_ATTEMPTS = 3
    ERROR_PATTERNS = (
        ("EADDRINUSE", "port", None),
        ("Module not found: Can't resolve", "module_not_found", "FrontendDeveloper"),
        ("Cannot find module", "module_not_found", "FrontendDeveloper"),
        ("Failed to compile", "compile", "FrontendDeveloper"),
        ("SyntaxError", "syntax", "FrontendDeveloper"),
        ("TypeError:", "runtime_ts", "FrontendDeveloper"),
        ("ReferenceError:", "runtime_ts", "FrontendDeveloper"),
        ("uvicorn", "backend_runtime", "BackendDeveloper"),
        ("Internal Server Error", "server_500", "QATester"),
    )

    async def _monitor_loop(self, project_id: int) -> None:
        """Tail preview.log and broadcast / fix errors as they appear."""
        from api.websocket import manager as ws_manager
        preview = self._previews.get(project_id)
        if not preview or not preview.log_path:
            return

        log_path = Path(preview.log_path)
        try:
            await ws_manager.broadcast(project_id, {
                "type": "preview_monitor_started",
                "message": "Watching the running app for errors…",
            })
        except Exception:
            pass

        seen_errors: set = set()
        last_size = 0
        idle_loops = 0

        try:
            while True:
                await asyncio.sleep(2.0)
                # If the preview was stopped or replaced, exit
                cur = self._previews.get(project_id)
                if cur is None or cur is not preview:
                    return
                try:
                    size = log_path.stat().st_size
                except FileNotFoundError:
                    continue
                if size == last_size:
                    idle_loops += 1
                    if idle_loops > 30:  # 60s idle → stop watching to save CPU
                        return
                    continue
                idle_loops = 0
                try:
                    text = log_path.read_text(encoding="utf-8", errors="replace")
                except Exception:
                    continue
                tail = text[max(0, last_size - 200):]  # small overlap to catch boundary lines
                last_size = size

                for pattern, kind, agent in self.ERROR_PATTERNS:
                    if pattern not in tail:
                        continue
                    line = next((ln for ln in tail.splitlines() if pattern in ln), "").strip()
                    key = f"{kind}:{line[:120]}"
                    if key in seen_errors:
                        continue
                    seen_errors.add(key)

                    await ws_manager.broadcast(project_id, {
                        "type": "preview_log_error",
                        "kind": kind,
                        "line": line,
                        "agent": agent,
                    })

                    if kind == "port":
                        # Auto-recover: restart on a fresh port (handled by restart())
                        await ws_manager.broadcast(project_id, {
                            "type": "preview_restarting",
                            "message": "Port conflict — retrying on a fresh port.",
                        })
                        await self.restart(project_id)
                        return

                    if agent and self._fix_attempts.get(project_id, 0) < self.MAX_FIX_ATTEMPTS:
                        self._fix_attempts[project_id] = self._fix_attempts.get(project_id, 0) + 1
                        asyncio.create_task(self._request_agent_fix(project_id, agent, kind, line, tail))
        except asyncio.CancelledError:
            pass
        except Exception:
            logger.exception("Monitor loop crashed for project %s", project_id)

    async def _request_agent_fix(self, project_id: int, agent_role: str, kind: str, error_line: str, log_tail: str) -> None:
        """Call the agent's chat with a fix request. If it returns file edits as JSON, apply + restart."""
        from api.websocket import manager as ws_manager
        cfg = self._configs.get(project_id) or {}
        client = cfg.get("anthropic_client")
        if client is None:
            return

        preview = self._previews.get(project_id)
        if not preview or not preview.workspace:
            return

        # Build small file context — only the most relevant files
        workspace = Path(preview.workspace)
        snippets: List[str] = []
        for path in workspace.rglob("*"):
            if not path.is_file():
                continue
            rel = str(path.relative_to(workspace)).replace("\\", "/")
            if "node_modules" in rel or "/docs/" in rel:
                continue
            if not rel.endswith((".tsx", ".ts", ".jsx", ".js", ".py", ".json")):
                continue
            try:
                content = path.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            snippets.append(f"=== {rel} ===\n{content[:3000]}")
            if len(snippets) >= 12:
                break

        prompt = (
            f"You are {agent_role} on the AgentForge team. The running preview is producing this error:\n\n"
            f"ERROR ({kind}):\n{error_line}\n\n"
            f"LOG TAIL (last 2k chars):\n{log_tail[-2000:]}\n\n"
            f"PROJECT FILES (truncated):\n" + "\n\n".join(snippets) + "\n\n"
            f"Return ONLY a JSON object with this shape:\n"
            f"{{\n"
            f'  "diagnosis": "1-2 sentences explaining the root cause",\n'
            f'  "fix_summary": "1 sentence describing the fix you are applying",\n'
            f'  "files": [\n'
            f'    {{"path": "relative/path/to/file.tsx", "content": "full replacement file contents"}}\n'
            f'  ]\n'
            f"}}\n\n"
            f"Rules: only emit files that actually change; full file contents (no diffs); keep paths relative to the project root; do not invent new package.json deps unless absolutely necessary."
        )

        try:
            await ws_manager.broadcast(project_id, {
                "type": "preview_fix_starting",
                "agent": agent_role,
                "error": error_line,
            })
            resp = await client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=4000,
                system=f"You are {agent_role} debugging a live preview. Reply with ONLY a JSON object.",
                messages=[{"role": "user", "content": prompt}],
            )
            text = resp.content[0].text
            from agents.base_agent import extract_json
            data = extract_json(text) or {}
            files = data.get("files") or []
            diagnosis = data.get("diagnosis") or ""
            fix_summary = data.get("fix_summary") or ""

            if not files:
                await ws_manager.broadcast(project_id, {
                    "type": "preview_fix_failed",
                    "agent": agent_role,
                    "error": error_line,
                    "diagnosis": diagnosis,
                })
                return

            # Apply file changes to workspace
            for f in files:
                rel = (f.get("path") or "").lstrip("/\\").replace("\\", "/")
                content = f.get("content")
                if not rel or content is None:
                    continue
                target = workspace / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
                # Also update the in-memory file list so the next download includes the fix
                cfg_files = cfg.get("files") or []
                hit = next((x for x in cfg_files if (x.get("path") or "").replace("\\", "/") == rel), None)
                if hit is not None:
                    hit["content"] = content
                else:
                    cfg_files.append({"path": rel, "content": content, "language": rel.rsplit(".", 1)[-1] if "." in rel else "text"})

            await ws_manager.broadcast(project_id, {
                "type": "preview_fix_applied",
                "agent": agent_role,
                "diagnosis": diagnosis,
                "fix_summary": fix_summary,
                "files_changed": [f.get("path") for f in files],
            })
            await self.restart(project_id)
        except Exception as exc:
            logger.exception("Agent fix failed for project %s", project_id)
            await ws_manager.broadcast(project_id, {
                "type": "preview_fix_failed",
                "agent": agent_role,
                "error": str(exc),
            })


async def _wait_for_port(port: int, timeout: float = 30.0) -> bool:
    deadline = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < deadline:
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
            return True
        except (ConnectionRefusedError, OSError):
            await asyncio.sleep(0.5)
    return False


# Singleton
preview_manager = PreviewManager()
