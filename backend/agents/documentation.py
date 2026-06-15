"""DocumentationAgent — produces the 7 project docs + docs/index.html."""
import datetime
import html
import json
import re
from typing import Any, Dict, List, Optional

import anthropic

from .base_agent import AgentForgeRole, extract_json


_PLATFORM_LABEL = {
    "web": "Web App",
    "mobile": "Mobile App (Flutter)",
    "desktop": "Desktop App (Electron)",
    "mobile_web": "Mobile + Web",
    "desktop_web": "Desktop + Web",
    "all": "All Platforms",
}

_PREREQ_LINKS = {
    "node":      ("Node.js v20+",  "https://nodejs.org"),
    "npm":       ("npm",           "https://www.npmjs.com"),
    "python":    ("Python 3.11+",  "https://www.python.org"),
    "flutter":   ("Flutter SDK",   "https://flutter.dev"),
    "android":   ("Android Studio","https://developer.android.com/studio"),
    "electron":  ("Electron",      "https://www.electronjs.org"),
}


class DocumentationAgentRole(AgentForgeRole):
    name: str = "Dakota Cole"
    profile: str = "DocumentationAgent"
    goal: str = "Produce complete, accurate technical documentation for every project"
    constraints: str = "Be exhaustive, accurate, and copy-paste ready. Match the project's exact tech stack."
    agent_color: str = "indigo"
    agent_display_name: str = "Dakota Cole"

    async def execute(self, context: dict, client: anthropic.AsyncAnthropic, token_callback=None) -> dict:
        """Generate all 7 documents + docs/index.html. Returns {'docs': {filename: content}, ...}."""
        project_name = context.get("project_name", "Project")
        build_meta = context.get("build_meta", {})
        narrative = await self._optional_narrative(client, context)

        files: Dict[str, str] = {}
        files["docs/README.md"] = self._readme(context, build_meta, narrative)
        files["docs/SETUP_AND_RUN.md"] = self._setup_and_run(context, narrative)
        files["docs/FRONTEND_GUIDE.md"] = self._frontend_guide(context, narrative)
        files["docs/BACKEND_GUIDE.md"] = self._backend_guide(context, narrative)
        files["docs/API_REFERENCE.md"] = self._api_reference(context)
        files["docs/AGENT_CONNECTION_MANUAL.md"] = self._agent_connection_manual(context, build_meta)

        screens = context.get("confirmed_summaries") or []
        if screens:
            files["docs/SCREENS_REFERENCE.md"] = self._screens_reference(screens, context)

        files["docs/index.html"] = self._index_html(project_name, context, build_meta, list(files.keys()))

        doc_summaries = [
            {"name": k.split("/")[-1], "path": k, "size": len(v)}
            for k, v in files.items()
        ]

        return {
            "files": [{"path": k, "content": v, "language": "markdown" if k.endswith(".md") else "html"} for k, v in files.items()],
            "docs_index": doc_summaries,
            "summary": f"Generated {len(files)} documentation files for {project_name}.",
            "message": f"📚 Documentation complete — {len(files)} documents ready.",
        }

    # ── Single LLM call for stack-specific narrative ────────────────────────────

    async def _optional_narrative(self, client: anthropic.AsyncAnthropic, context: dict) -> Dict[str, Any]:
        cto = context.get("cto_output", {})
        platform = context.get("platform", "web")
        tech_stack = context.get("tech_stack", "")
        backend_tech = cto.get("backend_tech", "FastAPI")
        frontend_tech = cto.get("frontend_tech", "Next.js")
        database = cto.get("database", "SQLite")

        prompt = (
            f"Project: {platform} app using {frontend_tech} / {backend_tech} / {database} "
            f"(tech_stack id: {tech_stack}).\n\n"
            "Return ONLY a valid JSON object with these keys:\n"
            "{\n"
            '  "common_errors": [{"error": "...", "fix": "..."}],\n'
            '  "production_build_commands": ["..."],\n'
            '  "frontend_overview": "1-paragraph description of the frontend architecture for this stack",\n'
            '  "backend_overview": "1-paragraph description of the backend architecture for this stack",\n'
            '  "deployment_tips": ["..."]\n'
            "}\n\n"
            "Be specific to the chosen stack. 4-6 common errors, 3-5 deployment tips."
        )

        try:
            text = await self._call_claude(client, prompt, 1500, None)
            data = extract_json(text)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
        return {
            "common_errors": [
                {"error": "Module not found", "fix": "Re-run `npm install` in the frontend folder."},
                {"error": "Port already in use", "fix": "Stop other dev servers on the same port, or pass `--port <free>`."},
                {"error": "Python version mismatch", "fix": "Confirm `python --version` reports 3.11 or newer."},
            ],
            "production_build_commands": ["npm run build", "uvicorn main:app --host 0.0.0.0 --port 8000"],
            "frontend_overview": f"The frontend is built with {frontend_tech} and follows a component-driven architecture.",
            "backend_overview": f"The backend is built with {backend_tech} backed by {database}.",
            "deployment_tips": [
                "Set environment variables for production secrets.",
                "Use a reverse proxy (nginx) in front of the API server.",
                "Enable HTTPS via Let's Encrypt for production domains.",
            ],
        }

    # ── README.md ───────────────────────────────────────────────────────────────

    def _readme(self, ctx: dict, build_meta: dict, narrative: dict) -> str:
        name = ctx.get("project_name", "Project")
        ceo = ctx.get("ceo_output", {})
        cto = ctx.get("cto_output", {})
        pm = ctx.get("pm_output", {})
        qa = ctx.get("qa_output", {})
        sqa = ctx.get("senior_qa_output", {})
        platform = ctx.get("platform", "web")
        date = datetime.datetime.utcnow().strftime("%Y-%m-%d")

        files = ctx.get("all_files", [])
        tests = qa.get("test_cases", []) or []
        passed = sum(1 for t in tests if (t or {}).get("status") == "Pass")

        bullets_features = "\n".join(f"- **{f.get('name','')}** — {f.get('description','')}" for f in (pm.get("features") or [])[:30]) or "- Core feature set"
        screens = "\n".join(f"- {s.get('screen_name', s.get('name','Screen'))}" for s in (pm.get("screen_breakdown") or [])[:30]) or "- (No screen list provided)"
        warnings = "\n".join(f"- {g}" for g in (sqa.get("critical_gaps") or [])[:20]) or "- No critical issues reported."

        folders = self._folder_tree(files)

        return (
            f"# {name}\n"
            f"> Generated by AgentForge on {date}\n\n"
            f"## What this app does\n\n"
            f"{ceo.get('summary') or ceo.get('business_scope', 'Application built by AgentForge.')}\n\n"
            f"## Tech Stack\n\n"
            f"| Layer    | Technology | Version |\n"
            f"|----------|------------|---------|\n"
            f"| Frontend | {cto.get('frontend_tech','—')} | latest |\n"
            f"| Backend  | {cto.get('backend_tech','—')}  | latest |\n"
            f"| Database | {cto.get('database','—')}      | latest |\n"
            f"| Platform | {_PLATFORM_LABEL.get(platform, platform)} | — |\n\n"
            f"## Quick Start\n\n"
            f"1. Extract this archive somewhere convenient.\n"
            f"2. Open a terminal in the extracted folder.\n"
            f"3. Follow the steps in `docs/SETUP_AND_RUN.md` (it lists every command).\n"
            f"4. Start the backend, then the frontend.\n"
            f"5. Open the app at the URL printed by the frontend (usually http://localhost:3000).\n\n"
            f"## Project Structure\n\n"
            f"```\n{folders}\n```\n\n"
            f"## Features Built\n\n{bullets_features}\n\n"
            f"## Screens Implemented\n\n{screens}\n\n"
            f"## Known Issues\n\n{warnings}\n\n"
            f"## Generated by AgentForge\n\n"
            f"- Timestamp: {date}\n"
            f"- Agents used: CEO · CTO · ProductManager · FrontendDeveloper · BackendDeveloper · QATester · SeniorQA · DocumentationAgent\n"
            f"- Build time: {build_meta.get('duration_str', '—')}\n"
            f"- Bug-fix iterations: {build_meta.get('bug_fix_iterations', 0)}\n"
            f"- Tests passed: {passed} / {len(tests)}\n"
            f"- Senior QA score: {sqa.get('overall_score', '—')}\n"
        )

    # ── SETUP_AND_RUN.md ───────────────────────────────────────────────────────

    def _setup_and_run(self, ctx: dict, narrative: dict) -> str:
        name = ctx.get("project_name", "Project")
        platform = ctx.get("platform", "web")
        cto = ctx.get("cto_output", {})
        backend_lang = (ctx.get("backend_language") or "python").lower()
        frontend_lang = (ctx.get("frontend_language") or "typescript").lower()

        prereqs: List[str] = []
        if frontend_lang in ("typescript", "javascript") or platform in ("web", "mobile_web", "desktop_web", "all"):
            label, link = _PREREQ_LINKS["node"]
            prereqs.append(f"- [{label}]({link})")
        if backend_lang == "python":
            label, link = _PREREQ_LINKS["python"]
            prereqs.append(f"- [{label}]({link})")
        if platform in ("mobile", "mobile_web", "all"):
            label, link = _PREREQ_LINKS["flutter"]
            prereqs.append(f"- [{label}]({link}) (for mobile)")
            label, link = _PREREQ_LINKS["android"]
            prereqs.append(f"- [{label}]({link}) (for Android builds)")
        if platform in ("desktop", "desktop_web", "all"):
            label, link = _PREREQ_LINKS["electron"]
            prereqs.append(f"- [{label}]({link}) (bundled by `npm install`)")

        env_lines = self._env_block(ctx)
        common_errors = "\n".join(
            f"**Error:** {e.get('error','')}\n**Fix:** {e.get('fix','')}\n" for e in (narrative.get("common_errors") or [])
        )
        prod_build = "\n".join(f"```bash\n{c}\n```" for c in (narrative.get("production_build_commands") or [])) or "```bash\nnpm run build\n```"

        return (
            f"# How to Set Up and Run {name}\n\n"
            f"## Prerequisites\n\n{chr(10).join(prereqs) or '- No prerequisites detected'}\n\n"
            f"## Step 1 — Extract the Project\n\n"
            f"Unzip the AgentForge download into a working folder, e.g. `~/projects/{re.sub(r'[^A-Za-z0-9_-]','_', name)[:40]}`.\n\n"
            f"## Step 2 — Install Dependencies\n\n"
            f"### Frontend\n\n```bash\ncd frontend\nnpm install\n```\n\n"
            f"### Backend\n\n```bash\ncd backend\npython3 -m venv venv\nsource venv/bin/activate    # macOS / Linux\n# venv\\Scripts\\activate     # Windows\npip install -r requirements.txt\n```\n\n"
            f"## Step 3 — Environment Setup\n\n"
            f"Copy `backend/.env.example` to `backend/.env` and fill in the values below.\n\n"
            f"```dotenv\n{env_lines}\n```\n\n"
            f"## Step 4 — Database Setup\n\n"
            f"```bash\ncd backend\npython -c \"from db.database import create_tables; create_tables()\"\n```\n\n"
            f"## Step 5 — Run the Project\n\n"
            f"### Terminal 1 — Backend\n\n```bash\ncd backend\nuvicorn main:app --reload --port 8000\n```\n\n"
            f"### Terminal 2 — Frontend\n\n```bash\ncd frontend\nnpm run dev\n```\n\n"
            f"### Open in browser\n\n`http://localhost:3000`\n\n"
            f"## Step 6 — Build for Production\n\n"
            f"{prod_build}\n\n"
            f"## Common Errors and Fixes\n\n{common_errors or '(No known stack-specific errors)'}\n"
        )

    # ── FRONTEND_GUIDE.md ──────────────────────────────────────────────────────

    def _frontend_guide(self, ctx: dict, narrative: dict) -> str:
        fe = ctx.get("frontend_output", {})
        files = fe.get("files", []) or []
        components = [f for f in files if "/components/" in (f.get("path","") or "") or "components/" in (f.get("path","") or "")]
        pages = [f for f in files if "/app/" in (f.get("path","") or "") or "/pages/" in (f.get("path","") or "")]

        comp_blocks = []
        for f in components[:40]:
            p = f.get("path", "")
            cname = p.split("/")[-1].rsplit(".", 1)[0]
            comp_blocks.append(
                f"### {cname}\n\n"
                f"- **File:** `{p}`\n"
                f"- **Purpose:** Component generated by FrontendDeveloper.\n"
                f"- **Connects to:** see imports inside the file.\n\n"
                f"Usage example:\n```tsx\n<{cname} />\n```\n"
            )

        routes_section = "\n".join(f"- `{f.get('path','')}`" for f in pages[:30]) or "- (No page files detected)"

        return (
            f"# Frontend Documentation\n\n"
            f"## Architecture Overview\n\n{narrative.get('frontend_overview','')}\n\n"
            f"## Folder Structure\n\n```\n{self._folder_tree(files)}\n```\n\n"
            f"## Components Reference\n\n{(chr(10)+chr(10)).join(comp_blocks) or '(No components emitted)'}\n\n"
            f"## State Management\n\n"
            f"State is managed locally per component. Cross-page state can be added with Zustand or React Context if needed.\n\n"
            f"## API Integration\n\n"
            f"`lib/api.ts` (or equivalent) wraps `fetch` calls to the backend. Each function corresponds to one or more endpoints in `BACKEND_GUIDE.md`. Loading and error states are tracked locally inside each component.\n\n"
            f"## WebSocket Events\n\n"
            f"If the backend exposes a `/ws/...` endpoint, connect once on page mount, listen for typed events (`type` field), and dispatch updates to local state.\n\n"
            f"## Screen Routes\n\n{routes_section}\n"
        )

    # ── BACKEND_GUIDE.md ───────────────────────────────────────────────────────

    def _backend_guide(self, ctx: dict, narrative: dict) -> str:
        be = ctx.get("backend_output", {})
        pm = ctx.get("pm_output", {})
        files = be.get("files", []) or []

        endpoints = pm.get("api_endpoints", []) or []
        ep_blocks = []
        for e in endpoints[:60]:
            method = e.get("method", "GET")
            path = e.get("path", "/")
            desc = e.get("description", "")
            ep_blocks.append(
                f"### {method} {path}\n\n"
                f"- **Purpose:** {desc}\n"
                f"- **Auth required:** see backend code for `@require_auth` decorators (default: no).\n\n"
                f"**cURL example:**\n```bash\ncurl -X {method} http://localhost:8000{path}\n```\n"
            )

        tables = pm.get("data_models", []) or []
        tbl_blocks = []
        for t in tables[:40]:
            tname = t.get("model_name", "Model")
            fields = "\n".join(f"| {fld} | — | — |" for fld in (t.get("fields") or [])[:30]) or "| id | int | no |"
            rels = ", ".join(t.get("relationships") or []) or "—"
            tbl_blocks.append(
                f"### {tname}\n\n"
                f"| Column | Type | Nullable |\n|--------|------|----------|\n{fields}\n\n"
                f"**Relationships:** {rels}\n"
            )

        return (
            f"# Backend Documentation\n\n"
            f"## Architecture Overview\n\n{narrative.get('backend_overview','')}\n\n"
            f"## Folder Structure\n\n```\n{self._folder_tree(files)}\n```\n\n"
            f"## API Endpoints\n\n{(chr(10)+chr(10)).join(ep_blocks) or '(No endpoints declared)'}\n\n"
            f"## Database Schema\n\n{(chr(10)+chr(10)).join(tbl_blocks) or '(No tables declared)'}\n\n"
            f"## Authentication Flow\n\n"
            f"If JWT auth is included: POST `/auth/login` returns `{{access_token}}`; include it in subsequent requests as `Authorization: Bearer <token>`. Protect new endpoints by depending on the `current_user` dependency.\n\n"
            f"## Environment Variables\n\n{self._env_explain(ctx)}\n\n"
            f"## Adding New Features\n\n"
            f"1. Define a new SQLAlchemy model in `db/models.py`.\n"
            f"2. Create endpoints in a new module under `api/`.\n"
            f"3. Register the router in `main.py` via `app.include_router(...)`.\n"
            f"4. Add a matching wrapper in `lib/api.ts` on the frontend.\n"
        )

    # ── API_REFERENCE.md ───────────────────────────────────────────────────────

    def _api_reference(self, ctx: dict) -> str:
        pm = ctx.get("pm_output", {})
        endpoints = pm.get("api_endpoints", []) or []
        grouped: Dict[str, List[dict]] = {}
        for e in endpoints:
            grouped.setdefault(e.get("category", "General"), []).append(e)

        sections = []
        for cat, eps in grouped.items():
            block = f"## {cat}\n\n"
            for e in eps:
                block += (
                    f"### {e.get('method','GET')} {e.get('path','/')}\n\n"
                    f"{e.get('description','')}\n\n"
                    f"```bash\ncurl -X {e.get('method','GET')} http://localhost:8000{e.get('path','/')}\n```\n\n"
                )
            sections.append(block)

        return (
            "# API Reference\n\n"
            "Base URL: `http://localhost:8000`  \n"
            "All requests: `Content-Type: application/json`\n\n"
            "## Authentication\n\n"
            "If auth is enabled: send `Authorization: Bearer <token>`. Tokens are returned by the login endpoint.\n\n"
            "## WebSocket Reference\n\n"
            "Connect to `ws://localhost:8000/ws/<project_id>`. Listen for `type` field on each event.\n\n"
            "## Rate Limits\n\n"
            "No application-level rate limit by default. Anthropic-backed endpoints inherit the configured Anthropic TPM limit.\n\n"
            "## Error Reference\n\n"
            "| Code | Meaning | How to handle |\n|------|---------|---------------|\n"
            "| 400 | Bad request | Check request body |\n"
            "| 401 | Unauthorized | Refresh token |\n"
            "| 403 | Forbidden | Check permissions |\n"
            "| 404 | Not found | Check ID exists |\n"
            "| 500 | Server error | Retry or report |\n\n"
            "## Endpoints by Category\n\n"
            + ("\n".join(sections) if sections else "_(No endpoints declared in the PRD)_\n")
        )

    # ── AGENT_CONNECTION_MANUAL.md ─────────────────────────────────────────────

    def _agent_connection_manual(self, ctx: dict, build_meta: dict) -> str:
        ceo = ctx.get("ceo_output", {})
        cto = ctx.get("cto_output", {})
        pm = ctx.get("pm_output", {})
        fe = ctx.get("frontend_output", {})
        be = ctx.get("backend_output", {})
        qa = ctx.get("qa_output", {})
        sqa = ctx.get("senior_qa_output", {})

        tests = qa.get("test_cases", []) or []
        passed = sum(1 for t in tests if (t or {}).get("status") == "Pass")
        failed = sum(1 for t in tests if (t or {}).get("status") == "Fail")

        fe_files = "\n".join(f"- `{f.get('path','')}` — generated component / page" for f in (fe.get("files") or [])[:20]) or "- (no files)"
        be_files = "\n".join(f"- `{f.get('path','')}` — generated module" for f in (be.get("files") or [])[:20]) or "- (no files)"

        return (
            "# Agent Connection Manual\n\n"
            "## Overview\n\nHow the AgentForge AI team built this project, and how their outputs connect to each other.\n\n"
            "## Agent Team\n\n"
            "| Agent | Role | Color | What they built |\n|-------|------|-------|------------------|\n"
            f"| CEO | Business scope | Purple | {ceo.get('summary','')} |\n"
            f"| CTO | Architecture | Teal | {cto.get('summary','')} |\n"
            f"| PM | PRD | Blue | {pm.get('summary','')} |\n"
            f"| FrontendDev | UI code | Amber | {len(fe.get('files', []) or [])} files |\n"
            f"| BackendDev | API + DB | Pink | {len(be.get('files', []) or [])} files |\n"
            f"| QATester | Tests | Orange | {len(tests)} test cases |\n"
            f"| SeniorQA | Review | Green | Verdict: {sqa.get('approval_verdict','—')} |\n"
            f"| DocAgent | Docs | Indigo | This manual + 6 others |\n\n"
            "## Agent Conversation Flow\n\n"
            "### CEO opened with\n\n"
            f"{ceo.get('summary','')}\n\n"
            "**Key decisions made:**\n"
            + "\n".join(f"- {g}" for g in (ceo.get('goals') or [])) + "\n\n"
            "### CTO responded\n\n"
            f"{cto.get('summary','')}\n\n"
            "**Tech stack decided:**\n"
            f"- Frontend: {cto.get('frontend_tech','—')}\n"
            f"- Backend: {cto.get('backend_tech','—')}\n"
            f"- Database: {cto.get('database','—')}\n\n"
            "### PM produced PRD\n\n"
            f"{pm.get('summary','')}\n\n"
            "**Features confirmed:**\n"
            + "\n".join(f"- {f.get('name','')}" for f in (pm.get('features') or [])[:15]) + "\n\n"
            "### FrontendDeveloper built\n\n"
            f"{fe.get('summary','')}\n\n**Files:**\n{fe_files}\n\n"
            "### BackendDeveloper built\n\n"
            f"{be.get('summary','')}\n\n**Files:**\n{be_files}\n\n"
            "### QA Results\n\n"
            f"- Total tests: **{len(tests)}**\n"
            f"- Passed: **{passed}**\n"
            f"- Failed initially: **{failed}**\n"
            f"- Bug-fix iterations: **{build_meta.get('bug_fix_iterations', 0)}**\n\n"
            "### SeniorQA verdict\n\n"
            f"{sqa.get('summary','')}\n\n"
            f"**Verdict:** {sqa.get('approval_verdict','—')} (score {sqa.get('overall_score','—')})\n\n"
            "## How Frontend Connects to Backend\n\n"
            "Every frontend `lib/api.ts` function maps directly onto a route in the backend (see `BACKEND_GUIDE.md`). The frontend handles loading/error UI; the backend handles validation, persistence, and authorization.\n"
        )

    # ── SCREENS_REFERENCE.md ───────────────────────────────────────────────────

    def _screens_reference(self, screens: List[dict], ctx: dict) -> str:
        out = ["# Screens Reference\n"]
        for s in screens:
            num = s.get("screen_number", "?")
            sname = s.get("screen_name", f"Screen {num}")
            stype = s.get("screen_type", "—")
            purpose = s.get("main_purpose", "")
            components = "\n".join(f"  - {c}" for c in (s.get("ui_components") or [])[:25])
            actions = "\n".join(f"  - {a}" for a in (s.get("user_actions") or [])[:20])
            connections = "\n".join(f"  - {c}" for c in (s.get("connections") or [])[:20])
            out.append(
                f"## Screen {num} — {sname}\n\n"
                f"**Type:** {stype}\n\n"
                f"**Original Design**\n\n"
                f"Saved at `uploads/{s.get('image_path','').split(chr(92))[-1].split('/')[-1]}`\n\n"
                f"### What AgentForge Understood\n\n"
                f"- **Main purpose:** {purpose}\n"
                f"- **UI components:**\n{components or '  - (none)'}\n"
                f"- **User actions:**\n{actions or '  - (none)'}\n"
                f"- **Connections:**\n{connections or '  - (none)'}\n\n"
            )
        return "\n".join(out)

    # ── docs/index.html ────────────────────────────────────────────────────────

    def _index_html(self, project_name: str, ctx: dict, build_meta: dict, doc_paths: List[str]) -> str:
        cto = ctx.get("cto_output", {})
        sqa = ctx.get("senior_qa_output", {})
        qa = ctx.get("qa_output", {})
        platform = ctx.get("platform", "web")
        files = ctx.get("all_files", [])
        screens = ctx.get("confirmed_summaries") or []
        tests = qa.get("test_cases", []) or []
        passed = sum(1 for t in tests if (t or {}).get("status") == "Pass")
        date = datetime.datetime.utcnow().strftime("%Y-%m-%d")

        doc_links = []
        for p in doc_paths:
            if not p.endswith(".md"):
                continue
            label = p.split("/")[-1].replace(".md", "").replace("_", " ").title()
            doc_links.append(f'<a class="doc" href="{html.escape(p.split("/")[-1])}"><span class="doc-title">{html.escape(label)}</span><span class="doc-arrow">→</span></a>')

        return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>{html.escape(project_name)} — Documentation</title>
<meta name="viewport" content="width=device-width, initial-scale=1" />
<style>
  :root {{ color-scheme: light; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: linear-gradient(135deg, #f7f8fb 0%, #eef1ff 100%); color: #0f172a; }}
  .container {{ max-width: 880px; margin: 0 auto; padding: 48px 24px 96px; }}
  .brand {{ display: flex; align-items: center; gap: 10px; margin-bottom: 28px; }}
  .brand .logo {{ width: 36px; height: 36px; border-radius: 12px; background: #4f46e5; color: white; font-weight: 700; display: flex; align-items: center; justify-content: center; }}
  .brand .name {{ font-weight: 700; font-size: 16px; color: #1e293b; }}
  h1 {{ font-size: 30px; margin: 0 0 6px; color: #0f172a; }}
  .subtitle {{ color: #64748b; font-size: 14px; margin-bottom: 28px; }}
  .badges {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 28px; }}
  .badge {{ font-size: 11px; font-weight: 600; padding: 4px 10px; border-radius: 999px; background: white; border: 1px solid #e2e8f0; color: #475569; }}
  .stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 12px; margin-bottom: 28px; }}
  .stat {{ background: white; border: 1px solid #e2e8f0; border-radius: 14px; padding: 14px; }}
  .stat .v {{ font-size: 22px; font-weight: 700; color: #0f172a; }}
  .stat .k {{ font-size: 11px; color: #64748b; text-transform: uppercase; letter-spacing: .04em; margin-top: 4px; }}
  .section {{ margin-top: 24px; }}
  h2 {{ font-size: 16px; color: #1e293b; margin-bottom: 10px; }}
  .docs {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; }}
  .doc {{ display: flex; align-items: center; justify-content: space-between; padding: 14px 16px; background: white; border: 1px solid #e2e8f0; border-radius: 14px; text-decoration: none; color: #1e293b; transition: all .15s ease; }}
  .doc:hover {{ transform: translateY(-1px); box-shadow: 0 8px 24px -10px rgba(15,23,42,.15); border-color: #c7d2fe; }}
  .doc-title {{ font-weight: 600; font-size: 14px; }}
  .doc-arrow {{ color: #4f46e5; }}
  .footer {{ margin-top: 36px; color: #94a3b8; font-size: 12px; text-align: center; }}
</style>
</head>
<body>
<div class="container">
  <div class="brand">
    <div class="logo">AF</div>
    <div class="name">AgentForge</div>
  </div>
  <h1>{html.escape(project_name)}</h1>
  <div class="subtitle">Documentation generated on {date}</div>

  <div class="badges">
    <span class="badge">{html.escape(_PLATFORM_LABEL.get(platform, platform))}</span>
    <span class="badge">{html.escape(cto.get('frontend_tech','—'))}</span>
    <span class="badge">{html.escape(cto.get('backend_tech','—'))}</span>
    <span class="badge">{html.escape(cto.get('database','—'))}</span>
  </div>

  <div class="stats">
    <div class="stat"><div class="v">{len(files)}</div><div class="k">Files generated</div></div>
    <div class="stat"><div class="v">{passed}/{len(tests)}</div><div class="k">Tests passed</div></div>
    <div class="stat"><div class="v">{len(screens)}</div><div class="k">Screens implemented</div></div>
    <div class="stat"><div class="v">{html.escape(str(build_meta.get('duration_str','—')))}</div><div class="k">Build time</div></div>
  </div>

  <div class="section">
    <h2>Documentation</h2>
    <div class="docs">
      {''.join(doc_links)}
    </div>
  </div>

  <div class="section">
    <h2>Built by the AgentForge team</h2>
    <div class="badges">
      <span class="badge">CEO · Alex Chen</span>
      <span class="badge">CTO · Jordan Kim</span>
      <span class="badge">PM · Sarah Liu</span>
      <span class="badge">FE · Maya Patel</span>
      <span class="badge">BE · Carlos Rivera</span>
      <span class="badge">QA · Riley Chen</span>
      <span class="badge">SeniorQA · Morgan Taylor</span>
      <span class="badge">Docs · Dakota Cole</span>
    </div>
  </div>

  <div class="footer">Verdict: {html.escape(sqa.get('approval_verdict','—'))} · Score {html.escape(str(sqa.get('overall_score','—')))} / 100</div>
</div>
</body>
</html>
"""

    # ── helpers ─────────────────────────────────────────────────────────────────

    def _folder_tree(self, files: List[dict], limit: int = 60) -> str:
        paths = [f.get("path", "") for f in files if f.get("path")]
        if not paths:
            return "(no files)"
        seen = sorted(set(paths))[:limit]
        return "\n".join(seen)

    def _env_block(self, ctx: dict) -> str:
        cto = ctx.get("cto_output", {})
        backend_tech = (cto.get("backend_tech") or "").lower()
        lines = [
            "# Database",
            "DATABASE_URL=sqlite:///./app.db",
            "",
            "# Auth (if enabled)",
            "SECRET_KEY=change_me_to_a_random_secret",
            "",
            "# Frontend origin (for CORS)",
            "FRONTEND_URL=http://localhost:3000",
        ]
        if "anthropic" in backend_tech or "claude" in backend_tech:
            lines.extend(["", "# Anthropic", "ANTHROPIC_API_KEY=sk-ant-..."])
        return "\n".join(lines)

    def _env_explain(self, ctx: dict) -> str:
        return (
            "| Variable | Required | Description | Example |\n|----------|----------|-------------|---------|\n"
            "| `DATABASE_URL` | yes | SQLAlchemy connection string | `sqlite:///./app.db` |\n"
            "| `SECRET_KEY` | yes (if auth) | Used to sign JWT tokens | random 32-byte hex string |\n"
            "| `FRONTEND_URL` | yes | Allowed CORS origin | `http://localhost:3000` |\n"
            "| `ANTHROPIC_API_KEY` | optional | Required only if app calls Claude | `sk-ant-...` |\n"
        )
