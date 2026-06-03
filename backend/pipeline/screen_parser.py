import base64
import json
import logging
from pathlib import Path
from typing import List, Optional

import anthropic

from agents.base_agent import call_anthropic_with_retry

logger = logging.getLogger(__name__)

_MEDIA_TYPES = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".png": "image/png",  ".gif": "image/gif",
    ".webp": "image/webp",
}


def _encode_image(image_path: str) -> tuple[str, str]:
    path = Path(image_path)
    media_type = _MEDIA_TYPES.get(path.suffix.lower(), "image/jpeg")
    with open(image_path, "rb") as fh:
        data = base64.standard_b64encode(fh.read()).decode("utf-8")
    return data, media_type


class ScreenParser:
    """Original pipeline screen parser (used as fallback context string)."""

    def __init__(self, client: anthropic.AsyncAnthropic) -> None:
        self.client = client

    async def parse_single(self, image_path: str, screen_number: int) -> dict:
        image_data, media_type = _encode_image(image_path)
        prompt = (
            f"This is screen design #{screen_number}.\n\n"
            "Describe: screen name/purpose, UI components, layout, user interactions, "
            "visible text, and how it fits in the app flow. Be specific."
        )
        resp = await call_anthropic_with_retry(lambda: self.client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=2048,
            messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": image_data}},
                {"type": "text", "text": prompt},
            ]}],
        ))
        return {"screen_number": screen_number, "filename": Path(image_path).name, "description": resp.content[0].text}

    async def parse_screens(self, image_paths: List[str]) -> str:
        results = []
        for i, path in enumerate(image_paths, 1):
            try:
                results.append(await self.parse_single(path, i))
            except Exception as exc:
                logger.warning("Failed to parse screen %s: %s", i, exc)
                results.append({"screen_number": i, "filename": Path(path).name, "description": "Could not parse."})
        lines = [f"SCREEN DESIGNS ({len(results)} uploaded):", "=" * 50]
        for r in results:
            lines += [f"\nSCREEN {r['screen_number']} — {r['filename']}", "-" * 40, r["description"]]
        return "\n".join(lines)


class ScreenAnalyser:
    """
    Detailed per-screen analysis with 10-point structured summaries,
    App Understanding document generation, and Mermaid flowchart creation.
    """

    def __init__(self, client: anthropic.AsyncAnthropic) -> None:
        self.client = client

    async def analyse_single_screen(
        self,
        image_path: str,
        screen_name: str,
        screen_number: int,
        total_screens: int,
        user_correction: Optional[str] = None,
    ) -> dict:
        image_data, media_type = _encode_image(image_path)
        correction_note = f"\n\nUser correction: {user_correction}" if user_correction else ""

        prompt = f"""Analyse this UI screen carefully.

Screen {screen_number} of {total_screens}: {screen_name}{correction_note}

Return ONLY a valid JSON object with exactly these 10 keys:
{{
  "screen_type": "e.g. Login, Dashboard, Profile, Settings, etc.",
  "main_purpose": "What this screen does in 1-2 clear sentences",
  "ui_components": ["Every UI element visible: buttons, inputs, cards, lists, modals, etc."],
  "navigation_elements": ["Header, tabs, back buttons, breadcrumbs, bottom nav, etc."],
  "user_actions": ["Every specific action a user can perform on this screen"],
  "data_displayed": ["What information/content the user sees on this screen"],
  "data_collected": ["What input or data the user provides on this screen"],
  "connections": ["Other screens this leads to and via what action — e.g. 'Dashboard via login button'"],
  "visual_style": ["Layout pattern, color scheme, typography, spacing observations"],
  "special_features": ["Animations, loading states, error states, conditional visibility, etc."]
}}"""

        resp = await call_anthropic_with_retry(lambda: self.client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=2048,
            messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": image_data}},
                {"type": "text", "text": prompt},
            ]}],
        ))

        from agents.base_agent import extract_json
        data = extract_json(resp.content[0].text) or {
            "screen_type": screen_name,
            "main_purpose": "Screen analysed",
            "ui_components": [],
            "navigation_elements": [],
            "user_actions": [],
            "data_displayed": [],
            "data_collected": [],
            "connections": [],
            "visual_style": [],
            "special_features": [],
        }
        data["screen_name"] = screen_name
        data["screen_number"] = screen_number
        return data

    async def connect_all_screens(self, confirmed_summaries: list) -> dict:
        n = len(confirmed_summaries)
        summaries_text = "\n\n".join([
            f"SCREEN {s.get('screen_number', i+1)}: {s.get('screen_name', 'Screen')}\n"
            f"  Type: {s.get('screen_type', '')}\n"
            f"  Purpose: {s.get('main_purpose', '')}\n"
            f"  Actions: {', '.join(s.get('user_actions', []))}\n"
            f"  Connections: {', '.join(s.get('connections', []))}\n"
            f"  Components: {', '.join(s.get('ui_components', [])[:5])}"
            for i, s in enumerate(confirmed_summaries)
        ])

        prompt = f"""You are a Manager agent. You have {n} confirmed screen summaries.

{summaries_text}

Produce a COMPLETE APP UNDERSTANDING document.

Return ONLY a valid JSON object:
{{
  "app_overview": {{
    "description": "What this app does in 3 clear sentences",
    "target_users": "Who uses this app",
    "problem_solved": "What problem it solves"
  }},
  "user_journey": [
    {{"step": 1, "screen": "Screen name", "action": "What user does", "result": "What happens next"}}
  ],
  "screen_inventory": [
    {{"number": 1, "name": "Screen name", "purpose": "Purpose", "entry_from": "Where user comes from", "exits_to": ["Where user goes"]}}
  ],
  "component_inventory": {{
    "shared": ["Components used on 2+ screens"],
    "screen_specific": {{"Screen Name": ["component1", "component2"]}},
    "total_estimate": 20
  }},
  "data_inventory": {{
    "user_data": ["Types of user data"],
    "app_data": ["Types of app data"],
    "relationships": ["How data connects"]
  }},
  "api_inventory": [
    {{"category": "Category name", "endpoints": ["METHOD /path — description"]}}
  ],
  "navigation_map": [
    {{"from": "Screen name", "to": "Screen name", "via": "Action description"}}
  ],
  "potential_challenges": ["Specific technical challenge or missing screen identified"],
  "questions": [
    {{"id": "q1", "question": "Specific question about something unclear from the designs"}}
  ],
  "checklist": [
    {{"item": "All {n} screens analysed and confirmed by user", "done": true}},
    {{"item": "User journey mapped end to end", "done": true}},
    {{"item": "UI components inventoried", "done": true}},
    {{"item": "Data structure understood", "done": true}},
    {{"item": "API endpoints identified", "done": true}},
    {{"item": "Navigation paths mapped", "done": true}},
    {{"item": "Challenges documented", "done": true}}
  ]
}}"""

        resp = await call_anthropic_with_retry(lambda: self.client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=8192,
            system=(
                "You are a Manager agent connecting screen designs into a comprehensive app understanding document. "
                "Be specific, thorough, and actionable. Respond with ONLY a JSON object."
            ),
            messages=[{"role": "user", "content": prompt}],
        ))
        if resp.stop_reason == "max_tokens":
            logger.warning(
                "connect_all_screens hit max_tokens (%d output tokens); JSON may be truncated",
                resp.usage.output_tokens,
            )

        from agents.base_agent import extract_json
        return extract_json(resp.content[0].text) or {}

    async def generate_flowchart(
        self, app_understanding: dict, confirmed_summaries: list
    ) -> str:
        screen_list = "\n".join([
            f"  Screen {s.get('screen_number', i+1)}: {s.get('screen_name', 'Screen')} — {s.get('main_purpose', '')}"
            for i, s in enumerate(confirmed_summaries)
        ])
        nav_map = app_understanding.get("navigation_map", [])
        nav_text = "\n".join([
            f"  {n.get('from', '')} → {n.get('to', '')} via: {n.get('via', '')}"
            for n in nav_map
        ]) or "  (derive from screen connections)"

        entry = confirmed_summaries[0].get("screen_name", "Screen 1") if confirmed_summaries else "Entry"
        safe_entry = entry.replace(" ", "_").replace("-", "_")

        prompt = f"""Generate a valid Mermaid.js flowchart for this application.

SCREENS:
{screen_list}

NAVIGATION PATHS:
{nav_text}

Rules:
- Use "flowchart TD" (top-down)
- Node IDs: no spaces, use underscore (e.g. S1_Login)
- Entry point uses stadium shape: {safe_entry}([{entry}])
- Other screens use rectangle: S2_Dashboard[Dashboard]
- Labels on arrows: S1_Login -->|click login| S2_Dashboard
- Keep node labels short (screen name only)

Return ONLY the raw Mermaid code with no explanation, no backticks:"""

        resp = await call_anthropic_with_retry(lambda: self.client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=2048,
            system="You are a technical architect generating precise, valid Mermaid.js flowcharts. Return only the Mermaid code, nothing else.",
            messages=[{"role": "user", "content": prompt}],
        ))

        code = resp.content[0].text.strip()
        # Strip code fences if Claude wrapped the response
        if "```" in code:
            lines = code.split("\n")
            code = "\n".join(l for l in lines if not l.startswith("```"))
        if not code.strip().startswith("flowchart") and not code.strip().startswith("graph"):
            code = "flowchart TD\n" + code
        return code.strip()
