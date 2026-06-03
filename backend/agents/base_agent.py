"""
Base class for all AgentForge agents.

Each agent is a MetaGPT Role subclass for structural/identity purposes.
LLM calls use the Anthropic SDK directly via the execute() method,
giving full control over prompts and responses without MetaGPT config files.
"""
import asyncio
import json
import logging
import re
from typing import Any, Awaitable, Callable, Optional, TypeVar

import anthropic
from pydantic import ConfigDict

T = TypeVar("T")


async def call_anthropic_with_retry(
    func: Callable[[], Awaitable[T]],
    *,
    max_attempts: int = 5,
    base_delay: float = 2.0,
) -> T:
    """Invoke an async Anthropic SDK call, retrying on 429 rate-limit and 529 overload.

    Honours the server's `retry-after` header when present; otherwise uses
    exponential backoff (base_delay * 2**attempt, capped at 60s).
    """
    for attempt in range(max_attempts):
        try:
            return await func()
        except anthropic.RateLimitError as exc:
            if attempt == max_attempts - 1:
                raise
            retry_after = None
            try:
                hdrs = getattr(exc.response, "headers", None)
                if hdrs is not None:
                    raw = hdrs.get("retry-after") or hdrs.get("Retry-After")
                    if raw:
                        retry_after = float(raw)
            except Exception:
                retry_after = None
            delay = retry_after if retry_after is not None else base_delay * (2 ** attempt)
            delay = max(1.0, min(delay, 60.0))
            logger.warning(
                "Anthropic 429 rate limit; sleeping %.1fs (attempt %d/%d) before retry",
                delay, attempt + 1, max_attempts,
            )
            await asyncio.sleep(delay)
        except anthropic.APIStatusError as exc:
            if getattr(exc, "status_code", None) != 529 or attempt == max_attempts - 1:
                raise
            delay = min(base_delay * (2 ** attempt), 60.0)
            logger.warning(
                "Anthropic 529 overload; sleeping %.1fs (attempt %d/%d) before retry",
                delay, attempt + 1, max_attempts,
            )
            await asyncio.sleep(delay)
    raise RuntimeError("call_anthropic_with_retry: exhausted attempts without raising")

_TONE_SUFFIX = {
    "professional": "Maintain a professional, authoritative tone.",
    "friendly": "Use a warm, approachable, and collaborative tone.",
    "technical": "Use precise technical language and be concise.",
    "creative": "Be innovative and think outside conventional solutions.",
}

logger = logging.getLogger(__name__)

try:
    from metagpt.roles.role import Role as _MetaGPTRole

    _BASE = _MetaGPTRole
    _USING_METAGPT = True
except Exception:
    from pydantic import BaseModel

    _BASE = BaseModel  # type: ignore[assignment]
    _USING_METAGPT = False


def extract_json(text: str) -> Optional[dict]:
    """Extract the first valid JSON object from an arbitrary string.

    Falls back to recovering complete file entries from a truncated JSON response
    when the LLM ran out of tokens mid-array.
    """
    # Try direct parse
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass

    # Strip markdown code fences
    for pattern in [r"```json\s*([\s\S]*?)\s*```", r"```\s*([\s\S]*?)\s*```"]:
        m = re.search(pattern, text)
        if m:
            try:
                return json.loads(m.group(1))
            except json.JSONDecodeError:
                pass

    # Grab largest {...} block
    m = re.search(r"\{[\s\S]*\}", text)
    if m:
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            pass

    # Recovery from truncated JSON: pull out complete file objects from a partial
    # response of the form {"files": [{"path": "...", "content": "...", ...}, ...
    recovered = _recover_truncated_files(text)
    if recovered:
        return recovered

    return None


def _recover_truncated_files(text: str) -> Optional[dict]:
    """Best-effort recovery of file objects from a truncated `files: [...]` array."""
    files: list[dict] = []
    # Find the start of the files array
    idx = text.find('"files"')
    if idx == -1:
        return None
    bracket = text.find("[", idx)
    if bracket == -1:
        return None
    i = bracket + 1
    n = len(text)
    while i < n:
        # Skip whitespace/commas between objects
        while i < n and text[i] in " ,\n\r\t":
            i += 1
        if i >= n or text[i] != "{":
            break
        depth = 0
        start = i
        in_string = False
        escape = False
        while i < n:
            ch = text[i]
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = not in_string
            elif not in_string:
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        i += 1
                        break
            i += 1
        else:
            # Hit EOF without closing — the last object is partial
            break
        chunk = text[start:i]
        try:
            obj = json.loads(chunk)
            if isinstance(obj, dict) and obj.get("path") and obj.get("content") is not None:
                files.append(obj)
        except json.JSONDecodeError:
            break
    if not files:
        return None
    summary_match = re.search(r'"summary"\s*:\s*"([^"\\]*(?:\\.[^"\\]*)*)"', text)
    return {
        "files": files,
        "summary": summary_match.group(1) if summary_match else f"Recovered {len(files)} files from a truncated response.",
        "_truncated": True,
    }


class AgentForgeRole(_BASE):  # type: ignore[valid-type]
    """
    Base MetaGPT Role subclass for all AgentForge agents.

    Subclasses MUST implement execute(context, client) -> dict,
    where the dict always contains a "message" key (shown in the UI feed).
    """

    name: str = ""
    profile: str = ""
    goal: str = ""
    constraints: str = ""
    agent_color: str = ""
    agent_display_name: str = ""

    # Only set model_config when not inheriting from MetaGPT Role
    # (MetaGPT Role already carries arbitrary_types_allowed + extra="allow")
    if not _USING_METAGPT:
        model_config = ConfigDict(arbitrary_types_allowed=True, extra="allow")

    def load_skill_config(self) -> dict:
        """Load this agent's system_prompt, skills, tone and custom_instructions from DB."""
        try:
            from db.database import SessionLocal
            from db.models import AgentSkill
            db = SessionLocal()
            try:
                row = db.query(AgentSkill).filter(AgentSkill.agent_name == self.profile).first()
                if row:
                    return {
                        "system_prompt": row.system_prompt,
                        "skills": json.loads(row.skills or "[]"),
                        "tone": row.tone or "professional",
                        "custom_instructions": row.custom_instructions or "",
                    }
            finally:
                db.close()
        except Exception:
            pass
        return {
            "system_prompt": f"You are {self.name}, {self.profile}. Respond with ONLY a JSON object.",
            "skills": [],
            "tone": "professional",
            "custom_instructions": "",
        }

    def build_system_prompt(self) -> str:
        """Assemble a full system prompt from DB config."""
        cfg = self.load_skill_config()
        prompt = cfg["system_prompt"]
        skills = cfg["skills"]
        if skills:
            skill_str = ", ".join(
                f"{s['name']} ({s.get('expertise', 'expert')})" for s in skills
            )
            prompt += f"\n\nYour expertise: {skill_str}."
        custom = cfg.get("custom_instructions", "").strip()
        if custom:
            prompt += f"\n\nAdditional instructions: {custom}"
        tone_line = _TONE_SUFFIX.get(cfg.get("tone", "professional"), "")
        if tone_line:
            prompt += f"\n{tone_line}"
        return prompt

    async def _call_claude(
        self,
        client: anthropic.AsyncAnthropic,
        prompt: str,
        max_tokens: int,
        token_callback=None,
    ) -> str:
        """Call Claude with optional streaming. Tokens are forwarded via token_callback."""
        system = self.build_system_prompt()

        async def _streamed() -> str:
            full_text = ""
            async with client.messages.stream(
                model="claude-sonnet-4-6",
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": prompt}],
            ) as stream:
                async for text in stream.text_stream:
                    full_text += text
                    await token_callback(text)
            return full_text

        async def _oneshot() -> str:
            resp = await client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": prompt}],
            )
            return resp.content[0].text

        return await call_anthropic_with_retry(_streamed if token_callback else _oneshot)

    async def execute(self, context: dict, client: anthropic.AsyncAnthropic, token_callback=None) -> dict:
        raise NotImplementedError("Subclasses must implement execute()")

    async def chat(self, message: str, client: anthropic.AsyncAnthropic, token_callback=None) -> str:
        """Direct chat with the owner — always available regardless of pipeline stage."""
        system = (
            f"You are {self.name}, {self.profile} at an AI software development company. "
            f"Your primary goal: {self.goal}. "
            "Answer the user's question helpfully, concisely, and in plain English."
        )

        async def _streamed() -> str:
            full_text = ""
            async with client.messages.stream(
                model="claude-sonnet-4-6",
                max_tokens=2048,
                system=system,
                messages=[{"role": "user", "content": message}],
            ) as stream:
                async for text in stream.text_stream:
                    full_text += text
                    await token_callback(text)
            return full_text

        async def _oneshot() -> str:
            response = await client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=2048,
                system=system,
                messages=[{"role": "user", "content": message}],
            )
            return response.content[0].text

        return await call_anthropic_with_retry(_streamed if token_callback else _oneshot)

    # ── shared helpers ────────────────────────────────────────────────────────

    def _context_summary(self, context: dict) -> str:
        """Build a concise context block to inject into agent prompts."""
        parts: list[str] = []

        req = context.get("requirement", "")
        if req:
            parts.append(f"PROJECT REQUIREMENT:\n{req}")

        platform = context.get("platform")
        if platform:
            tech_stack = context.get("tech_stack", "")
            sub_opts = context.get("sub_options") or {}
            backend_lang = context.get("backend_language", "")
            frontend_lang = context.get("frontend_language", "")
            app_id = context.get("app_id", "")
            version_name = context.get("version_name", "")
            lines = [
                f"TARGET PLATFORM: {platform}",
                f"  Tech stack:        {tech_stack}",
                f"  Backend language:  {backend_lang}",
                f"  Frontend language: {frontend_lang}",
            ]
            if app_id:
                lines.append(f"  App ID:            {app_id}")
            if version_name:
                lines.append(f"  Version:           {version_name}")
            if sub_opts:
                so_summary = ", ".join(f"{k}={v}" for k, v in sub_opts.items())
                lines.append(f"  Sub-options:       {so_summary}")
            parts.append("\n".join(lines))

        screens = context.get("screens_context", "")
        if screens:
            parts.append(screens)

        revision = context.get("revision_notes", "")
        if revision:
            parts.append(f"CLIENT REVISION NOTES:\n{revision}")

        ceo = context.get("ceo_output", {})
        if ceo:
            parts.append(f"CEO ANALYSIS:\n{ceo.get('summary', '')}")
            if ceo.get("goals"):
                parts.append("Business Goals: " + " | ".join(ceo["goals"]))

        cto = context.get("cto_output", {})
        if cto:
            parts.append(f"CTO TECHNICAL DIRECTION:\n{cto.get('summary', '')}")
            parts.append(
                f"Tech Stack: {cto.get('frontend_tech', '')} / "
                f"{cto.get('backend_tech', '')} / {cto.get('database', '')}"
            )

        pm = context.get("pm_output", {})
        if pm:
            parts.append(f"PRD SUMMARY:\n{pm.get('summary', '')}")
            features = pm.get("features", [])
            if features:
                lines = [
                    f"- {f.get('name', '')}: {f.get('description', '')}"
                    for f in features[:10]
                ]
                parts.append("Key Features:\n" + "\n".join(lines))

        return "\n\n".join(parts)
