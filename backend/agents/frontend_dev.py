import json as _json

import anthropic
from .base_agent import AgentForgeRole, extract_json


class FrontendDeveloperRole(AgentForgeRole):
    name: str = "Maya Patel"
    profile: str = "FrontendDeveloper"
    goal: str = "Generate complete, production-ready Next.js frontend code from the PRD and screen designs"
    constraints: str = "Use the CTO's tech stack; write clean, typed, maintainable code"
    agent_color: str = "amber"
    agent_display_name: str = "Maya Patel"

    async def execute(self, context: dict, client: anthropic.AsyncAnthropic, token_callback=None) -> dict:
        ctx = self._context_summary(context)
        cto = context.get("cto_output", {})
        pm = context.get("pm_output", {})

        screens = pm.get("screen_breakdown", [])
        screens_txt = "\n".join(
            f"  - {s.get('screen_name','')}: {s.get('purpose','')} → route {s.get('route','/')}"
            for s in screens[:8]
        )

        api_eps = pm.get("api_endpoints", [])
        api_txt = "\n".join(
            f"  - {e.get('method','GET')} {e.get('path','/')}: {e.get('description','')}"
            for e in api_eps[:15]
        )

        prompt = f"""{ctx}

Frontend tech: {cto.get('frontend_tech', 'Next.js 14 + TypeScript + Tailwind CSS + shadcn/ui')}

Screens to build:
{screens_txt or '  - Main application screen'}

API to integrate:
{api_txt or '  - Standard CRUD endpoints'}

Generate the complete frontend codebase. Return ONLY a valid JSON object:
{{
  "files": [
    {{
      "path": "app/layout.tsx",
      "content": "<full file content>",
      "language": "typescript"
    }},
    ...more files...
  ],
  "summary": "What was built and key architectural decisions made"
}}

CRITICAL — emit files IN THIS EXACT ORDER. Your response is capped at 8000 tokens.
If you run out of space, stop after the last completed file's closing brace —
the recovery system will keep every complete file you emitted up to that point.
Putting the HOME PAGE FIRST guarantees the preview always shows something real.

EMIT IN THIS ORDER (do not change the order, do not skip any of these):

1. app/page.tsx   ← THE MOST IMPORTANT FILE. This is the home screen the user sees.
                    Build the ENTIRE main feature here — forms, lists, state, handlers.
                    Use only standard React + Tailwind, NO custom imports beyond
                    React itself, so it works even if other files are missing.
                    NEVER use the placeholder words "Welcome", "Core Application",
                    "Main application functionality", or the bare requirement text.
2. app/layout.tsx — root layout with metadata, imports ./globals.css
3. app/globals.css — Tailwind directives (no custom CSS)
4. package.json — next 14.0.4, react 18, react-dom 18, tailwindcss, typescript,
                    autoprefixer, postcss, @types/node, @types/react, @types/react-dom
5. tsconfig.json — standard Next.js 14 config
6. tailwind.config.ts — content paths: ["./app/**/*.{{ts,tsx}}", "./components/**/*.{{ts,tsx}}"]
7. postcss.config.js — {{ tailwindcss: {{}}, autoprefixer: {{}} }}

ONLY IF YOU STILL HAVE SPACE (otherwise skip):
8. lib/utils.ts — cn() helper from clsx + tailwind-merge
9. lib/api.ts — fetch wrappers for the backend endpoints
10. one app/<route>/page.tsx per additional screen in the PRD

Hard rules:
- app/page.tsx MUST stand alone — no imports from lib/, components/, or types/
  (those files may not exist if the response truncates)
- Every page must implement its feature with real state and handlers — not just headings
- Return ONLY a valid JSON object with shape {{ "files": [...], "summary": "..." }}"""

        response_text = await self._call_claude(client, prompt, 8192, token_callback)

        data = extract_json(response_text)
        used_fallback = False
        truncated = bool(data and data.get("_truncated"))

        if not data or "files" not in data or not data.get("files"):
            data = {
                "files": self._fallback_files(context, cto),
                "summary": "Frontend scaffold generated (minimal — LLM response could not be parsed).",
            }
            used_fallback = True

        # Ensure all paths are prefixed with frontend/
        for f in data.get("files", []):
            p = f.get("path", "")
            if not p.startswith("frontend/"):
                f["path"] = f"frontend/{p}"

        count = len(data.get("files", []))
        msg = data.get("summary", f"Frontend generated: {count} files.")
        if used_fallback:
            msg = f"⚠️ Frontend fell back to a minimal scaffold — the LLM response could not be parsed. The preview will show a placeholder until this is regenerated. ({count} files)"
        elif truncated:
            msg = f"⚠️ Frontend response was truncated — recovered {count} complete files but some intended files may be missing."
        data["message"] = msg
        data["used_fallback"] = used_fallback
        data["truncated"] = truncated
        return data

    # ── fallback ──────────────────────────────────────────────────────────────

    def _fallback_files(self, context: dict, cto: dict) -> list:
        req = context.get("requirement", "Application")
        pm = context.get("pm_output", {})
        features = pm.get("features", [])
        feat_list = "\n".join(f"          <li>{f.get('name','')}: {f.get('description','')}</li>" for f in features[:6])

        pkg = {
            "name": "generated-app",
            "version": "0.1.0",
            "private": True,
            "scripts": {"dev": "next dev", "build": "next build", "start": "next start", "lint": "next lint"},
            "dependencies": {
                "next": "14.0.4",
                "react": "^18",
                "react-dom": "^18",
                "@radix-ui/react-slot": "^1.0.2",
                "class-variance-authority": "^0.7.0",
                "clsx": "^2.0.0",
                "tailwind-merge": "^2.1.0",
                "lucide-react": "^0.303.0",
                "zustand": "^4.4.7",
                "axios": "^1.6.2",
            },
            "devDependencies": {
                "typescript": "^5",
                "@types/node": "^20",
                "@types/react": "^18",
                "@types/react-dom": "^18",
                "tailwindcss": "^3.3.0",
                "postcss": "^8",
                "autoprefixer": "^10.0.1",
            },
        }

        return [
            {
                "path": "package.json",
                "content": _json.dumps(pkg, indent=2),
                "language": "json",
            },
            {
                "path": "tsconfig.json",
                "content": _json.dumps(
                    {
                        "compilerOptions": {
                            "target": "es5",
                            "lib": ["dom", "dom.iterable", "esnext"],
                            "allowJs": True,
                            "skipLibCheck": True,
                            "strict": True,
                            "noEmit": True,
                            "esModuleInterop": True,
                            "module": "esnext",
                            "moduleResolution": "bundler",
                            "resolveJsonModule": True,
                            "isolatedModules": True,
                            "jsx": "preserve",
                            "incremental": True,
                            "plugins": [{"name": "next"}],
                            "paths": {"@/*": ["./*"]},
                        },
                        "include": ["next-env.d.ts", "**/*.ts", "**/*.tsx", ".next/types/**/*.ts"],
                        "exclude": ["node_modules"],
                    },
                    indent=2,
                ),
                "language": "json",
            },
            {
                "path": "app/layout.tsx",
                "content": """import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";

const inter = Inter({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Generated App",
  description: "Built by AgentForge",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className={inter.className}>{children}</body>
    </html>
  );
}
""",
                "language": "typescript",
            },
            {
                "path": "app/globals.css",
                "content": """@tailwind base;
@tailwind components;
@tailwind utilities;

@layer base {
  :root {
    --background: 0 0% 100%;
    --foreground: 222.2 84% 4.9%;
    --primary: 222.2 47.4% 11.2%;
    --primary-foreground: 210 40% 98%;
    --border: 214.3 31.8% 91.4%;
    --radius: 0.5rem;
  }
  * { @apply border-border; }
  body { @apply bg-background text-foreground; }
}
""",
                "language": "css",
            },
            {
                "path": "app/page.tsx",
                "content": f"""export default function Home() {{
  return (
    <main className="min-h-screen bg-gradient-to-br from-slate-50 to-slate-100">
      <div className="container mx-auto px-4 py-16">
        <div className="max-w-3xl mx-auto text-center">
          <h1 className="text-4xl font-bold text-slate-900 mb-4">Welcome</h1>
          <p className="text-xl text-slate-600 mb-8">{req}</p>
          <ul className="text-left bg-white rounded-xl shadow p-6 space-y-2 text-slate-700">
{feat_list}
          </ul>
        </div>
      </div>
    </main>
  );
}}
""",
                "language": "typescript",
            },
            {
                "path": "lib/utils.ts",
                "content": """import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
""",
                "language": "typescript",
            },
            {
                "path": "lib/api.ts",
                "content": """import axios from "axios";

const api = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000",
  headers: { "Content-Type": "application/json" },
});

export default api;
""",
                "language": "typescript",
            },
        ]
