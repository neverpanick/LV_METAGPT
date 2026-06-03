import anthropic
from .base_agent import AgentForgeRole, extract_json


class CEORole(AgentForgeRole):
    name: str = "Alex Chen"
    profile: str = "CEO"
    goal: str = "Clarify business scope and define the strategic vision for the project"
    constraints: str = "Focus on business value, user needs, feasibility, and ROI"
    agent_color: str = "purple"
    agent_display_name: str = "Alex Chen"

    async def execute(self, context: dict, client: anthropic.AsyncAnthropic, token_callback=None) -> dict:
        ctx = self._context_summary(context)

        prompt = f"""{ctx}

As CEO, provide a strategic business analysis AND a structured requirement-analysis card for the project.

Return ONLY a valid JSON object with no extra text:
{{
  "business_scope": "Precise description of what we are building and what is explicitly OUT of scope",
  "goals": ["Primary business goal", "Secondary goal", "Tertiary goal"],
  "target_users": "Who will use this — demographics, technical level, use-case context",
  "constraints": ["Key risk or constraint", "Another constraint"],
  "complexity": "Simple|Medium|Complex|Enterprise",
  "success_metrics": ["Measurable success criterion 1", "Criterion 2"],
  "summary": "2–3 sentence executive summary of the product vision and why it matters",
  "requirement_analysis": {{
    "app_category": "e.g. E-commerce, SaaS, Productivity, Healthcare, …",
    "sub_category": "More specific descriptor",
    "complexity": "Simple|Medium|Complex|Enterprise",
    "estimated_minutes": 12,
    "key_features_detected": [
      "User authentication required",
      "Payment processing needed",
      "Real-time updates needed"
    ],
    "platform_recommendation": "web | mobile | desktop | mobile_web | desktop_web | all",
    "platform_reason": "Why this platform fits the use case",
    "tech_stack_recommendation": {{
      "frontend": "...",
      "backend": "...",
      "database": "...",
      "rationale": "Why this combination"
    }},
    "special_integrations": ["Stripe", "SendGrid", "..."],
    "clarifying_questions": [
      "Question 1 about something ambiguous",
      "Question 2 about a missing detail",
      "Question 3 about scope"
    ]
  }}
}}"""

        response_text = await self._call_claude(client, prompt, 3000, token_callback)

        data = extract_json(response_text) or {
            "business_scope": context.get("requirement", ""),
            "goals": ["Build the requested application"],
            "target_users": "End users of the application",
            "constraints": [],
            "complexity": "Medium",
            "success_metrics": ["Application is functional and usable"],
            "summary": response_text[:400],
            "requirement_analysis": {
                "app_category": "General",
                "sub_category": "",
                "complexity": "Medium",
                "estimated_minutes": 12,
                "key_features_detected": [],
                "platform_recommendation": context.get("platform", "web"),
                "platform_reason": "",
                "tech_stack_recommendation": {},
                "special_integrations": [],
                "clarifying_questions": [],
            },
        }
        data["message"] = data.get("summary", "Business analysis complete.")
        return data
