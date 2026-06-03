"""DesktopDeveloper — the FrontendDeveloper's desktop persona.

When platform == "desktop" the orchestrator routes UI generation here. It emits a
real, compilable **Python + Tkinter** desktop app that uses ONLY the standard
library, so PyInstaller can package it into a single portable .exe with no
third-party downloads (maximally reliable on a stock Windows + Python machine).

Emitted files (project-root relative):
  main.py (self-contained entry), app/*.py (optional modules), requirements.txt, README.md
"""
import json as _json

import anthropic

from .base_agent import AgentForgeRole, extract_json


def _title(text: str, fallback: str = "Desktop App") -> str:
    t = (text or "").strip().splitlines()[0][:50] if text else ""
    return t or fallback


class DesktopDeveloperRole(AgentForgeRole):
    name: str = "Maya Patel"
    profile: str = "FrontendDeveloper"   # reuse the FrontendDeveloper identity/skills row
    goal: str = "Generate a complete, compilable Python + Tkinter desktop application from the PRD"
    constraints: str = "Standard-library only (tkinter/sqlite3/json/datetime); no third-party deps; runs with `python main.py`"
    agent_color: str = "amber"
    agent_display_name: str = "Maya Patel"

    async def execute(self, context: dict, client: anthropic.AsyncAnthropic, token_callback=None) -> dict:
        ctx = self._context_summary(context)
        pm = context.get("pm_output", {})
        app_name = context.get("project_name") or _title(context.get("requirement", "Desktop App"))

        features = pm.get("features", [])
        feats_txt = "\n".join(
            f"  - {f.get('name','')}: {f.get('description','')}" for f in features[:8]
        ) or "  - Core feature from the requirement"

        prompt = f"""{ctx}

You are generating a REAL Windows desktop app that must run with `python main.py`
and be packaged into a single .exe by PyInstaller.

Framework: Python 3 + Tkinter (ttk). Use the STANDARD LIBRARY ONLY —
tkinter, tkinter.ttk, tkinter.messagebox, sqlite3, json, datetime, os, pathlib.
DO NOT import any third-party package (no PyQt, no customtkinter, no requests).

Features to implement:
{feats_txt}

Return ONLY a valid JSON object:
{{
  "files": [
    {{ "path": "main.py", "content": "<full Python>", "language": "python" }},
    ...more files...
  ],
  "summary": "What was built and the key desktop architecture decisions"
}}

Your response is capped at 8000 tokens. Emit files IN THIS EXACT ORDER and stop
cleanly after a complete file if you run low. PUT main.py FIRST and make it
SELF-CONTAINED so the app launches even if no other file exists.

EMIT IN THIS ORDER:
1. main.py  ← THE MOST IMPORTANT FILE. A complete Tkinter app:
              - `import tkinter as tk` + `from tkinter import ttk, messagebox`
              - a main App(tk.Tk) class building a real window with widgets, menus,
                and working event handlers (buttons that actually do something)
              - persistence with sqlite3 or a JSON file stored under
                `os.path.join(os.path.expanduser("~"), ".{_slug(app_name)}")`
              - `if __name__ == "__main__": App().mainloop()`
              Implement the REAL feature (lists, forms, save/load) — no `pass`,
              no `# TODO`, no empty handlers.
2. app/storage.py  ← optional: sqlite/json persistence helpers (only if main.py imports it)
3. app/<feature>.py ← optional extra screens/dialogs (only if main.py imports them)
4. requirements.txt ← LEAVE EMPTY or a single comment line; the app is stdlib-only
5. README.md

HARD RULES (prevent build failures):
- Standard library ONLY. No third-party imports anywhere.
- Valid Python 3 syntax; correct indentation; every file imports exactly what it uses.
- Use relative imports for your own modules (e.g. `from app.storage import Store`).
- main.py must run standalone if app/ files are missing.
- Return ONLY the JSON object."""

        response_text = await self._call_claude(client, prompt, 8192, token_callback)

        data = extract_json(response_text)
        used_fallback = False
        truncated = bool(data and data.get("_truncated"))

        if not data or not data.get("files"):
            data = {"files": self._fallback_files(app_name, context),
                    "summary": "Desktop scaffold generated (minimal — LLM response could not be parsed)."}
            used_fallback = True

        files = data.get("files", [])

        # Normalise paths to project root (strip any prefix the model added).
        for f in files:
            p = (f.get("path") or "").lstrip("/\\").replace("\\", "/")
            for pref in ("frontend/", "desktop/", "src/"):
                if p.startswith(pref):
                    p = p[len(pref):]
            f["path"] = p
            f.setdefault("language", "python")

        # Guarantee a runnable root main.py exists.
        if not any((f.get("path") or "") == "main.py" for f in files):
            files[:0] = self._fallback_files(app_name, context)
            used_fallback = True

        # Guarantee a requirements.txt (PyInstaller step reads it).
        if not any((f.get("path") or "").endswith("requirements.txt") for f in files):
            files.append({"path": "requirements.txt",
                          "content": "# This desktop app uses only the Python standard library.\n",
                          "language": "text"})

        data["files"] = files
        count = len(files)
        msg = data.get("summary", f"Desktop app generated: {count} files.")
        if used_fallback:
            msg = f"⚠️ Desktop generation fell back to a minimal compilable Tkinter scaffold ({count} files)."
        elif truncated:
            msg = f"⚠️ Desktop response was truncated — recovered {count} complete files."
        data["message"] = msg
        data["used_fallback"] = used_fallback
        data["truncated"] = truncated
        return data

    # ── fallback (guaranteed-runnable Tkinter app) ─────────────────────────────

    def _fallback_files(self, app_name: str, context: dict) -> list:
        req = (context.get("requirement", "A desktop application") or "A desktop application").replace('"', "'")
        title = _json.dumps(app_name[:50] or "Desktop App")
        slug = _slug(app_name)

        main_py = '''import json
import os
import tkinter as tk
from tkinter import ttk, messagebox

APP_TITLE = ''' + title + '''
DATA_DIR = os.path.join(os.path.expanduser("~"), ".''' + slug + '''")
DATA_FILE = os.path.join(DATA_DIR, "data.json")


def load_items():
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return []


def save_items(items):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(DATA_FILE, "w", encoding="utf-8") as fh:
        json.dump(items, fh, indent=2)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("640x460")
        self.minsize(480, 360)
        self.items = load_items()
        self._build_ui()
        self._refresh()

    def _build_ui(self):
        header = ttk.Frame(self, padding=12)
        header.pack(fill="x")
        ttk.Label(header, text=APP_TITLE, font=("Segoe UI", 16, "bold")).pack(side="left")

        desc = ttk.Label(self, text=''' + _json.dumps(req[:120]) + ''', foreground="#555", padding=(12, 0))
        desc.pack(fill="x")

        entry_row = ttk.Frame(self, padding=12)
        entry_row.pack(fill="x")
        self.entry = ttk.Entry(entry_row)
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda e: self.add_item())
        ttk.Button(entry_row, text="Add", command=self.add_item).pack(side="left", padx=(8, 0))

        body = ttk.Frame(self, padding=(12, 0, 12, 12))
        body.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(body, activestyle="dotbox")
        self.listbox.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(body, orient="vertical", command=self.listbox.yview)
        scroll.pack(side="left", fill="y")
        self.listbox.config(yscrollcommand=scroll.set)

        btns = ttk.Frame(self, padding=(12, 0, 12, 12))
        btns.pack(fill="x")
        ttk.Button(btns, text="Mark done / undone", command=self.toggle_item).pack(side="left")
        ttk.Button(btns, text="Delete", command=self.delete_item).pack(side="left", padx=8)
        self.status = ttk.Label(btns, text="", foreground="#777")
        self.status.pack(side="right")

    def _refresh(self):
        self.listbox.delete(0, tk.END)
        for it in self.items:
            mark = "[x]" if it.get("done") else "[ ]"
            self.listbox.insert(tk.END, f"{mark} {it.get('text','')}")
        self.status.config(text=f"{len(self.items)} item(s)")

    def add_item(self):
        text = self.entry.get().strip()
        if not text:
            return
        self.items.append({"text": text, "done": False})
        self.entry.delete(0, tk.END)
        save_items(self.items)
        self._refresh()

    def _selected(self):
        sel = self.listbox.curselection()
        return sel[0] if sel else None

    def toggle_item(self):
        i = self._selected()
        if i is None:
            return
        self.items[i]["done"] = not self.items[i].get("done")
        save_items(self.items)
        self._refresh()

    def delete_item(self):
        i = self._selected()
        if i is None:
            return
        if messagebox.askyesno("Delete", "Delete the selected item?"):
            del self.items[i]
            save_items(self.items)
            self._refresh()


if __name__ == "__main__":
    App().mainloop()
'''

        return [
            {"path": "main.py", "content": main_py, "language": "python"},
            {"path": "requirements.txt",
             "content": "# This desktop app uses only the Python standard library.\n",
             "language": "text"},
            {"path": "README.md",
             "content": f"# {app_name}\n\nA Python + Tkinter desktop app generated by AgentForge.\n\n## Run from source\n\n```\npython main.py\n```\n\n## Build a portable .exe\n\n```\npip install pyinstaller\npyinstaller --onefile --windowed --name \"{app_name}\" main.py\n```\n\nThe executable appears in `dist/`.\n",
             "language": "markdown"},
        ]


def _slug(text: str) -> str:
    import re
    s = re.sub(r"[^a-z0-9_]", "", (text or "app").lower().replace(" ", "_"))
    return s[:30] or "desktop_app"
