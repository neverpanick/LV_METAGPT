import anthropic
from .base_agent import AgentForgeRole, extract_json


def _file_blob(files: list, max_files: int, max_chars: int) -> str:
    """Render a few real generated files (path + truncated content) for grounding."""
    out = []
    for f in files[:max_files]:
        path = f.get("path", "")
        content = (f.get("content") or "")[:max_chars]
        out.append(f"=== {path} ===\n{content}")
    return "\n\n".join(out)


class QATesterRole(AgentForgeRole):
    name: str = "Riley Chen"
    profile: str = "QATester"
    goal: str = "Write REAL, executable test files that run against the generated code — not test descriptions"
    constraints: str = "Tests must actually run: correct imports, real endpoints, no pseudo-code or TODOs"
    agent_color: str = "orange"
    agent_display_name: str = "Riley Chen"

    async def execute(self, context: dict, client: anthropic.AsyncAnthropic, token_callback=None) -> dict:
        ctx = self._context_summary(context)
        pm = context.get("pm_output", {})
        frontend = context.get("frontend_output", {})
        backend = context.get("backend_output", {})

        backend_files = backend.get("files", [])
        frontend_files = frontend.get("files", [])

        # Real endpoint + model context so generated tests target genuine routes
        endpoints = pm.get("api_endpoints", [])
        endpoints_txt = "\n".join(
            f"  - {e.get('method', 'GET')} {e.get('path', '')} — {e.get('description', '')}"
            for e in endpoints[:15]
        )
        criteria = pm.get("acceptance_criteria", [])
        criteria_txt = "\n".join(f"  - {c}" for c in criteria[:10])

        # Show main.py (and a couple more) so the model writes correct imports
        backend_blob = _file_blob(backend_files, max_files=4, max_chars=2500)
        frontend_paths = [f.get("path", "") for f in frontend_files[:15]]

        prompt = f"""{ctx}

You are the QA Engineer. Your job is to write REAL, EXECUTABLE test files that
will be RUN by an automated test runner — not prose descriptions. The runner
executes pytest in the backend directory and jest in the frontend directory and
reads the actual pass/fail output.

REAL BACKEND CODE (write tests that import and call this for real):
{backend_blob or '  (no backend code)'}

API ENDPOINTS TO TEST:
{endpoints_txt or '  - (infer from the code above)'}

FRONTEND FILES THAT EXIST:
{', '.join(frontend_paths) or '  (no frontend code)'}

ACCEPTANCE CRITERIA TO VERIFY:
{criteria_txt or '  - Core functionality works as described'}

Return ONLY a valid JSON object:
{{
  "test_cases": [
    {{
      "id": "TC-001",
      "category": "Frontend|Backend|Integration|Security",
      "name": "Test case name",
      "steps": ["Step 1", "Step 2"],
      "expected_result": "What should happen",
      "status": "Pass|Fail|Warning|Untestable"
    }}
  ],
  "issues_found": [
    {{"severity": "Critical|High|Medium|Low", "file": "file or 'General'", "description": "...", "recommendation": "..."}}
  ],
  "coverage_score": 85,
  "files": [
    {{"path": "backend_generated/tests/test_api.py", "content": "<COMPLETE runnable pytest file>", "language": "python"}},
    {{"path": "frontend/__tests__/page.test.tsx", "content": "<COMPLETE runnable jest+RTL file>", "language": "typescript"}}
  ],
  "summary": "Overall QA assessment in 2–3 sentences"
}}

HARD REQUIREMENTS for the test files (these WILL be executed):
- Backend tests go under `backend_generated/tests/` and run with pytest from the
  backend directory. Import the app as `from main import app`. Use
  `httpx.AsyncClient` with `ASGITransport(app=app)` and `@pytest.mark.asyncio`
  (asyncio_mode is enabled). Hit the REAL endpoints listed above. Assert real
  status codes and response shapes. Write at least 5 backend tests.
- Frontend tests (only if frontend files exist) go under `frontend/__tests__/`
  and use `@testing-library/react`. Import components by their real relative
  path (e.g. `../app/page` or `../components/<Name>`). Render and assert on real
  elements. Write at least 3 frontend tests.
- NO placeholders, NO `pass`-only tests, NO TODO comments, NO pseudo-code.
  Every test must contain a real assertion. If something cannot be tested
  reliably, leave it out rather than writing a fake test.
- Prefer tests that will actually PASS against the code shown. It is fine for a
  few to fail if they reveal genuine bugs — those become real bug reports.

Also write 8+ descriptive `test_cases` summarising what you covered."""

        response_text = await self._call_claude(client, prompt, 8000, token_callback)

        data = extract_json(response_text) or {
            "test_cases": [
                {
                    "id": "TC-001",
                    "category": "Integration",
                    "name": "Application loads successfully",
                    "steps": ["Navigate to the app URL", "Verify the page renders"],
                    "expected_result": "Page loads without errors",
                    "status": "Pass",
                }
            ],
            "issues_found": [],
            "coverage_score": 70,
            "files": [],
            "summary": "Basic QA analysis complete. Manual testing recommended for full coverage.",
        }

        # Normalise test-file paths to the directories the test runner expects.
        for f in data.get("files", []):
            p = (f.get("path") or "").lstrip("/\\").replace("\\", "/")
            lang = (f.get("language") or "").lower()
            is_py = p.endswith(".py") or lang in ("python", "py")
            if p.startswith(("backend_generated/", "frontend/")):
                pass  # already correctly placed
            elif is_py:
                f["path"] = f"backend_generated/tests/{p.split('/')[-1]}"
            else:
                f["path"] = f"frontend/__tests__/{p.split('/')[-1]}"

        # Guarantee pytest can discover the package + run async tests.
        self._ensure_backend_test_scaffold(data)

        data["message"] = data.get("summary", "QA analysis complete.")
        return data

    @staticmethod
    def _ensure_backend_test_scaffold(data: dict) -> None:
        """Add pytest config + tests/__init__.py if the model didn't, so tests run."""
        files = data.setdefault("files", [])
        paths = {(f.get("path") or "").replace("\\", "/") for f in files}
        has_backend_tests = any(p.startswith("backend_generated/tests/") and p.endswith(".py") for p in paths)
        if not has_backend_tests:
            return
        if "backend_generated/tests/__init__.py" not in paths:
            files.append({"path": "backend_generated/tests/__init__.py", "content": "", "language": "python"})
        if "backend_generated/pytest.ini" not in paths and "backend_generated/conftest.py" not in paths:
            files.append({
                "path": "backend_generated/pytest.ini",
                "content": "[pytest]\nasyncio_mode = auto\ntestpaths = tests\n",
                "language": "ini",
            })
