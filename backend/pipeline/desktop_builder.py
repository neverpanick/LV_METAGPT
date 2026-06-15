"""DesktopBuilder — compiles a generated Python/Tkinter app into a real Windows .exe.

Pipeline:
  1. materialise the generated source into outputs/<project_id>/
  2. ensure PyInstaller is available (pip install into the running interpreter if missing)
  3. install the app's requirements.txt (usually empty — stdlib only)
  4. py_compile every .py for a fast syntax gate, with a bounded LLM auto-fix loop
  5. build a single portable .exe:  pyinstaller --onefile --windowed --name <app> main.py
  6. always generate an Inno Setup .iss script (shipped in source); compile it into an
     installer .exe if Inno Setup (or NSIS) is installed, otherwise degrade gracefully.

Emits the same build_* WebSocket events as the Flutter builder so the UI is shared.
Build types: "portable_exe", "installer_exe".
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Awaitable, Callable, List, Optional

from config import INNO_PATH, OUTPUT_BASE
from agents.base_agent import extract_json

logger = logging.getLogger(__name__)

EmitFn = Callable[[dict], Awaitable[None]]

_PIP_TIMEOUT = 300.0
_BUILD_TIMEOUT = 600.0
_INSTALLER_TIMEOUT = 180.0
_MAX_FIX_ATTEMPTS = 3


def _human_size(num_bytes: int) -> str:
    if num_bytes <= 0:
        return "0 B"
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{int(size)} {unit}" if unit in ("B", "KB") else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def _safe_exe_name(name: str) -> str:
    """A Windows-safe, space-tolerant base name for the produced exe."""
    cleaned = re.sub(r'[<>:"/\\|?*]', "", (name or "App")).strip() or "App"
    return cleaned[:50]


class DesktopBuilder:
    def __init__(
        self,
        project_id: int,
        app_meta: dict,
        client=None,
        emit: Optional[EmitFn] = None,
        output_path: Optional[Path] = None,
    ) -> None:
        self.project_id = project_id
        self.app_meta = app_meta or {}
        self.client = client
        self._emit_fn = emit
        self.output_path = Path(output_path) if output_path else (OUTPUT_BASE / str(project_id))
        self.exe_base = _safe_exe_name(self.app_meta.get("app_name") or "App")
        self.results: dict = {"output_path": str(self.output_path), "builds": {}}

    # ── emit helpers ───────────────────────────────────────────────────────────

    async def _emit(self, payload: dict) -> None:
        if self._emit_fn is None:
            return
        try:
            await self._emit_fn(payload)
        except Exception:
            logger.debug("desktop build emit failed", exc_info=True)

    async def _log(self, message: str, level: str = "log") -> None:
        await self._emit({"type": "build_log", "message": message, "level": level})

    async def _progress(self, build_type: str, message: str, percent: Optional[int] = None) -> None:
        await self._emit({"type": "build_progress", "build_type": build_type,
                          "message": message, "percent": percent})

    # ── subprocess runner ──────────────────────────────────────────────────────

    async def _run(self, cmd: List[str], timeout: float, *, cwd: Optional[Path] = None, echo: bool = True) -> tuple[int, str]:
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=str(cwd or self.output_path),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
        except Exception as exc:  # noqa: BLE001
            await self._log(f"could not start command: {exc}", "error")
            return -1, str(exc)
        lines: List[str] = []

        async def _pump() -> None:
            assert proc.stdout is not None
            while True:
                raw = await proc.stdout.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                lines.append(line)
                if echo and line.strip():
                    await self._log(f"  {line}")

        try:
            await asyncio.wait_for(_pump(), timeout=timeout)
            await asyncio.wait_for(proc.wait(), timeout=15.0)
        except asyncio.TimeoutError:
            await self._log(f"timed out after {int(timeout)}s — killing build.", "error")
            await self._kill(proc)
            return -2, "\n".join(lines)
        except asyncio.CancelledError:
            await self._kill(proc)
            raise
        return proc.returncode or 0, "\n".join(lines)

    async def _kill(self, proc) -> None:
        try:
            from pipeline.preview_manager import _kill_process_tree
            await asyncio.to_thread(_kill_process_tree, proc.pid)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    # ── public entry ────────────────────────────────────────────────────────---

    async def build(self, files: List[dict], build_types: List[str]) -> dict:
        self.results = {"output_path": str(self.output_path), "builds": {}}

        try:
            await self._materialise(files)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Desktop project preparation failed")
            for bt in build_types:
                self.results["builds"][bt] = {"status": "failed", "error": str(exc), "build_type": bt}
            return self.results

        if not (self.output_path / "main.py").exists():
            err = "No main.py was generated — cannot build a desktop executable."
            await self._log(err, "error")
            for bt in build_types:
                self.results["builds"][bt] = {"status": "failed", "error": err, "build_type": bt}
            return self.results

        # Ship a GitHub Actions workflow so the user can produce a real Windows
        # .exe from CI even when building on macOS/Linux (PyInstaller can't
        # cross-compile). Written into the source tree → included in the zip.
        try:
            wf = self._write_github_workflow()
            await self._log(f"Added Windows-.exe CI workflow: {wf.relative_to(self.output_path)}")
        except Exception:
            logger.exception("Failed to write GitHub Actions workflow")

        if not await self._ensure_pyinstaller():
            err = "PyInstaller could not be installed — desktop build unavailable."
            for bt in build_types:
                self.results["builds"][bt] = {"status": "failed", "error": err, "build_type": bt}
            return self.results

        await self._install_requirements()
        await self._syntax_gate(files)

        # Always produce the portable exe first (the installer wraps it).
        portable = await self.build_portable_exe()

        if "installer_exe" in build_types:
            await self.build_installer_exe(portable)
        # If only the installer was requested, the portable result is still recorded.
        return self.results

    # ── preparation ─────────────────────────────────────────────────────────---

    async def _materialise(self, files: List[dict]) -> None:
        if self.output_path.exists():
            shutil.rmtree(self.output_path, ignore_errors=True)
        self.output_path.mkdir(parents=True, exist_ok=True)
        for f in files:
            rel = (f.get("path") or "").lstrip("/\\").replace("\\", "/")
            # Desktop source lives at root; skip web/mobile/doc buckets if present.
            if not rel or rel.startswith(("backend_generated/", "qa/", "frontend/", "docs/")):
                continue
            target = self.output_path / rel
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(f.get("content") or "", encoding="utf-8")
            except Exception:
                logger.debug("could not write %s", rel, exc_info=True)

    async def _ensure_pyinstaller(self) -> bool:
        await self._emit({"type": "build_status", "stage": "deps", "message": "Preparing PyInstaller…"})
        rc, _ = await self._run([sys.executable, "-c", "import PyInstaller"], 30.0, echo=False)
        if rc == 0:
            await self._log("PyInstaller already available ✓")
            return True
        await self._log("Installing PyInstaller (one-time)…")
        rc, out = await self._run(
            [sys.executable, "-m", "pip", "install", "pyinstaller", "--disable-pip-version-check", "-q"],
            _PIP_TIMEOUT, echo=False)
        if rc != 0:
            await self._log(f"Failed to install PyInstaller: {_last_error_line(out)}", "error")
            return False
        await self._log("PyInstaller installed ✓")
        return True

    async def _install_requirements(self) -> None:
        req = self.output_path / "requirements.txt"
        if not req.exists():
            return
        text = req.read_text(encoding="utf-8", errors="replace")
        # Skip if effectively empty (only comments/blank) — the stdlib-only happy path.
        meaningful = [ln for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
        if not meaningful:
            await self._log("No third-party dependencies (standard library only) ✓")
            return
        await self._log(f"Installing {len(meaningful)} app dependency(ies)…")
        rc, out = await self._run(
            [sys.executable, "-m", "pip", "install", "-r", "requirements.txt", "--disable-pip-version-check", "-q"],
            _PIP_TIMEOUT, echo=False)
        await self._log("Dependencies ready ✓" if rc == 0 else f"Dependency install issues: {_last_error_line(out)}",
                        "log" if rc == 0 else "warn")

    # ── syntax gate + auto-fix ─────────────────────────────────────────────────

    async def _syntax_gate(self, files: List[dict]) -> None:
        await self._emit({"type": "build_status", "stage": "analyze", "message": "Checking Python syntax…"})
        for attempt in range(_MAX_FIX_ATTEMPTS + 1):
            errors = self._compile_errors()
            if not errors:
                await self._log("Python syntax OK ✓")
                return
            await self._log(f"{len(errors)} syntax error(s) found.", "warn")
            for e in errors[:6]:
                await self._log(f"  {e['file']}:{e['line']}: {e['message']}", "error")
            if attempt >= _MAX_FIX_ATTEMPTS or self.client is None:
                await self._log("Leaving remaining syntax issues for review.", "warn")
                return
            await self._emit({"type": "build_status", "stage": "analyze",
                              "message": f"FrontendDeveloper fixing {len(errors)} issue(s) (attempt {attempt + 1})…"})
            changed = await self._auto_fix(errors)
            if changed == 0:
                return
            await self._emit({"type": "build_fixed", "build_type": "analyze",
                              "fix_description": f"Fixed {changed} Python file(s); re-checking…"})

    def _compile_errors(self) -> List[dict]:
        import py_compile
        errors: List[dict] = []
        for py in sorted(self.output_path.rglob("*.py")):
            if any(part in ("build", "dist", "__pycache__", "_buildenv", "venv") for part in py.parts):
                continue
            try:
                py_compile.compile(str(py), doraise=True)
            except py_compile.PyCompileError as exc:
                rel = str(py.relative_to(self.output_path)).replace("\\", "/")
                msg = str(exc.msg if hasattr(exc, "msg") else exc)
                line = 0
                m = re.search(r"line (\d+)", msg)
                if m:
                    line = int(m.group(1))
                errors.append({"file": rel, "line": line, "message": msg[:200]})
            except Exception:
                continue
        return errors

    async def _auto_fix(self, errors: List[dict]) -> int:
        referenced = {e["file"] for e in errors if e.get("file")} | {"main.py"}
        snippets = []
        for rel in list(referenced)[:10]:
            path = self.output_path / rel
            if path.exists():
                try:
                    snippets.append(f"=== {rel} ===\n{path.read_text(encoding='utf-8', errors='replace')[:3500]}")
                except Exception:
                    pass
        err_txt = "\n".join(f"- {e['file']}:{e['line']}: {e['message']}" for e in errors[:15])
        prompt = (
            "You are the DesktopDeveloper. `py_compile` reported these REAL syntax errors in the "
            f"generated Tkinter app:\n\n{err_txt}\n\nCURRENT FILES (truncated):\n" + "\n\n".join(snippets) + "\n\n"
            "Fix the Python so it compiles. Return ONLY a JSON object:\n"
            '{ "files": [ {"path": "main.py", "content": "FULL replacement file"} ] }\n'
            "Rules: standard library only (no third-party imports); full file contents with exact existing "
            "paths; only include files that change."
        )
        try:
            resp = await self.client.messages.create(
                model="claude-sonnet-4-6", max_tokens=6000,
                system="You are a Python/Tkinter expert fixing syntax errors. Reply with ONLY a JSON object.",
                messages=[{"role": "user", "content": prompt}],
            )
            data = extract_json(resp.content[0].text) or {}
        except Exception:
            logger.exception("Desktop auto-fix LLM call failed")
            return 0
        changed = 0
        for f in data.get("files", []):
            rel = (f.get("path") or "").lstrip("/\\").replace("\\", "/")
            content = f.get("content")
            if not rel or content is None or not rel.endswith(".py"):
                continue
            try:
                target = self.output_path / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
                changed += 1
            except Exception:
                continue
        if changed:
            await self._log(f"Applied fixes to {changed} Python file(s).")
        return changed

    # ── builds ──────────────────────────────────────────────────────────────---

    async def build_portable_exe(self) -> dict:
        build_type = "portable_exe"
        await self._emit({"type": "build_started", "build_type": build_type})
        await self._progress(build_type, "Compiling portable .exe with PyInstaller…", 10)
        start = time.monotonic()
        # Clean prior build/dist for a deterministic result.
        for d in ("build", "dist"):
            shutil.rmtree(self.output_path / d, ignore_errors=True)
        spec = self.output_path / f"{self.exe_base}.spec"
        if spec.exists():
            try:
                spec.unlink()
            except Exception:
                pass

        # Platform-aware flags. PyInstaller is NOT a cross-compiler: it builds
        # for the host OS only. On Windows we produce a real .exe; on macOS the
        # `--onefile --windowed` combo is rejected (a .app bundle can't be a
        # single file), so we drop --windowed and emit a single-file Mach-O
        # binary (host-OS only — still not a Windows .exe).
        is_windows = sys.platform.startswith("win")
        pyi_flags = ["--onefile", "--windowed"] if is_windows else ["--onefile"]
        artifact_name = f"{self.exe_base}.exe" if is_windows else self.exe_base
        cmd = [
            sys.executable, "-m", "PyInstaller",
            *pyi_flags, "--clean", "--noconfirm",
            "--name", self.exe_base,
            "--distpath", "dist", "--workpath", "build", "--specpath", ".",
            "main.py",
        ]
        await self._progress(build_type, "Bundling Python runtime + app…", 45)
        rc, out = await self._run(cmd, _BUILD_TIMEOUT, echo=True)
        duration = int(time.monotonic() - start)

        exe = self.output_path / "dist" / artifact_name
        if rc == 0 and exe.exists():
            size = exe.stat().st_size
            await self._progress(build_type, "Build complete!", 100)
            result = {"build_type": build_type, "status": "success", "file_path": str(exe),
                      "file_size": _human_size(size), "file_size_bytes": size, "duration_secs": duration}
            await self._emit({"type": "build_complete", **result})
            await self._log(f"Portable .exe built successfully ✓ ({_human_size(size)})")
        else:
            err = _last_error_line(out)
            result = {"build_type": build_type, "status": "failed", "error": err, "duration_secs": duration}
            await self._emit({"type": "build_failed", "build_type": build_type, "error": err})
            await self._log(f"Portable .exe build FAILED ✗ — {err}", "error")
        self.results["builds"][build_type] = result
        return result

    async def build_installer_exe(self, portable_result: dict) -> dict:
        build_type = "installer_exe"
        await self._emit({"type": "build_started", "build_type": build_type})

        # Always write the Inno Setup script so the user can build it themselves.
        iss_path = self._write_iss_script()
        await self._log(f"Generated installer script: {iss_path.name}")

        if portable_result.get("status") != "success":
            err = "Skipped — the portable .exe must build first."
            result = {"build_type": build_type, "status": "failed", "error": err}
            await self._emit({"type": "build_failed", "build_type": build_type, "error": err})
            self.results["builds"][build_type] = result
            return result

        if not INNO_PATH:
            msg = ("Inno Setup is not installed, so the installer .exe was not compiled. "
                   "The portable .exe works standalone; install Inno Setup 6 and run installer.iss to build a setup.")
            result = {"build_type": build_type, "status": "unavailable", "error": msg,
                      "iss_path": str(iss_path)}
            await self._emit({"type": "build_failed", "build_type": build_type, "error": msg, "fix_attempted": False})
            await self._log(msg, "warn")
            self.results["builds"][build_type] = result
            return result

        await self._progress(build_type, "Compiling installer with Inno Setup…", 40)
        start = time.monotonic()
        rc, out = await self._run([INNO_PATH, str(iss_path)], _INSTALLER_TIMEOUT, echo=True)
        duration = int(time.monotonic() - start)
        setup = self.output_path / "dist" / f"{self.exe_base}-Setup.exe"
        if rc == 0 and setup.exists():
            size = setup.stat().st_size
            result = {"build_type": build_type, "status": "success", "file_path": str(setup),
                      "file_size": _human_size(size), "file_size_bytes": size, "duration_secs": duration}
            await self._emit({"type": "build_complete", **result})
            await self._log(f"Installer .exe built successfully ✓ ({_human_size(size)})")
        else:
            err = _last_error_line(out)
            result = {"build_type": build_type, "status": "failed", "error": err, "duration_secs": duration}
            await self._emit({"type": "build_failed", "build_type": build_type, "error": err})
            await self._log(f"Installer build failed — {err}", "warn")
        self.results["builds"][build_type] = result
        return result

    def _write_iss_script(self) -> Path:
        app_name = self.app_meta.get("app_name") or "App"
        version = self.app_meta.get("version_name") or "1.0.0"
        exe = f"{self.exe_base}.exe"
        # AppId can be any stable GUID-ish string; derive from app id/name.
        app_id_guid = self.app_meta.get("app_id") or f"com.agentforge.{self.exe_base.lower()}"
        iss = f"""; Inno Setup script generated by AgentForge
[Setup]
AppId={{{{{app_id_guid}}}}}
AppName={app_name}
AppVersion={version}
DefaultDirName={{autopf}}\\{self.exe_base}
DefaultGroupName={app_name}
OutputDir=dist
OutputBaseFilename={self.exe_base}-Setup
Compression=lzma
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64
WizardStyle=modern

[Files]
Source: "dist\\{exe}"; DestDir: "{{app}}"; Flags: ignoreversion

[Icons]
Name: "{{group}}\\{app_name}"; Filename: "{{app}}\\{exe}"
Name: "{{autodesktop}}\\{app_name}"; Filename: "{{app}}\\{exe}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"

[Run]
Filename: "{{app}}\\{exe}"; Description: "Launch {app_name}"; Flags: nowait postinstall skipifsilent
"""
        path = self.output_path / "installer.iss"
        path.write_text(iss, encoding="utf-8")
        return path

    def _write_github_workflow(self) -> Path:
        """Write a GitHub Actions workflow that builds a real Windows .exe on a
        windows-latest runner — the cross-platform escape hatch when the local
        host is macOS/Linux (PyInstaller only targets the host OS)."""
        app_name = self.app_meta.get("app_name") or "App"
        version = self.app_meta.get("version_name") or "1.0.0"
        # Slugify for CI: PyInstaller --name, the artifact name, and the path
        # must be space-free so the YAML and the produced filename stay clean.
        exe_base = re.sub(r"[^A-Za-z0-9._-]+", "_", self.exe_base).strip("_") or "App"
        workflow = f"""# GitHub Actions — build a Windows .exe for "{app_name}"
# Auto-generated by AgentForge. PyInstaller only targets the OS it runs on, so
# this builds on a Windows runner. Push to GitHub (or run it manually from the
# Actions tab), then download the .exe from the run's Artifacts section.
name: Build Windows EXE

on:
  push:
    branches: [main, master]
  workflow_dispatch:

jobs:
  build-windows-exe:
    runs-on: windows-latest
    steps:
      - name: Check out source
        uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Install dependencies
        shell: pwsh
        run: |
          python -m pip install --upgrade pip
          if (Test-Path requirements.txt) {{ pip install -r requirements.txt }}
          pip install pyinstaller

      - name: Build portable .exe
        shell: pwsh
        run: pyinstaller --onefile --windowed --noconfirm --name "{exe_base}" main.py

      - name: Upload .exe artifact
        uses: actions/upload-artifact@v4
        with:
          name: {exe_base}-{version}-windows-exe
          path: "dist/{exe_base}.exe"
          if-no-files-found: error
"""
        wf_dir = self.output_path / ".github" / "workflows"
        wf_dir.mkdir(parents=True, exist_ok=True)
        path = wf_dir / "build-windows-exe.yml"
        path.write_text(workflow, encoding="utf-8")
        return path


def _last_error_line(out: str) -> str:
    lines = [ln for ln in out.splitlines() if ln.strip()]
    for ln in reversed(lines):
        if any(k in ln for k in ("Error", "error", "FAILED", "Exception", "Traceback",
                                 "not found", "No module", "SyntaxError", "Compile aborted")):
            return ln.strip()[:300]
    return (lines[-1].strip()[:300] if lines else "Build failed with no output.")
