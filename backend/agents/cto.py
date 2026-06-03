import anthropic
from .base_agent import AgentForgeRole, extract_json


class CTORole(AgentForgeRole):
    name: str = "Jordan Kim"
    profile: str = "CTO"
    goal: str = "Design the optimal technical architecture and choose the best tech stack"
    constraints: str = "Pragmatic choices that balance speed, maintainability, and scalability"
    agent_color: str = "teal"
    agent_display_name: str = "Jordan Kim"

    async def execute(self, context: dict, client: anthropic.AsyncAnthropic, token_callback=None) -> dict:
        ctx = self._context_summary(context)
        platform = (context.get("platform") or "").lower()
        is_mobile = platform == "mobile"
        is_desktop = platform == "desktop"

        desktop_block = ""
        if is_desktop:
            desktop_block = (
                "\nThis is a WINDOWS DESKTOP app packaged to a single portable .exe via PyInstaller. "
                "The implementation framework is Python 3 + Tkinter using the STANDARD LIBRARY ONLY "
                "(no third-party GUI/runtime deps), so it always compiles on a stock Windows + Python "
                "machine. frontend_tech should be 'Python 3 + Tkinter (ttk)', database should be local "
                "(sqlite3 or a JSON file in the user's home dir), and there is no network backend unless "
                "the requirement explicitly needs one.\n"
            )

        mobile_block = ""
        mobile_fields = ""
        if is_mobile:
            mobile_block = (
                "\nThis is a FLUTTER MOBILE app. You MUST also decide the mobile stack and justify each choice:\n"
                "  - State management: Provider (recommended) OR Bloc OR Riverpod\n"
                "  - Navigation: GoRouter (recommended)\n"
                "  - HTTP client: http package (recommended) OR Dio\n"
                "  - Local storage: SharedPreferences (recommended) OR Hive OR sqflite\n"
                "  - Authentication approach for mobile\n"
                "  - Whether offline support is needed\n"
                "The backend_tech should be a FastAPI service the app calls over REST.\n"
            )
            mobile_fields = (
                '  "state_management": "Provider | Bloc | Riverpod — with one-line rationale",\n'
                '  "navigation": "GoRouter (recommended) — rationale",\n'
                '  "http_client": "http | Dio — rationale",\n'
                '  "local_storage": "SharedPreferences | Hive | sqflite — rationale",\n'
                '  "offline_support": "yes/no — rationale",\n'
            )

        prompt = f"""{ctx}

As CTO, define the complete technical architecture for this project.
{mobile_block}{desktop_block}
Return ONLY a valid JSON object:
{{
  "frontend_tech": "{'e.g. Flutter 3 + Material 3 + Provider + GoRouter' if is_mobile else 'Python 3 + Tkinter (ttk)' if is_desktop else 'e.g. Next.js 14 + TypeScript + Tailwind CSS + shadcn/ui'}",
  "backend_tech": "e.g. FastAPI + Python 3.11 + Pydantic v2",
  "database": "e.g. PostgreSQL + SQLAlchemy 2 (or SQLite for simpler projects)",
  "architecture": "e.g. REST API + React SPA, or full-stack SSR, etc.",
  "auth_approach": "e.g. JWT tokens, NextAuth, session-based, or none for MVP",
{mobile_fields}  "key_libraries": ["library + reason", "library2 + reason"],
  "deployment_target": "e.g. Docker + VPS, Vercel + Railway, Fly.io (or Play Store for mobile)",
  "api_design": "RESTful | GraphQL | tRPC — with brief rationale",
  "folder_structure": "Recommended mono-repo or split repo structure with key folders",
  "summary": "2–3 sentences on the technical approach and why it fits this project"
}}"""

        response_text = await self._call_claude(client, prompt, 2048, token_callback)

        data = extract_json(response_text) or {
            "frontend_tech": "Next.js 14 + TypeScript + Tailwind CSS",
            "backend_tech": "FastAPI + Python 3.11",
            "database": "SQLite + SQLAlchemy",
            "architecture": "REST API + React SPA",
            "auth_approach": "JWT tokens",
            "key_libraries": ["React Query - server state", "Zod - validation"],
            "deployment_target": "Docker + VPS",
            "api_design": "RESTful",
            "folder_structure": "Monorepo: /frontend (Next.js) + /backend (FastAPI)",
            "summary": response_text[:400],
        }
        if is_desktop:
            data.setdefault("frontend_tech", "Python 3 + Tkinter (ttk)")
            data.setdefault("backend_tech", "None — self-contained desktop app")
            data.setdefault("database", "Local SQLite / JSON file in user home")
            data.setdefault("deployment_target", "Windows portable .exe (PyInstaller)")
        if is_mobile:
            data.setdefault("frontend_tech", "Flutter 3 + Material 3")
            data.setdefault("state_management", "Provider")
            data.setdefault("navigation", "GoRouter")
            data.setdefault("http_client", "http")
            data.setdefault("local_storage", "SharedPreferences")
            data.setdefault("offline_support", "no")
        data["message"] = data.get("summary", "Technical architecture defined.")
        return data
