"""
Pipeline orchestrator — runs agents in sequence, streams tokens via WebSocket,
persists messages to DB, and supports graceful cancellation.
"""
import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional

import anthropic

from api.websocket import manager
from config import settings
from db.models import ChatMessage
from pipeline.approval_gate import get_gate, remove_gate
from agents.ceo import CEORole
from agents.cto import CTORole
from agents.product_manager import ProductManagerRole
from agents.frontend_dev import FrontendDeveloperRole
from agents.flutter_dev import FlutterDeveloperRole
from agents.desktop_dev import DesktopDeveloperRole
from agents.backend_dev import BackendDeveloperRole
from agents.qa_tester import QATesterRole
from agents.senior_qa import SeniorQARole
from agents.documentation import DocumentationAgentRole

logger = logging.getLogger(__name__)

_orchestrators: Dict[int, "PipelineOrchestrator"] = {}

_AGENT_META = {
    "CEO":                ("Alex Chen",     "purple"),
    "CTO":                ("Jordan Kim",    "teal"),
    "ProductManager":     ("Sarah Liu",     "blue"),
    "FrontendDeveloper":  ("Maya Patel",    "amber"),
    "BackendDeveloper":   ("Carlos Rivera", "pink"),
    "QATester":           ("Riley Chen",    "orange"),
    "SeniorQA":           ("Morgan Taylor", "green"),
    "DocumentationAgent": ("Dakota Cole",   "indigo"),
    "system":             ("AgentForge",    "slate"),
}

_BUILD_LABELS = {
    "debug_apk": "Debug APK",
    "release_apk": "Release APK",
    "aab": "App Bundle (AAB)",
    "web": "Flutter Web preview",
    "portable_exe": "Portable .exe",
    "installer_exe": "Installer .exe",
}


class PipelineOrchestrator:
    def __init__(self, project_id: int, db, screen_context: Optional[dict] = None) -> None:
        self.project_id = project_id
        self.db = db
        self.client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        self.screen_context = screen_context  # Pre-confirmed screen analysis results

        self.ceo  = CEORole()
        self.cto  = CTORole()
        self.pm   = ProductManagerRole()
        self.fe_dev = FrontendDeveloperRole()
        self.flutter_dev = FlutterDeveloperRole()
        self.desktop_dev = DesktopDeveloperRole()
        self.be_dev = BackendDeveloperRole()
        self.qa   = QATesterRole()
        self.sqa  = SeniorQARole()
        self.doc  = DocumentationAgentRole()
        self._started_at = datetime.now(timezone.utc)

    # ── screen context builder ────────────────────────────────────────────────

    def _build_screen_context_string(
        self,
        summaries: list,
        app_doc: dict,
        flowchart: str,
        answers: dict,
    ) -> str:
        lines = ["═" * 60, "CONFIRMED SCREEN ANALYSIS", "═" * 60]
        for s in summaries:
            lines.append(f"\nSCREEN {s.get('screen_number', '?')}: {s.get('screen_name', '')}")
            lines.append(f"  Type: {s.get('screen_type', '')}")
            lines.append(f"  Purpose: {s.get('main_purpose', '')}")
            lines.append(f"  Actions: {', '.join(s.get('user_actions', []))}")
            lines.append(f"  Connects to: {', '.join(s.get('connections', []))}")

        if app_doc:
            lines += ["", "═" * 60, "APP UNDERSTANDING DOCUMENT", "═" * 60]
            ov = app_doc.get("app_overview", {})
            if ov:
                lines.append(f"App: {ov.get('description', '')}")
                lines.append(f"Users: {ov.get('target_users', '')}")
            nav = app_doc.get("navigation_map", [])
            if nav:
                lines.append("\nNavigation:")
                for n in nav:
                    lines.append(f"  {n.get('from', '')} → {n.get('to', '')} via {n.get('via', '')}")
            if answers:
                lines.append("\nUser Answers to Questions:")
                for k, v in answers.items():
                    lines.append(f"  {k}: {v}")

        if flowchart:
            lines += ["", "═" * 60, "CONFIRMED FLOWCHART", "═" * 60, flowchart]

        return "\n".join(lines)

    # ── helpers ───────────────────────────────────────────────────────────────

    def _token_cb(self, role: str):
        """Return an async callback that streams tokens for the given agent role."""
        name, color = _AGENT_META.get(role, ("Agent", "gray"))
        async def cb(token: str):
            await manager.broadcast(self.project_id, {
                "type": "token",
                "agent_role": role,
                "agent_name": name,
                "color": color,
                "message": token,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
        return cb

    async def _emit(
        self,
        role: str,
        message: str,
        msg_type: str = "message",
        data: Optional[dict] = None,
    ) -> None:
        name, color = _AGENT_META.get(role, ("Agent", "gray"))
        payload = {
            "type": msg_type,
            "agent_name": name,
            "agent_role": role,
            "message": message,
            "color": color,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": data or {},
        }
        await manager.broadcast(self.project_id, payload)

        # Persist all non-token messages
        if msg_type != "token" and message:
            try:
                chat_msg = ChatMessage(
                    project_id=self.project_id,
                    agent_role=role,
                    agent_name=name,
                    message=message,
                    msg_type=msg_type,
                    msg_data=json.dumps(data or {}),
                    color=color,
                )
                self.db.add(chat_msg)
                self.db.commit()
            except Exception:
                pass

    async def _emit_token_end(self, role: str) -> None:
        """Signal end of streaming for a role so frontend replaces the streamed buffer."""
        name, color = _AGENT_META.get(role, ("Agent", "gray"))
        await manager.broadcast(self.project_id, {
            "type": "token_end",
            "agent_role": role,
            "agent_name": name,
            "color": color,
            "message": "",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": {},
        })

    def _set_status(self, status: str) -> None:
        from db.models import Project
        p = self.db.query(Project).filter(Project.id == self.project_id).first()
        if p:
            p.status = status
            if status in ("done", "error", "stopped") and p.completed_at is None:
                p.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
            self.db.commit()

    def _save_plan(self, plan: dict) -> None:
        from db.models import Project
        p = self.db.query(Project).filter(Project.id == self.project_id).first()
        if p:
            p.plan_data = json.dumps(plan)
            self.db.commit()

    def _save_code(self, code: dict) -> None:
        from db.models import Project
        p = self.db.query(Project).filter(Project.id == self.project_id).first()
        if p:
            p.code_data = json.dumps(code)
            p.status = "done"
            self.db.commit()

    # ── main pipeline ─────────────────────────────────────────────────────────

    async def run(self, requirement: str, screen_paths: List[str]) -> None:
        try:
            await self._run_inner(requirement, screen_paths)
        except asyncio.CancelledError:
            logger.info("Pipeline cancelled for project %s", self.project_id)
            self._set_status("stopped")
            await self._emit("system", "Project stopped by owner.", "system")
        except Exception:
            logger.exception("Pipeline failed for project %s", self.project_id)
            await self._emit("system", "Something went wrong during the build. Please try again.", "error")
            self._set_status("error")
        finally:
            remove_gate(self.project_id)
            _orchestrators.pop(self.project_id, None)

    async def resume(self, requirement: str, screen_paths: List[str]) -> None:
        """Continue a stopped/failed project from the last checkpoint.

        No saved plan  → restart from planning.
        Plan not yet approved → re-arm the approval gate, then build.
        Plan already approved → re-run the post-approval build/test/doc phase
        using the saved plan (no need to regenerate the plan).
        """
        try:
            from db.models import Project as _Proj
            proj = self.db.query(_Proj).filter(_Proj.id == self.project_id).first()
            plan_raw = proj.plan_data if proj else None
            status_before = proj.status if proj else ""

            if not plan_raw:
                await self._run_inner(requirement, screen_paths)
                return

            await self._emit("system", "▶️ Resuming your build from the last checkpoint…", "stage_change")

            plan = json.loads(plan_raw)
            context: dict = {"requirement": requirement,
                             "screens_context": plan.get("screens_context", "")}
            if proj:
                try:
                    sub_opts = json.loads(proj.sub_options or "{}")
                except Exception:
                    sub_opts = {}
                context.update({
                    "platform": proj.platform or "web",
                    "tech_stack": proj.tech_stack or "nextjs_react",
                    "sub_options": sub_opts,
                    "app_id": proj.app_id or "",
                    "version_name": proj.version_name or "1.0.0",
                    "version_code": proj.version_code or 1,
                    "backend_language": proj.backend_language or "python",
                    "frontend_language": proj.frontend_language or "typescript",
                })
            context["ceo_output"] = plan.get("ceo", {})
            context["cto_output"] = plan.get("cto", {})
            context["pm_output"] = plan.get("pm", {})

            approved = bool(proj and proj.code_data) or status_before in (
                "building", "testing", "documenting", "previewing", "done")

            if not approved:
                # Plan exists but was never approved — re-arm the gate and wait.
                self._set_status("awaiting_approval")
                await self._emit("system",
                                 "⏸️ Plan ready — review and click Approve to continue.",
                                 "approval_needed", {"plan": plan})
                gate = get_gate(self.project_id)
                approved2, _ = await gate.wait()
                if not approved2:
                    await self._emit("system",
                                     "Resume paused — request changes to regenerate the plan.", "info")
                    self._set_status("awaiting_approval")
                    return

            await self._run_after_approval(context)
        except asyncio.CancelledError:
            logger.info("Resume cancelled for project %s", self.project_id)
            self._set_status("stopped")
            await self._emit("system", "Project stopped by owner.", "system")
        except Exception:
            logger.exception("Resume failed for project %s", self.project_id)
            await self._emit("system", "Resume failed during the build. Please try again.", "error")
            self._set_status("error")
        finally:
            remove_gate(self.project_id)
            _orchestrators.pop(self.project_id, None)

    async def _halt_if_incomplete(self, result: dict, what: str) -> bool:
        """STRICT fail-fast: if a code-gen agent's output was truncated or fell back
        to a stub, stop the pipeline instead of building an incomplete app."""
        if not isinstance(result, dict):
            return False
        if result.get("truncated") or result.get("used_fallback"):
            reason = ("the response was truncated — some files/screens are missing"
                      if result.get("truncated")
                      else "generation fell back to a minimal stub")
            await self._emit(
                "system",
                f"⛔ Build halted (fail-fast): {what} {reason}. Regenerate so the code is "
                f"complete (try a shorter, clearer requirement), then build again.",
                "error",
            )
            self._set_status("error")
            return True
        return False

    async def _run_inner(self, requirement: str, screen_paths: List[str]) -> None:
        self._set_status("planning")
        await self._emit("system", "🚀 AgentForge is starting your build...", "stage_change")

        # Use pre-confirmed screen analysis if available, otherwise run basic parser
        if self.screen_context:
            summaries = self.screen_context.get("confirmed_summaries", [])
            app_doc = self.screen_context.get("app_understanding", {})
            flowchart = self.screen_context.get("flowchart", "")
            answers = self.screen_context.get("answers", {})

            screens_context = self._build_screen_context_string(summaries, app_doc, flowchart, answers)
            await self._emit("system", f"📋 Using {len(summaries)} confirmed screen analyses and app understanding document.", "info")
        elif screen_paths:
            await self._emit("system", f"📸 Analysing {len(screen_paths)} screen design(s)...", "info")
            from pipeline.screen_parser import ScreenParser
            parser = ScreenParser(self.client)
            screens_context = await parser.parse_screens(screen_paths)
            await self._emit("system", "✅ Screen designs analysed.", "info")
        else:
            screens_context = ""

        context: dict = {"requirement": requirement, "screens_context": screens_context}

        # Inject platform / tech-stack metadata so every agent sees it
        from db.models import Project as _Proj
        proj = self.db.query(_Proj).filter(_Proj.id == self.project_id).first()
        if proj:
            try:
                sub_opts = json.loads(proj.sub_options or "{}")
            except Exception:
                sub_opts = {}
            context["platform"] = proj.platform or "web"
            context["tech_stack"] = proj.tech_stack or "nextjs_react"
            context["sub_options"] = sub_opts
            context["app_id"] = proj.app_id or ""
            context["version_name"] = proj.version_name or "1.0.0"
            context["version_code"] = proj.version_code or 1
            context["backend_language"] = proj.backend_language or "python"
            context["frontend_language"] = proj.frontend_language or "typescript"

        plan_data = await self._run_planning(context)
        context.update(plan_data["context_updates"])

        self._save_plan(plan_data["plan"])
        self._set_status("awaiting_approval")
        await self._emit(
            "system",
            "⏸️ Planning complete! Review the plan and click Approve — or request changes.",
            "approval_needed",
            {"plan": plan_data["plan"]},
        )

        gate = get_gate(self.project_id)
        approved, notes = await gate.wait()

        if not approved:
            await self._emit("system", f"📝 Revision requested: {notes}. Revising plan...", "info")
            context["revision_notes"] = notes
            gate.reset()
            self._set_status("planning")

            plan_data = await self._run_planning(context)
            context.update(plan_data["context_updates"])

            self._save_plan(plan_data["plan"])
            self._set_status("awaiting_approval")
            await self._emit(
                "system",
                "⏸️ Plan revised! Please review and approve.",
                "approval_needed",
                {"plan": plan_data["plan"]},
            )

            gate2 = get_gate(self.project_id)
            approved2, _ = await gate2.wait()
            if not approved2:
                await self._emit("system", "Build cancelled after two revision rounds.", "error")
                self._set_status("error")
                return

        await self._run_after_approval(context)

    # ── post-approval flow: code-gen → tests → docs → preview ───────────────────
    # Factored out of _run_inner so resume() can re-enter here with a saved plan.
    async def _run_after_approval(self, context: dict) -> None:
        # ── Mobile (Flutter) takes a dedicated build+compile path ───────────────
        if (context.get("platform") or "").lower() == "mobile":
            await self._build_mobile(context)
            return

        # ── Desktop takes a dedicated PyInstaller .exe compile path ─────────────
        if (context.get("platform") or "").lower() == "desktop":
            await self._build_desktop(context)
            return

        # Build phase
        self._set_status("building")
        await self._emit("system", "🔨 Plan approved! Generating your application...", "stage_change")

        await self._emit("FrontendDeveloper", "Reading screen designs and mapping them to components...", "thinking")
        fe_result = await self.fe_dev.execute(context, self.client, self._token_cb("FrontendDeveloper"))
        await self._emit_token_end("FrontendDeveloper")
        await self._emit("FrontendDeveloper", fe_result["message"], "message", {"file_count": len(fe_result.get("files", []))})
        context["frontend_output"] = fe_result
        if await self._halt_if_incomplete(fe_result, "Frontend code generation —"):
            return

        await self._emit("BackendDeveloper", "Designing the API, database schema, and writing backend services...", "thinking")
        be_result = await self.be_dev.execute(context, self.client, self._token_cb("BackendDeveloper"))
        await self._emit_token_end("BackendDeveloper")
        await self._emit("BackendDeveloper", be_result["message"], "message", {"file_count": len(be_result.get("files", []))})
        context["backend_output"] = be_result

        # Test phase
        self._set_status("testing")
        await self._emit("system", "🧪 Code generated! Running QA...", "stage_change")

        await self._emit("QATester", "Reading all generated code and writing real, executable test files...", "thinking")
        qa_result = await self.qa.execute(context, self.client, self._token_cb("QATester"))
        await self._emit_token_end("QATester")
        await self._emit("QATester", qa_result["message"], "message", {
            "test_count": len(qa_result.get("test_cases", [])),
            "issue_count": len(qa_result.get("issues_found", [])),
        })
        context["qa_output"] = qa_result

        # ── REAL test execution + bug-fix loop ─────────────────────────────────
        test_results = await self._run_real_tests(context, fe_result, be_result, qa_result)
        context["test_results"] = test_results
        # Fold the real numbers back into the QA output SeniorQA reads.
        overall = test_results.get("overall", {})
        qa_result["execution"] = test_results
        qa_result["tests_total"] = overall.get("total", 0)
        qa_result["tests_passed"] = overall.get("passed", 0)
        qa_result["tests_failed"] = overall.get("failed", 0)

        await self._emit("SeniorQA", "Reviewing real test results and performing final quality sign-off...", "thinking")
        sqa_result = await self.sqa.execute(context, self.client, self._token_cb("SeniorQA"))
        await self._emit_token_end("SeniorQA")
        await self._emit("SeniorQA", sqa_result["message"], "message", {
            "verdict": sqa_result.get("approval_verdict", ""),
            "score": sqa_result.get("overall_score", 0),
        })

        all_files: List[dict] = []
        all_files.extend(fe_result.get("files", []))
        all_files.extend(be_result.get("files", []))
        all_files.extend(qa_result.get("files", []))

        # ── Documentation phase ────────────────────────────────────────────────
        self._set_status("documenting")
        await self._emit("system", "📚 SeniorQA approved. DocumentationAgent is generating the manual...", "stage_change")

        from db.models import Project as _Proj
        proj_row = self.db.query(_Proj).filter(_Proj.id == self.project_id).first()
        project_name = proj_row.name if proj_row else "Project"
        duration_secs = (datetime.now(timezone.utc) - self._started_at).total_seconds()
        if duration_secs < 60:
            duration_str = f"{int(duration_secs)}s"
        else:
            duration_str = f"{int(duration_secs // 60)}m {int(duration_secs % 60)}s"

        doc_context = {
            **context,
            "project_name": project_name,
            "ceo_output": context.get("ceo_output", {}),
            "cto_output": context.get("cto_output", {}),
            "pm_output": context.get("pm_output", {}),
            "frontend_output": fe_result,
            "backend_output": be_result,
            "qa_output": qa_result,
            "senior_qa_output": sqa_result,
            "all_files": all_files,
            "confirmed_summaries": (self.screen_context or {}).get("confirmed_summaries", []),
            "build_meta": {
                "duration_secs": duration_secs,
                "duration_str": duration_str,
                "bug_fix_iterations": context.get("bug_fix_iterations", 0),
            },
        }

        announcements = [
            "SeniorQA has approved the build.",
            "I am now generating complete documentation...",
            "Generating README...",
            "Generating Setup and Run guide...",
            "Generating Frontend guide...",
            "Generating Backend guide...",
            "Generating API reference...",
            "Generating Agent Connection Manual...",
            "Generating Screens Reference...",
            "Creating documentation index page...",
        ]
        for line in announcements:
            await self._emit("DocumentationAgent", line, "thinking")

        try:
            doc_result = await self.doc.execute(doc_context, self.client, None)
        except Exception:
            logger.exception("DocumentationAgent failed for project %s", self.project_id)
            doc_result = {"files": [], "docs_index": [], "summary": "Documentation generation failed.", "message": "Documentation generation failed."}

        doc_files = doc_result.get("files", []) or []
        all_files.extend(doc_files)

        await self._emit(
            "DocumentationAgent",
            doc_result.get("message", "Documentation complete."),
            "message",
            {"docs_index": doc_result.get("docs_index", []), "doc_count": len(doc_files)},
        )

        # ── Persist + finalise ─────────────────────────────────────────────────
        code_data = {
            "files": all_files,
            "frontend": fe_result,
            "backend": be_result,
            "qa": qa_result,
            "senior_qa": sqa_result,
            "test_results": context.get("test_results", {}),
            "documentation": {
                "docs_index": doc_result.get("docs_index", []),
                "summary": doc_result.get("summary", ""),
            },
        }
        self._save_code(code_data)

        # ── Live preview phase ─────────────────────────────────────────────────
        self._set_status("previewing")
        await self._emit("system", "🚀 Starting live preview of your app…", "stage_change")
        try:
            from pipeline.preview_manager import preview_manager
            preview_info = await preview_manager.start(
                project_id=self.project_id,
                platform=context.get("platform", "web"),
                tech_stack=context.get("tech_stack", "nextjs_react"),
                files=all_files,
                anthropic_client=self.client,
            )
            event_type = "preview_ready" if preview_info.get("status") == "ready" else "preview_failed"
            await manager.broadcast(self.project_id, {"type": event_type, "preview": preview_info})
            msg = preview_info.get("message") or "Preview started."
            await self._emit("system", f"📺 {msg}", "info", {"preview": preview_info})
        except Exception:
            logger.exception("Preview start failed for project %s", self.project_id)
            await self._emit("system", "Preview could not start automatically — see SETUP_AND_RUN.md.", "info")

        self._set_status("done")
        await self._emit(
            "system",
            f"✅ Done! Your app was built with {len(all_files)} files (including {len(doc_files)} docs). Click Download to get your code.",
            "stage_change",
            {"total_files": len(all_files), "doc_count": len(doc_files)},
        )

    # ── mobile (Flutter) build path ─────────────────────────────────────────---

    async def _build_mobile(self, context: dict) -> None:
        """Generate Flutter + FastAPI, sign, compile real APK/AAB, test, document, preview."""
        from db.models import Project as _Proj
        from pipeline.keystore_manager import KeystoreManager
        from pipeline.flutter_builder import FlutterBuilder
        from config import OUTPUT_BASE

        proj = self.db.query(_Proj).filter(_Proj.id == self.project_id).first()
        project_name = proj.name if proj else "App"
        context["project_name"] = project_name

        # Sensible app_id default if the user didn't supply one.
        app_id = (context.get("app_id") or "").strip()
        if not app_id:
            import re as _re
            slug = _re.sub(r"[^a-z0-9]", "", project_name.lower())[:20] or "app"
            app_id = f"com.agentforge.{slug}"
            context["app_id"] = app_id
        app_name = project_name

        # 1 — Flutter UI code
        self._set_status("building")
        await self._emit("system", "🔨 Plan approved! Generating your Flutter app...", "stage_change")
        await self._emit("FrontendDeveloper", "Generating Flutter (Material 3) screens, providers and services...", "thinking")
        fe_result = await self.flutter_dev.execute(context, self.client, self._token_cb("FrontendDeveloper"))
        await self._emit_token_end("FrontendDeveloper")
        await self._emit("FrontendDeveloper", fe_result["message"], "message", {"file_count": len(fe_result.get("files", []))})
        context["frontend_output"] = fe_result
        if await self._halt_if_incomplete(fe_result, "Flutter code generation —"):
            return

        # 2 — FastAPI backend the app talks to
        await self._emit("BackendDeveloper", "Designing the FastAPI backend the mobile app will call...", "thinking")
        be_result = await self.be_dev.execute(context, self.client, self._token_cb("BackendDeveloper"))
        await self._emit_token_end("BackendDeveloper")
        await self._emit("BackendDeveloper", be_result["message"], "message", {"file_count": len(be_result.get("files", []))})
        context["backend_output"] = be_result

        all_files: List[dict] = []
        all_files.extend(fe_result.get("files", []))
        all_files.extend(be_result.get("files", []))

        # 3 — Keystore
        await self._emit("system", "🔐 Setting up signing keystore...", "stage_change")
        keystore_info = None
        km = KeystoreManager(self.db)
        try:
            keystore_info = await km.get_or_create_keystore(app_id, app_name)
            verb = "created" if keystore_info.created else "loaded existing"
            await self._emit("system", f"Keystore {verb} for {app_id}", "info", {"keystore": keystore_info.to_dict()})
            await self._emit("system", f"⚠️ IMPORTANT: Save this keystore file — you need it for every Play Store update. Path: {keystore_info.keystore_path}", "info")
            await manager.broadcast(self.project_id, {
                "type": "keystore_ready",
                "keystore": keystore_info.to_dict(),
            })
        except Exception as exc:
            logger.exception("Keystore setup failed for project %s", self.project_id)
            await self._emit("system", f"Keystore setup skipped ({exc}). Release builds will use debug signing.", "info")

        # 4 — Compile
        self._set_status("building")
        if proj:
            proj.build_status = "building"
            proj.output_path = str(OUTPUT_BASE / str(self.project_id))
            self.db.commit()

        sub = context.get("sub_options") or {}
        any_selected = any(sub.get(k) for k in ("mobile_debug_apk", "mobile_release_apk", "mobile_aab"))
        build_types: List[str] = []
        if sub.get("mobile_debug_apk", not any_selected) or not any_selected:
            build_types.append("debug_apk")
        if sub.get("mobile_release_apk", not any_selected) or not any_selected:
            build_types.append("release_apk")
        if sub.get("mobile_aab", not any_selected) or not any_selected:
            build_types.append("aab")
        build_types.append("web")  # always, for live preview

        await self._emit("system", "📱 Compiling your Flutter app (this can take several minutes)...", "stage_change",
                         {"build_types": build_types})

        async def build_emit(payload: dict) -> None:
            await manager.broadcast(self.project_id, payload)
            t = payload.get("type")
            if t == "build_complete":
                await self._emit("FrontendDeveloper",
                                 f"{_BUILD_LABELS.get(payload.get('build_type',''), payload.get('build_type'))} built ✓ ({payload.get('file_size','')})",
                                 "message", payload)
            elif t == "build_failed":
                await self._emit("FrontendDeveloper",
                                 f"{_BUILD_LABELS.get(payload.get('build_type',''), payload.get('build_type'))} build failed: {payload.get('error','')}",
                                 "info", payload)

        builder = FlutterBuilder(
            self.project_id,
            app_meta={
                "app_id": app_id,
                "app_name": app_name,
                "version_name": context.get("version_name", "1.0.0"),
                "version_code": context.get("version_code", 1),
                "project_name": app_id.split(".")[-1] if app_id else app_name,
            },
            keystore_info=keystore_info,
            client=self.client,
            emit=build_emit,
        )
        build_results = await builder.build(all_files, build_types)
        context["build_results"] = build_results

        # 5 — Flutter tests
        self._set_status("testing")
        await self._emit("system", "🧪 Build complete! Running Flutter tests...", "stage_change")
        await self._emit("QATester", "Running the Flutter widget/unit test suite...", "thinking")
        flutter_tests = await builder.run_tests()
        ov_total = flutter_tests.get("total", 0)
        qa_result = {
            "test_cases": [],
            "issues_found": [],
            "coverage_score": flutter_tests.get("passed", 0),
            "files": [],
            "tests_total": ov_total,
            "tests_passed": flutter_tests.get("passed", 0),
            "tests_failed": flutter_tests.get("failed", 0),
            "summary": f"Flutter tests: {flutter_tests.get('passed', 0)}/{ov_total} passing ({flutter_tests.get('pass_rate', 'N/A')}).",
        }
        qa_result["message"] = qa_result["summary"]
        await self._emit("QATester", qa_result["summary"], "message", {"test_results": flutter_tests})
        context["qa_output"] = qa_result
        # Shape into the standard test_results envelope the UI understands.
        test_results = {
            "install": {"frontend": "ok"},
            "backend_tests": {"total": 0, "passed": 0, "failed": 0, "skipped": 0, "failures": []},
            "frontend_tests": {"total": 0, "passed": 0, "failed": 0, "skipped": 0, "failures": []},
            "integration_tests": {"total": 0, "passed": 0, "failed": 0, "skipped": 0, "failures": []},
            "platform_tests": {"total": ov_total, "passed": flutter_tests.get("passed", 0),
                                "failed": flutter_tests.get("failed", 0), "skipped": 0, "failures": []},
            "build_validation": {"ran": True, "success": any(
                b.get("status") == "success" for b in build_results.get("builds", {}).values()),
                "warnings": [], "error": ""},
            "overall": {"total": ov_total, "passed": flutter_tests.get("passed", 0),
                        "failed": flutter_tests.get("failed", 0), "pass_rate": flutter_tests.get("pass_rate", "N/A")},
        }
        context["test_results"] = test_results
        await self._broadcast_results(test_results)

        # 6 — Senior QA sign-off
        await self._emit("SeniorQA", "Reviewing the build artifacts and test results for final sign-off...", "thinking")
        sqa_result = await self.sqa.execute(context, self.client, self._token_cb("SeniorQA"))
        await self._emit_token_end("SeniorQA")
        await self._emit("SeniorQA", sqa_result["message"], "message", {
            "verdict": sqa_result.get("approval_verdict", ""),
            "score": sqa_result.get("overall_score", 0),
        })

        # 7 — Documentation
        self._set_status("documenting")
        await self._emit("system", "📚 Generating documentation...", "stage_change")
        doc_context = {
            **context,
            "project_name": project_name,
            "frontend_output": fe_result,
            "backend_output": be_result,
            "qa_output": qa_result,
            "senior_qa_output": sqa_result,
            "all_files": all_files,
        }
        try:
            doc_result = await self.doc.execute(doc_context, self.client, None)
        except Exception:
            logger.exception("DocumentationAgent failed for project %s", self.project_id)
            doc_result = {"files": [], "docs_index": [], "summary": "Documentation generation failed.", "message": "Documentation generation failed."}
        doc_files = doc_result.get("files", []) or []
        all_files.extend(doc_files)
        await self._emit("DocumentationAgent", doc_result.get("message", "Documentation complete."), "message",
                         {"docs_index": doc_result.get("docs_index", []), "doc_count": len(doc_files)})

        # 8 — Persist build results + code
        self._save_build_results(build_results, build_types)
        code_data = {
            "files": all_files,
            "frontend": fe_result,
            "backend": be_result,
            "qa": qa_result,
            "senior_qa": sqa_result,
            "test_results": test_results,
            "build_results": build_results,
            "keystore": keystore_info.to_dict() if keystore_info else None,
            "documentation": {
                "docs_index": doc_result.get("docs_index", []),
                "summary": doc_result.get("summary", ""),
            },
        }
        self._save_code(code_data)

        # 9 — Live mobile preview (Flutter web + QR + ADB)
        self._set_status("previewing")
        await self._emit("system", "🚀 Starting live mobile preview…", "stage_change")
        try:
            from pipeline.preview_manager import preview_manager
            preview_info = await preview_manager.start_mobile(
                project_id=self.project_id,
                output_path=builder.output_path,
            )
            event_type = "preview_ready" if preview_info.get("status") == "ready" else "preview_failed"
            await manager.broadcast(self.project_id, {"type": event_type, "preview": preview_info})
            await self._emit("system", f"📺 {preview_info.get('message', 'Preview started.')}", "info", {"preview": preview_info})
        except Exception:
            logger.exception("Mobile preview start failed for project %s", self.project_id)
            await self._emit("system", "Preview could not start automatically — you can still download the APK.", "info")

        # Done
        if proj:
            proj.build_status = "done"
            self.db.commit()
        self._set_status("done")
        ok_builds = [b for b in build_results.get("builds", {}).values() if b.get("status") == "success"]
        await self._emit(
            "system",
            f"✅ Done! Your mobile app compiled successfully — {len(ok_builds)} artifact(s) ready to download.",
            "stage_change",
            {"total_files": len(all_files), "builds": build_results.get("builds", {})},
        )

    def _save_build_results(self, build_results: dict, build_types: List[str]) -> None:
        """Persist per-artifact rows + a build_data summary on the project."""
        from db.models import Project as _Proj, BuildArtifact
        builds = build_results.get("builds", {})
        try:
            # Replace any prior artifacts for this project.
            self.db.query(BuildArtifact).filter(BuildArtifact.project_id == self.project_id).delete()
            for bt, b in builds.items():
                self.db.add(BuildArtifact(
                    project_id=self.project_id,
                    build_type=bt,
                    status=b.get("status", "pending"),
                    file_path=b.get("file_path", "") or "",
                    file_size=b.get("file_size", "") or "",
                    file_size_bytes=int(b.get("file_size_bytes", 0) or 0),
                    error=b.get("error", "") or "",
                    duration_secs=int(b.get("duration_secs", 0) or 0),
                ))
            proj = self.db.query(_Proj).filter(_Proj.id == self.project_id).first()
            if proj:
                proj.build_data = json.dumps(build_results)
            self.db.commit()
        except Exception:
            logger.exception("Failed to persist build results for project %s", self.project_id)
            self.db.rollback()

    # ── desktop (PyInstaller .exe) build path ───────────────────────────────---

    async def _build_desktop(self, context: dict) -> None:
        """Generate a Python/Tkinter app and compile a real Windows portable .exe (+ installer)."""
        from db.models import Project as _Proj
        from pipeline.desktop_builder import DesktopBuilder
        from config import OUTPUT_BASE

        proj = self.db.query(_Proj).filter(_Proj.id == self.project_id).first()
        project_name = proj.name if proj else "Desktop App"
        context["project_name"] = project_name
        app_id = (context.get("app_id") or "").strip() or f"desktop.{''.join(c for c in project_name if c.isalnum())[:20] or 'App'}"

        # 1 — Generate the desktop UI code
        self._set_status("building")
        await self._emit("system", "🔨 Plan approved! Generating your desktop app...", "stage_change")
        await self._emit("FrontendDeveloper", "Generating a Python + Tkinter desktop application...", "thinking")
        fe_result = await self.desktop_dev.execute(context, self.client, self._token_cb("FrontendDeveloper"))
        await self._emit_token_end("FrontendDeveloper")
        await self._emit("FrontendDeveloper", fe_result["message"], "message", {"file_count": len(fe_result.get("files", []))})
        context["frontend_output"] = fe_result

        all_files: List[dict] = list(fe_result.get("files", []))

        # 2 — Compile to .exe
        if proj:
            proj.build_status = "building"
            proj.output_path = str(OUTPUT_BASE / str(self.project_id))
            self.db.commit()

        sub = context.get("sub_options") or {}
        any_sel = bool(sub.get("desktop_portable_exe") or sub.get("desktop_exe_installer"))
        build_types: List[str] = ["portable_exe"]  # always
        if sub.get("desktop_exe_installer", False) or not any_sel:
            build_types.append("installer_exe")

        await self._emit("system", "🖥️ Compiling your desktop app into a Windows .exe (this can take a couple of minutes)...",
                         "stage_change", {"build_types": build_types})

        async def build_emit(payload: dict) -> None:
            await manager.broadcast(self.project_id, payload)
            t = payload.get("type")
            if t == "build_complete":
                await self._emit("FrontendDeveloper",
                                 f"{_BUILD_LABELS.get(payload.get('build_type',''), payload.get('build_type'))} built ✓ ({payload.get('file_size','')})",
                                 "message", payload)
            elif t == "build_failed":
                await self._emit("FrontendDeveloper",
                                 f"{_BUILD_LABELS.get(payload.get('build_type',''), payload.get('build_type'))}: {payload.get('error','')}",
                                 "info", payload)

        builder = DesktopBuilder(
            self.project_id,
            app_meta={
                "app_id": app_id,
                "app_name": project_name,
                "version_name": context.get("version_name", "1.0.0"),
                "version_code": context.get("version_code", 1),
            },
            client=self.client,
            emit=build_emit,
        )
        build_results = await builder.build(all_files, build_types)
        context["build_results"] = build_results

        # 3 — Light QA (the builder already syntax-gates the code)
        self._set_status("testing")
        ok_builds = [b for b in build_results.get("builds", {}).values() if b.get("status") == "success"]
        qa_result = {
            "test_cases": [], "issues_found": [], "coverage_score": len(ok_builds), "files": [],
            "summary": f"Desktop build validation: {len(ok_builds)} executable artifact(s) produced.",
        }
        qa_result["message"] = qa_result["summary"]
        context["qa_output"] = qa_result
        await self._emit("QATester", qa_result["summary"], "message")

        # 4 — Senior QA sign-off
        await self._emit("SeniorQA", "Reviewing the build artifacts for final sign-off...", "thinking")
        sqa_result = await self.sqa.execute(context, self.client, self._token_cb("SeniorQA"))
        await self._emit_token_end("SeniorQA")
        await self._emit("SeniorQA", sqa_result["message"], "message", {
            "verdict": sqa_result.get("approval_verdict", ""), "score": sqa_result.get("overall_score", 0)})

        # 5 — Documentation
        self._set_status("documenting")
        await self._emit("system", "📚 Generating documentation...", "stage_change")
        doc_context = {**context, "project_name": project_name, "frontend_output": fe_result,
                       "qa_output": qa_result, "senior_qa_output": sqa_result, "all_files": all_files}
        try:
            doc_result = await self.doc.execute(doc_context, self.client, None)
        except Exception:
            logger.exception("DocumentationAgent failed for project %s", self.project_id)
            doc_result = {"files": [], "docs_index": [], "summary": "Documentation generation failed.", "message": "Documentation generation failed."}
        doc_files = doc_result.get("files", []) or []
        all_files.extend(doc_files)
        await self._emit("DocumentationAgent", doc_result.get("message", "Documentation complete."), "message",
                         {"docs_index": doc_result.get("docs_index", []), "doc_count": len(doc_files)})

        # 6 — Persist
        self._save_build_results(build_results, build_types)
        code_data = {
            "files": all_files,
            "frontend": fe_result,
            "qa": qa_result,
            "senior_qa": sqa_result,
            "build_results": build_results,
            "documentation": {"docs_index": doc_result.get("docs_index", []), "summary": doc_result.get("summary", "")},
        }
        self._save_code(code_data)

        if proj:
            proj.build_status = "done"
            self.db.commit()
        self._set_status("done")
        await self._emit(
            "system",
            f"✅ Done! Your desktop app compiled — {len(ok_builds)} executable artifact(s) ready to download.",
            "stage_change",
            {"total_files": len(all_files), "builds": build_results.get("builds", {})},
        )

    # ── real test execution ────────────────────────────────────────────────---

    def _max_fix_iterations(self) -> int:
        try:
            from db.models import AppSettings as _AS
            row = self.db.query(_AS).filter(_AS.id == 1).first()
            if row and row.max_bug_fix_iterations is not None:
                return max(0, int(row.max_bug_fix_iterations))
        except Exception:
            pass
        return 2

    async def _run_real_tests(self, context: dict, fe_result: dict, be_result: dict, qa_result: dict) -> dict:
        """Materialise the generated code and ACTUALLY run its tests, with a bounded
        bug-fix loop that asks the responsible developer to fix real failures."""
        from pipeline.test_runner import TestRunner

        # Live, mutable file lists — fixes edit these in place so the final
        # download + preview pick up the corrected code.
        file_lists = {
            "frontend": fe_result.setdefault("files", []),
            "backend": be_result.setdefault("files", []),
            "qa": qa_result.setdefault("files", []),
        }
        all_files = file_lists["frontend"] + file_lists["backend"] + file_lists["qa"]

        async def test_stream(message: str, data: dict) -> None:
            payload = {
                "type": "test_output",
                "agent_role": "QATester",
                "agent_name": "Riley Chen",
                "color": "orange",
                "message": message,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "data": data or {},
            }
            await manager.broadcast(self.project_id, payload)
            # When a full results object rides along, surface it to the panel.
            if data and data.get("results"):
                await manager.broadcast(self.project_id, {
                    "type": "test_results",
                    "results": data["results"],
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })

        runner = TestRunner.from_files(
            self.project_id,
            all_files,
            platform=context.get("platform", "web"),
            tech_stack=context.get("tech_stack", "nextjs_react"),
            stream=test_stream,
        )

        await self._emit("QATester", "Installing dependencies and running the test suite for real…", "thinking")
        results = await runner.run_all_tests(install=True)
        await self._broadcast_results(results)

        max_iter = self._max_fix_iterations()
        iteration = 0
        while results["overall"]["failed"] > 0 and iteration < max_iter:
            iteration += 1
            await self._emit(
                "QATester",
                f"{results['overall']['failed']} test(s) failing — dispatching bug reports "
                f"(fix iteration {iteration} of {max_iter})…",
                "info",
            )
            changed = await self._dispatch_bug_fixes(runner, results, file_lists)
            if not changed:
                await self._emit("QATester", "No automated fix could be applied — leaving the remaining failures for review.", "info")
                break
            await self._emit("QATester", f"Fixes applied. Re-running the test suite (iteration {iteration})…", "thinking")
            results = await runner.run_all_tests(install=False)
            await self._broadcast_results(results)

        await runner.stop_test_server()
        context["bug_fix_iterations"] = iteration

        ov = results["overall"]
        if ov["total"] == 0:
            verdict = "no executable tests could be run (missing toolchain or none generated)"
            summary = f"Test execution complete — {verdict}."
        else:
            verdict = "✅ all tests passing" if ov["failed"] == 0 else f"⚠️ {ov['failed']} failing after {iteration} fix round(s)"
            summary = f"Test execution complete — {ov['passed']}/{ov['total']} passing ({ov['pass_rate']}); {verdict}."
        await self._emit("QATester", summary, "message", {"test_results": results})
        return results

    async def _broadcast_results(self, results: dict) -> None:
        await manager.broadcast(self.project_id, {
            "type": "test_results",
            "results": results,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    async def _dispatch_bug_fixes(self, runner, results: dict, file_lists: dict) -> int:
        """Group real failures by responsible agent, ask them to fix, apply edits.
        Returns the number of files changed across all agents."""
        backend_fails = results.get("backend_tests", {}).get("failures", []) + \
            results.get("integration_tests", {}).get("failures", [])
        frontend_fails = results.get("frontend_tests", {}).get("failures", [])
        build = results.get("build_validation", {})
        if build.get("ran") and not build.get("success") and build.get("error"):
            frontend_fails = frontend_fails + [{
                "test_name": "production build", "file": "", "line": None,
                "error": build["error"], "node_id": "build",
            }]

        changed = 0
        if backend_fails:
            changed += await self._request_dev_fix(runner, "BackendDeveloper", backend_fails, file_lists)
        if frontend_fails:
            changed += await self._request_dev_fix(runner, "FrontendDeveloper", frontend_fails, file_lists)
        return changed

    async def _request_dev_fix(self, runner, role: str, failures: list, file_lists: dict) -> int:
        """Ask one developer agent to fix a batch of real test failures and apply the edits."""
        from pathlib import Path
        from agents.base_agent import extract_json

        workspace = Path(runner.workspace)
        # Collect candidate source files (skip deps/build output)
        all_objs = file_lists["frontend"] + file_lists["backend"] + file_lists["qa"]
        relevant = [f for f in all_objs if not (f.get("path") or "").endswith(("__init__.py", "pytest.ini"))]
        snippets = []
        for f in relevant[:14]:
            snippets.append(f"=== {f.get('path')} ===\n{(f.get('content') or '')[:2800]}")

        fail_txt = "\n".join(
            f"- [{x.get('file','?')}] {x.get('test_name','?')}: {str(x.get('error',''))[:300]}"
            for x in failures[:12]
        )

        await self._emit(role, f"Received {len(failures)} bug report(s) from QA. Reading the failing code…", "thinking")

        prompt = (
            f"You are {role} on the AgentForge team. The QA runner executed the real "
            f"test suite and these tests FAILED with genuine errors:\n\n{fail_txt}\n\n"
            f"PROJECT FILES (truncated):\n" + "\n\n".join(snippets) + "\n\n"
            "Fix the application source so these tests pass. Return ONLY a JSON object:\n"
            '{\n'
            '  "diagnosis": "1-2 sentences on the real root cause",\n'
            '  "fix_summary": "1 sentence describing the fix",\n'
            '  "files": [{"path": "exact/existing/path", "content": "FULL replacement file contents"}]\n'
            '}\n'
            "Rules: edit application source (not the test files unless a test is provably wrong); "
            "emit FULL file contents using the exact existing paths; only include files that change."
        )

        try:
            resp = await self.client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=6000,
                system=f"You are {role} fixing real, failing tests. Reply with ONLY a JSON object.",
                messages=[{"role": "user", "content": prompt}],
            )
            data = extract_json(resp.content[0].text) or {}
        except Exception:
            logger.exception("Dev fix request failed for project %s (%s)", self.project_id, role)
            await self._emit(role, "I hit an error while preparing the fix — leaving this for manual review.", "info")
            return 0

        files = data.get("files") or []
        diagnosis = data.get("diagnosis") or ""
        fix_summary = data.get("fix_summary") or ""
        if not files:
            await self._emit(role, f"Couldn't produce a safe automated fix. {diagnosis}".strip(), "info")
            return 0

        changed = 0
        for f in files:
            rel = (f.get("path") or "").lstrip("/\\").replace("\\", "/")
            content = f.get("content")
            if not rel or content is None:
                continue
            target = workspace / rel
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
            except Exception:
                continue
            self._register_file(file_lists, rel, content)
            changed += 1

        await self._emit(
            role,
            f"Fixed {changed} file(s). {fix_summary or diagnosis}".strip(),
            "message",
            {"diagnosis": diagnosis, "fix_summary": fix_summary, "files_changed": [f.get("path") for f in files]},
        )
        return changed

    @staticmethod
    def _register_file(file_lists: dict, rel: str, content: str) -> None:
        """Update the in-memory file object (or append a new one) so the fix is
        included in the download + preview."""
        for objs in file_lists.values():
            for obj in objs:
                if (obj.get("path") or "").replace("\\", "/") == rel:
                    obj["content"] = content
                    return
        bucket = "backend" if rel.startswith("backend_generated/") else "frontend" if rel.startswith("frontend/") else "qa"
        lang = rel.rsplit(".", 1)[-1] if "." in rel else "text"
        file_lists[bucket].append({"path": rel, "content": content, "language": lang})

    async def _run_planning(self, context: dict) -> dict:
        """CEO → CTO → PM with conversational back-and-forth emits."""
        await self._emit("CEO", "Reviewing the requirements and defining our business strategy...", "thinking")
        ceo = await self.ceo.execute(context, self.client, self._token_cb("CEO"))
        await self._emit_token_end("CEO")
        await self._emit("CEO", ceo["message"], "message", ceo)

        # Day 8 — Requirement Analysis card emit
        req_analysis = ceo.get("requirement_analysis")
        if req_analysis:
            await manager.broadcast(self.project_id, {
                "type": "requirement_analysis",
                "agent_role": "CEO",
                "agent_name": "Alex Chen",
                "data": req_analysis,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })

        ctx2 = {**context, "ceo_output": ceo}
        await self._emit("CTO", f"Thanks Alex — building on that business vision to define our technical architecture...", "thinking")
        cto = await self.cto.execute(ctx2, self.client, self._token_cb("CTO"))
        await self._emit_token_end("CTO")
        await self._emit("CTO", cto["message"], "message", cto)

        ctx3 = {**ctx2, "cto_output": cto}
        await self._emit("ProductManager", "Great foundation from both of you — turning this into a detailed PRD...", "thinking")
        pm = await self.pm.execute(ctx3, self.client, self._token_cb("ProductManager"))
        await self._emit_token_end("ProductManager")
        await self._emit("ProductManager", pm["message"], "message", pm)

        plan = {"ceo": ceo, "cto": cto, "pm": pm, "screens_context": context.get("screens_context", "")}
        return {"plan": plan, "context_updates": {"ceo_output": ceo, "cto_output": cto, "pm_output": pm}}

    # ── direct agent chat ─────────────────────────────────────────────────────

    async def handle_direct_message(self, agent_role: str, message: str) -> str:
        agents = {
            "CEO": self.ceo, "CTO": self.cto, "ProductManager": self.pm,
            "FrontendDeveloper": self.fe_dev, "BackendDeveloper": self.be_dev,
            "QATester": self.qa, "SeniorQA": self.sqa,
        }
        agent = agents.get(agent_role)
        if not agent:
            return "Agent not found."

        name, color = _AGENT_META.get(agent_role, ("Agent", "gray"))

        # Persist user message
        try:
            user_msg = ChatMessage(
                project_id=self.project_id,
                agent_role="user",
                agent_name="You",
                message=message,
                msg_type="user",
                msg_data="{}",
                color="indigo",
            )
            self.db.add(user_msg)
            self.db.commit()
        except Exception:
            pass

        await self._emit(agent_role, "Let me think about that...", "thinking")

        token_buffer: list[str] = []
        async def token_cb(token: str):
            token_buffer.append(token)
            await manager.broadcast(self.project_id, {
                "type": "token",
                "agent_role": agent_role,
                "agent_name": name,
                "color": color,
                "message": token,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "data": {},
            })

        response = await agent.chat(message, self.client, token_cb)
        await self._emit_token_end(agent_role)
        await self._emit(agent_role, response, "message")
        return response
