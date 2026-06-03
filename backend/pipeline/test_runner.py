"""TestRunner — actually EXECUTES the generated project's tests.

This is the real-execution engine behind the QA phase. It does not *describe*
tests — it runs them as real subprocesses (pip install, pytest, npm test/build,
optionally Playwright / Flutter) and parses the genuine output into structured
results with real file/line/error information.

Every meaningful line is forwarded to an async `stream` callback so the user
watches tests run live in the agent feed. The whole thing is fail-soft: a
missing toolchain (no Node, no pytest target, no test script) downgrades that
step to `skipped` with a reason instead of crashing the pipeline.

Reuses the workspace + process helpers from preview_manager so behaviour stays
consistent with the live-preview subsystem.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Awaitable, Callable, List, Optional

from pipeline.preview_manager import (
    WORKSPACE_ROOT,
    _find_free_port,
    _find_frontend_dir,
    _kill_process_tree,
    _materialise,
    _wait_for_port,
)

logger = logging.getLogger(__name__)

# Test tooling we install into the running interpreter so pytest + reporting work
# even if the generated requirements.txt didn't list them.
_PYTEST_TOOLING = ["pytest", "pytest-asyncio", "httpx", "pytest-json-report"]

StreamFn = Callable[..., Awaitable[None]]

_INSTALL_TIMEOUT = 300.0
_TEST_TIMEOUT = 240.0
_BUILD_TIMEOUT = 300.0
_SERVER_READY_TIMEOUT = 30.0


def _npm() -> Optional[str]:
    cmd = "npm.cmd" if os.name == "nt" else "npm"
    return shutil.which(cmd) or shutil.which("npm")


def _npx() -> Optional[str]:
    cmd = "npx.cmd" if os.name == "nt" else "npx"
    return shutil.which(cmd) or shutil.which("npx")


def _flutter() -> Optional[str]:
    cmd = "flutter.bat" if os.name == "nt" else "flutter"
    return shutil.which(cmd) or shutil.which("flutter")


def _empty_suite() -> dict:
    return {"total": 0, "passed": 0, "failed": 0, "skipped": 0, "failures": [], "duration": 0.0}


class TestRunner:
    """Executes every test layer for one generated project and returns real results."""

    def __init__(
        self,
        project_id: int,
        workspace: Path,
        platform: str,
        tech_stack: str,
        stream: Optional[StreamFn] = None,
    ) -> None:
        self.project_id = project_id
        self.workspace = Path(workspace)
        self.platform = platform or "web"
        self.tech_stack = tech_stack or "nextjs_react"
        self._stream_fn = stream
        self.backend_dir = self._detect_backend_dir()
        self.frontend_dir = self._detect_frontend_dir()
        self._server_proc = None

    # ── construction helpers ──────────────────────────────────────────────────

    @classmethod
    def from_files(
        cls,
        project_id: int,
        files: List[dict],
        platform: str,
        tech_stack: str,
        stream: Optional[StreamFn] = None,
    ) -> "TestRunner":
        """Materialise the in-memory files to workspaces/<id>/ then build a runner."""
        workspace = _materialise(project_id, files)
        return cls(project_id, workspace, platform, tech_stack, stream)

    def _detect_backend_dir(self) -> Optional[Path]:
        for candidate in ("backend", "backend_generated", "server", "api", "."):
            p = self.workspace / candidate
            if (p / "main.py").exists() or (p / "requirements.txt").exists():
                return p
        # Fall back to any directory containing a requirements.txt (skip venvs)
        for req in self.workspace.rglob("requirements.txt"):
            if any(part in ("venv", "node_modules", ".venv") for part in req.parts):
                continue
            return req.parent
        return None

    def _detect_frontend_dir(self) -> Optional[Path]:
        fe = _find_frontend_dir(self.workspace)
        return fe if (fe / "package.json").exists() else None

    # ── streaming ─────────────────────────────────────────────────────────────

    async def _stream(self, message: str, **data) -> None:
        if self._stream_fn is None:
            return
        try:
            await self._stream_fn(message, data)
        except Exception:
            logger.debug("test stream callback failed", exc_info=True)

    # ── subprocess runner ───────────────────────────────────────────────────--

    async def _run(
        self,
        cmd: List[str],
        cwd: Path,
        timeout: float,
        *,
        echo: bool = True,
    ) -> tuple[int, str]:
        """Run a command, streaming each stdout line live. Returns (returncode, full_output).

        returncode -1 = failed to spawn, -2 = timed out.
        """
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=str(cwd),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
        except FileNotFoundError as exc:
            await self._stream(f"  command not found: {exc}", level="error")
            return -1, str(exc)
        except Exception as exc:  # noqa: BLE001
            await self._stream(f"  could not start command: {exc}", level="error")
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
                    await self._stream(f"  {line}", level="log")

        try:
            await asyncio.wait_for(_pump(), timeout=timeout)
            await asyncio.wait_for(proc.wait(), timeout=10.0)
        except asyncio.TimeoutError:
            await self._stream(f"  timed out after {int(timeout)}s — killing process.", level="error")
            try:
                await asyncio.to_thread(_kill_process_tree, proc.pid)
            except Exception:
                pass
            return -2, "\n".join(lines)
        except asyncio.CancelledError:
            try:
                await asyncio.to_thread(_kill_process_tree, proc.pid)
            except Exception:
                pass
            raise

        return proc.returncode or 0, "\n".join(lines)

    # ── STEP 1 — install dependencies ──────────────────────────────────────────

    async def install_dependencies(self) -> dict:
        report = {"backend": "skipped", "frontend": "skipped", "errors": []}

        if self.platform == "mobile":
            flutter = _flutter()
            if flutter:
                await self._stream("Installing Flutter packages (flutter pub get)…")
                rc, _ = await self._run([flutter, "pub", "get"], self.workspace, _INSTALL_TIMEOUT)
                report["frontend"] = "ok" if rc == 0 else "failed"
            else:
                await self._stream("Flutter SDK not found on PATH — skipping pub get.", level="warn")
            return report

        # Backend Python deps
        if self.backend_dir:
            req = self.backend_dir / "requirements.txt"
            if req.exists():
                await self._stream("Installing backend dependencies (pip install -r requirements.txt)…")
                rc, out = await self._run(
                    [sys.executable, "-m", "pip", "install", "-r", "requirements.txt", "--disable-pip-version-check", "-q"],
                    self.backend_dir,
                    _INSTALL_TIMEOUT,
                    echo=False,
                )
                report["backend"] = "ok" if rc == 0 else "failed"
                if rc != 0:
                    report["errors"].append(f"pip install: {out[-300:]}")
            # Always ensure the test tooling itself is present
            await self._stream("Ensuring test tooling is installed (pytest, httpx, json-report)…")
            await self._run(
                [sys.executable, "-m", "pip", "install", *_PYTEST_TOOLING, "--disable-pip-version-check", "-q"],
                self.backend_dir,
                _INSTALL_TIMEOUT,
                echo=False,
            )
            if report["backend"] == "skipped":
                report["backend"] = "ok"

        # Frontend Node deps
        if self.frontend_dir:
            npm = _npm()
            if npm:
                await self._stream("Installing frontend dependencies (npm install)…")
                rc, out = await self._run(
                    [npm, "install", "--no-audit", "--no-fund"],
                    self.frontend_dir,
                    _INSTALL_TIMEOUT,
                    echo=False,
                )
                report["frontend"] = "ok" if rc == 0 else "failed"
                if rc != 0:
                    report["errors"].append(f"npm install: {out[-300:]}")
            else:
                await self._stream("Node.js / npm not found on PATH — skipping frontend install.", level="warn")

        await self._stream("Dependencies ready.")
        return report

    # ── STEP 2 — start test server ──────────────────────────────────────────────

    async def start_test_server(self, port: int) -> bool:
        """Best-effort: launch the generated backend on `port` and wait for it.

        Returns True if the server answered, False otherwise. Never raises.
        """
        if not self.backend_dir or not (self.backend_dir / "main.py").exists():
            return False
        import subprocess

        await self._stream(f"Starting test server on port {port}…")
        log_path = self.backend_dir / "test_server.log"
        try:
            self._server_proc = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "main:app", "--port", str(port)],
                cwd=str(self.backend_dir),
                stdout=open(log_path, "w", encoding="utf-8"),
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
            )
        except Exception as exc:  # noqa: BLE001
            await self._stream(f"Test server failed to start: {exc}", level="error")
            return False

        ok = await _wait_for_port(port, timeout=_SERVER_READY_TIMEOUT)
        if ok:
            await self._stream("Test server ready.")
        else:
            tail = ""
            try:
                tail = log_path.read_text(encoding="utf-8", errors="replace")[-300:]
            except Exception:
                pass
            await self._stream("Test server failed to start.", level="error")
            if tail:
                await self._stream(f"  {tail}", level="error")
            await self.stop_test_server()
        return ok

    async def stop_test_server(self) -> None:
        if self._server_proc is not None:
            try:
                await asyncio.to_thread(_kill_process_tree, self._server_proc.pid)
            except Exception:
                pass
            self._server_proc = None

    # ── STEP 3 — backend tests (pytest) ─────────────────────────────────────────

    async def run_backend_tests(self, node_ids: Optional[List[str]] = None) -> dict:
        suite = _empty_suite()
        if not self.backend_dir:
            suite["skipped_reason"] = "No backend directory detected."
            return suite
        tests_dir = self.backend_dir / "tests"
        if not tests_dir.exists() and not node_ids:
            suite["skipped_reason"] = "No backend/tests directory was generated."
            return suite

        await self._stream("Running backend tests…", suite="backend")
        report_path = self.backend_dir / "pytest_report.json"
        try:
            if report_path.exists():
                report_path.unlink()
        except Exception:
            pass

        target = node_ids if node_ids else ["tests/"]
        cmd = [
            sys.executable, "-m", "pytest", *target,
            "-v", "--tb=short",
            "--json-report", f"--json-report-file={report_path.name}",
        ]
        rc, out = await self._run(cmd, self.backend_dir, _TEST_TIMEOUT)
        parsed = self._parse_pytest_report(report_path)
        if parsed is None:
            parsed = self._parse_pytest_stdout(out)
        # rc 5 = no tests collected
        if rc == 5 and parsed["total"] == 0:
            parsed["skipped_reason"] = "pytest collected no tests."
        await self._emit_suite_results("backend", parsed)
        return parsed

    def _parse_pytest_report(self, report_path: Path) -> Optional[dict]:
        if not report_path.exists():
            return None
        try:
            data = json.loads(report_path.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            return None
        suite = _empty_suite()
        summary = data.get("summary", {})
        suite["duration"] = round(data.get("duration", 0.0), 3)
        for t in data.get("tests", []):
            outcome = t.get("outcome", "")
            suite["total"] += 1
            if outcome == "passed":
                suite["passed"] += 1
            elif outcome == "skipped":
                suite["skipped"] += 1
            else:
                suite["failed"] += 1
                call = t.get("call", {}) or t.get("setup", {}) or {}
                longrepr = call.get("longrepr") or t.get("longrepr") or ""
                if isinstance(longrepr, dict):
                    longrepr = longrepr.get("reprcrash", {}).get("message", "") or json.dumps(longrepr)[:300]
                nodeid = t.get("nodeid", "")
                file_part, _, _ = nodeid.partition("::")
                suite["failures"].append({
                    "test_name": nodeid.split("::")[-1] if nodeid else "unknown",
                    "node_id": nodeid,
                    "file": file_part,
                    "line": (call.get("crash", {}) or {}).get("lineno"),
                    "error": str(longrepr)[:600],
                })
        if not suite["total"] and summary:
            suite["total"] = summary.get("total", 0)
            suite["passed"] = summary.get("passed", 0)
            suite["failed"] = summary.get("failed", 0)
            suite["skipped"] = summary.get("skipped", 0)
        return suite

    def _parse_pytest_stdout(self, out: str) -> dict:
        """Fallback parser when the json report plugin is unavailable."""
        suite = _empty_suite()
        for line in out.splitlines():
            m = re.match(r"^(tests/\S+::\S+)\s+(PASSED|FAILED|ERROR|SKIPPED)", line)
            if m:
                suite["total"] += 1
                status = m.group(2)
                if status == "PASSED":
                    suite["passed"] += 1
                elif status == "SKIPPED":
                    suite["skipped"] += 1
                else:
                    suite["failed"] += 1
                    suite["failures"].append({
                        "test_name": m.group(1).split("::")[-1],
                        "node_id": m.group(1),
                        "file": m.group(1).split("::")[0],
                        "line": None,
                        "error": "See output above.",
                    })
        m = re.search(r"(\d+) passed", out)
        if m and suite["passed"] == 0:
            suite["passed"] = int(m.group(1))
            suite["total"] += suite["passed"]
        m = re.search(r"(\d+) failed", out)
        if m and suite["failed"] == 0:
            suite["failed"] = int(m.group(1))
            suite["total"] += suite["failed"]
        return suite

    # ── STEP 4 — frontend tests (jest / vitest) ─────────────────────────────────

    async def run_frontend_tests(self) -> dict:
        suite = _empty_suite()
        if not self.frontend_dir:
            suite["skipped_reason"] = "No frontend directory detected."
            return suite

        pkg_path = self.frontend_dir / "package.json"
        try:
            pkg = json.loads(pkg_path.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            suite["skipped_reason"] = "Could not read package.json."
            return suite

        dev = {**pkg.get("devDependencies", {}), **pkg.get("dependencies", {})}
        has_jest = "jest" in dev
        has_vitest = "vitest" in dev
        if not (has_jest or has_vitest):
            suite["skipped_reason"] = "No jest/vitest configured in the generated frontend."
            return suite

        npx = _npx()
        if not npx:
            suite["skipped_reason"] = "npx not available to run the frontend test runner."
            return suite

        await self._stream("Running frontend tests…", suite="frontend")
        if has_vitest:
            report_path = self.frontend_dir / "vitest_report.json"
            cmd = [npx, "vitest", "run", "--reporter=json", f"--outputFile={report_path.name}"]
            rc, out = await self._run(cmd, self.frontend_dir, _TEST_TIMEOUT)
            parsed = self._parse_jest_like(report_path, out)
        else:
            report_path = self.frontend_dir / "jest_report.json"
            cmd = [npx, "jest", "--watchAll=false", "--json", f"--outputFile={report_path.name}"]
            rc, out = await self._run(cmd, self.frontend_dir, _TEST_TIMEOUT)
            parsed = self._parse_jest_like(report_path, out)

        await self._emit_suite_results("frontend", parsed)
        return parsed

    def _parse_jest_like(self, report_path: Path, stdout: str) -> dict:
        """Parse the Jest/Vitest --json result shape (both share testResults/assertionResults)."""
        suite = _empty_suite()
        data = None
        if report_path.exists():
            try:
                data = json.loads(report_path.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                data = None
        if data is None:
            # Jest/Vitest sometimes print the JSON blob to stdout
            m = re.search(r"\{[\s\S]*\"numTotalTests\"[\s\S]*\}", stdout)
            if m:
                try:
                    data = json.loads(m.group(0))
                except Exception:
                    data = None
        if data is None:
            suite["skipped_reason"] = "Could not parse frontend test output."
            return suite

        suite["total"] = data.get("numTotalTests", 0)
        suite["passed"] = data.get("numPassedTests", 0)
        suite["failed"] = data.get("numFailedTests", 0)
        suite["skipped"] = data.get("numPendingTests", 0)
        for file_result in data.get("testResults", []):
            file_name = file_result.get("name") or file_result.get("testFilePath") or ""
            rel = file_name.replace("\\", "/").split("/")[-1] if file_name else ""
            for assertion in file_result.get("assertionResults", []):
                if assertion.get("status") == "failed":
                    messages = assertion.get("failureMessages", []) or []
                    err = (messages[0] if messages else "Assertion failed")[:600]
                    suite["failures"].append({
                        "test_name": assertion.get("title") or assertion.get("fullName") or "unknown",
                        "node_id": assertion.get("fullName", ""),
                        "file": rel,
                        "line": None,
                        "error": err,
                    })
        return suite

    # ── STEP 5 — integration / e2e tests (playwright) ───────────────────────────

    async def run_integration_tests(self) -> dict:
        suite = _empty_suite()
        # Look for a playwright config anywhere that isn't node_modules
        cfg = None
        for name in ("playwright.config.ts", "playwright.config.js"):
            for hit in self.workspace.rglob(name):
                if "node_modules" not in hit.parts:
                    cfg = hit
                    break
            if cfg:
                break
        if cfg is None:
            suite["skipped_reason"] = "No Playwright config was generated — integration tests skipped."
            return suite

        npx = _npx()
        if not npx:
            suite["skipped_reason"] = "npx not available to run Playwright."
            return suite

        await self._stream("Running integration tests (Playwright)…", suite="integration")
        report_path = cfg.parent / "playwright_report.json"
        rc, out = await self._run(
            [npx, "playwright", "test", "--reporter=json"],
            cfg.parent,
            _TEST_TIMEOUT,
        )
        parsed = self._parse_playwright(out)
        await self._emit_suite_results("integration", parsed)
        return parsed

    def _parse_playwright(self, stdout: str) -> dict:
        suite = _empty_suite()
        m = re.search(r"\{[\s\S]*\"suites\"[\s\S]*\}", stdout)
        if not m:
            suite["skipped_reason"] = "Could not parse Playwright output."
            return suite
        try:
            data = json.loads(m.group(0))
        except Exception:
            suite["skipped_reason"] = "Could not parse Playwright JSON."
            return suite

        def _walk(suites: list) -> None:
            for s in suites:
                for spec in s.get("specs", []):
                    suite["total"] += 1
                    ok = spec.get("ok", False)
                    if ok:
                        suite["passed"] += 1
                    else:
                        suite["failed"] += 1
                        suite["failures"].append({
                            "test_name": spec.get("title", "unknown"),
                            "node_id": spec.get("title", ""),
                            "file": (spec.get("file") or "").split("/")[-1],
                            "line": spec.get("line"),
                            "error": "End-to-end assertion failed.",
                        })
                _walk(s.get("suites", []))

        _walk(data.get("suites", []))
        return suite

    # ── STEP 6 — platform-specific tests ────────────────────────────────────────

    async def run_platform_tests(self) -> dict:
        suite = _empty_suite()
        if self.platform != "mobile":
            suite["skipped_reason"] = "No platform-specific test layer for this platform."
            return suite
        flutter = _flutter()
        if not flutter:
            suite["skipped_reason"] = "Flutter SDK not found — flutter test skipped."
            return suite
        await self._stream("Running Flutter widget/unit tests…", suite="platform")
        rc, out = await self._run([flutter, "test", "--reporter=expanded"], self.workspace, _TEST_TIMEOUT)
        # Flutter reporter: "+N" passed, "-N" failed in the summary line
        m = re.search(r"(\d+)\s+passed", out)
        if m:
            suite["passed"] = int(m.group(1))
        m = re.search(r"(\d+)\s+(?:failed|error)", out)
        if m:
            suite["failed"] = int(m.group(1))
        suite["total"] = suite["passed"] + suite["failed"]
        await self._emit_suite_results("platform", suite)
        return suite

    # ── STEP 7 — build validation ────────────────────────────────────────────---

    async def run_build_validation(self) -> dict:
        result = {"success": True, "ran": False, "warnings": [], "error": ""}

        if self.platform == "mobile":
            flutter = _flutter()
            if not flutter:
                result["error"] = "Flutter SDK not found — build validation skipped."
                return result
            await self._stream("Building Flutter app (flutter build apk --debug)…", suite="build")
            rc, out = await self._run([flutter, "build", "apk", "--debug"], self.workspace, _BUILD_TIMEOUT)
            result["ran"] = True
            result["success"] = rc == 0
            if rc != 0:
                result["error"] = _last_error_line(out)
            await self._stream("APK built successfully ✓" if rc == 0 else f"Build failed ✗ — {result['error']}",
                               suite="build", level="log" if rc == 0 else "error")
            return result

        if not self.frontend_dir:
            result["error"] = "No frontend to build."
            return result
        try:
            pkg = json.loads((self.frontend_dir / "package.json").read_text(encoding="utf-8", errors="replace"))
        except Exception:
            result["error"] = "Could not read package.json."
            return result
        if "build" not in (pkg.get("scripts") or {}):
            result["error"] = "No build script defined."
            return result
        npm = _npm()
        if not npm:
            result["error"] = "npm not available."
            return result

        await self._stream("Building for production (npm run build)…", suite="build")
        rc, out = await self._run([npm, "run", "build"], self.frontend_dir, _BUILD_TIMEOUT)
        result["ran"] = True
        result["success"] = rc == 0
        if rc != 0:
            result["error"] = _last_error_line(out)
            await self._stream(f"Build failed ✗ — {result['error']}", suite="build", level="error")
        else:
            await self._stream("Build successful ✓", suite="build")
        return result

    # ── STEP 8 — orchestrate everything ──────────────────────────────────────---

    async def run_all_tests(self, install: bool = True) -> dict:
        await self._stream("Starting real test execution…", phase="start")

        install_report = await self.install_dependencies() if install else {"backend": "cached", "frontend": "cached", "errors": []}

        backend = await self.run_backend_tests()
        frontend = await self.run_frontend_tests()
        integration = await self.run_integration_tests()
        platform_suite = await self.run_platform_tests()
        build = await self.run_build_validation()

        await self.stop_test_server()

        results = self._assemble(install_report, backend, frontend, integration, platform_suite, build)
        await self._stream(
            f"Testing complete: {results['overall']['passed']}/{results['overall']['total']} passing "
            f"({results['overall']['pass_rate']}).",
            phase="done",
            results=results,
        )
        return results

    async def rerun_failed(self, suites: dict) -> dict:
        """Re-run ONLY the previously-failed tests (used by the bug-fix loop).

        `suites` is the previous results dict. Returns a fresh results dict for the
        same layers, re-running backend by node-id and frontend/integration in full
        (those runners don't support node-level selection here).
        """
        await self._stream("Re-running previously failed tests…", phase="rerun")
        prev_backend = suites.get("backend_tests", {})
        node_ids = [f.get("node_id") for f in prev_backend.get("failures", []) if f.get("node_id")]

        backend = await self.run_backend_tests(node_ids=node_ids) if node_ids else _empty_suite()
        frontend = _empty_suite()
        integration = _empty_suite()
        if suites.get("frontend_tests", {}).get("failed"):
            frontend = await self.run_frontend_tests()
        if suites.get("integration_tests", {}).get("failed"):
            integration = await self.run_integration_tests()

        build = await self.run_build_validation()
        await self.stop_test_server()
        return self._assemble({}, backend, frontend, integration, _empty_suite(), build)

    # ── assembly + emission ─────────────────────────────────────────────────---

    def _assemble(self, install_report, backend, frontend, integration, platform_suite, build) -> dict:
        total = backend["total"] + frontend["total"] + integration["total"] + platform_suite["total"]
        passed = backend["passed"] + frontend["passed"] + integration["passed"] + platform_suite["passed"]
        failed = backend["failed"] + frontend["failed"] + integration["failed"] + platform_suite["failed"]
        pass_rate = f"{round(passed / total * 100)}%" if total else "N/A"
        return {
            "install": install_report,
            "backend_tests": backend,
            "frontend_tests": frontend,
            "integration_tests": integration,
            "platform_tests": platform_suite,
            "build_validation": build,
            "overall": {
                "total": total,
                "passed": passed,
                "failed": failed,
                "pass_rate": pass_rate,
            },
        }

    async def _emit_suite_results(self, suite: str, parsed: dict) -> None:
        """Stream a per-test pass/fail line for every test in a parsed suite."""
        if parsed.get("skipped_reason"):
            await self._stream(f"  ({parsed['skipped_reason']})", suite=suite, level="warn")
            return
        for fail in parsed.get("failures", []):
            line = f"  {fail['test_name']} — FAIL ✗"
            await self._stream(line, suite=suite, level="fail", result={"status": "fail", **fail})
            if fail.get("error"):
                first = str(fail["error"]).strip().splitlines()[0][:200]
                await self._stream(f"    {first}", suite=suite, level="error")
        passed = parsed.get("passed", 0)
        if passed:
            await self._stream(
                f"  {passed} test(s) passed ✓",
                suite=suite, level="pass", result={"status": "pass", "count": passed},
            )
        await self._stream(
            f"{suite.capitalize()}: {parsed['passed']}/{parsed['total']} passed, {parsed['failed']} failed.",
            suite=suite, level="summary",
        )


def _last_error_line(out: str) -> str:
    lines = [ln for ln in out.splitlines() if ln.strip()]
    for ln in reversed(lines):
        if any(k in ln for k in ("Error", "error", "failed", "FAIL", "Cannot", "Module not found")):
            return ln.strip()[:300]
    return (lines[-1].strip()[:300] if lines else "Build failed with no output.")
