import anthropic
from .base_agent import AgentForgeRole, extract_json


class ProductManagerRole(AgentForgeRole):
    name: str = "Sarah Liu"
    profile: str = "ProductManager"
    goal: str = "Write a comprehensive, developer-ready PRD based on CEO vision and CTO architecture"
    constraints: str = "Be specific, measurable, and leave no ambiguity for developers"
    agent_color: str = "blue"
    agent_display_name: str = "Sarah Liu"

    async def execute(self, context: dict, client: anthropic.AsyncAnthropic, token_callback=None) -> dict:
        ctx = self._context_summary(context)

        prompt = f"""{ctx}

As Product Manager, write a comprehensive Product Requirements Document.

Return ONLY a valid JSON object:
{{
  "features": [
    {{
      "name": "Feature Name",
      "description": "What it does and why it matters",
      "priority": "High|Medium|Low",
      "user_story": "As a [user type], I want to [action] so that [benefit]"
    }}
  ],
  "user_stories": [
    "As a [user type], I want to [action] so that [benefit]"
  ],
  "acceptance_criteria": [
    "Specific, testable criterion"
  ],
  "screen_breakdown": [
    {{
      "screen_name": "Screen or page name",
      "purpose": "What the user does here",
      "key_components": ["Component 1", "Component 2"],
      "route": "/path"
    }}
  ],
  "data_models": [
    {{
      "model_name": "EntityName",
      "fields": ["id: int (PK)", "name: string", "created_at: datetime"],
      "relationships": ["has many X", "belongs to Y"]
    }}
  ],
  "api_endpoints": [
    {{
      "method": "GET|POST|PUT|DELETE",
      "path": "/api/resource",
      "description": "What this endpoint does"
    }}
  ],
  "out_of_scope": ["Explicit exclusion for v1"],
  "summary": "2–3 sentence PRD executive summary"
}}"""

        response_text = await self._call_claude(client, prompt, 6000, token_callback)

        data = extract_json(response_text) or {
            "features": [
                {
                    "name": "Core Application",
                    "description": "Main application functionality",
                    "priority": "High",
                    "user_story": "As a user, I want to use the core features",
                }
            ],
            "user_stories": ["As a user, I want to accomplish my goals efficiently"],
            "acceptance_criteria": ["Application loads successfully", "Core features work as described"],
            "screen_breakdown": [],
            "data_models": [],
            "api_endpoints": [],
            "out_of_scope": [],
            "summary": response_text[:400],
        }
        data["message"] = data.get("summary", "PRD complete.")
        return data
