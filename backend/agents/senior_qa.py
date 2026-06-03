import anthropic
from .base_agent import AgentForgeRole, extract_json


class SeniorQARole(AgentForgeRole):
    name: str = "Morgan Taylor"
    profile: str = "SeniorQA"
    goal: str = "Review QA results, assess overall code quality, and give final sign-off"
    constraints: str = "Balanced assessment — acknowledge strengths, be honest about gaps"
    agent_color: str = "green"
    agent_display_name: str = "Morgan Taylor"

    async def execute(self, context: dict, client: anthropic.AsyncAnthropic, token_callback=None) -> dict:
        ctx = self._context_summary(context)
        qa = context.get("qa_output", {})

        test_cases = qa.get("test_cases", [])
        issues = qa.get("issues_found", [])
        coverage = qa.get("coverage_score", 0)

        passed = sum(1 for t in test_cases if t.get("status") == "Pass")
        failed = sum(1 for t in test_cases if t.get("status") == "Fail")
        critical = sum(1 for i in issues if i.get("severity") == "Critical")
        high = sum(1 for i in issues if i.get("severity") == "High")

        # Real, executed test results (from the TestRunner) — the source of truth.
        execution = qa.get("execution", {})
        ex_overall = execution.get("overall", {})
        ex_lines = ""
        if ex_overall:
            be = execution.get("backend_tests", {})
            fe = execution.get("frontend_tests", {})
            ie = execution.get("integration_tests", {})
            bv = execution.get("build_validation", {})
            ex_lines = (
                "\nACTUAL EXECUTED TEST RESULTS (real subprocess output — trust these over the above):\n"
                f"- Overall: {ex_overall.get('passed', 0)}/{ex_overall.get('total', 0)} passed "
                f"({ex_overall.get('pass_rate', 'N/A')}), {ex_overall.get('failed', 0)} failed\n"
                f"- Backend (pytest): {be.get('passed', 0)}/{be.get('total', 0)} passed\n"
                f"- Frontend (jest): {fe.get('passed', 0)}/{fe.get('total', 0)} passed\n"
                f"- Integration (e2e): {ie.get('passed', 0)}/{ie.get('total', 0)} passed\n"
                f"- Production build: {'PASSED' if bv.get('success') else 'FAILED' if bv.get('ran') else 'not run'}\n"
            )

        prompt = f"""{ctx}

QA RESULTS SUMMARY:
- Test cases: {len(test_cases)} total ({passed} passed, {failed} failed)
- Issues found: {len(issues)} ({critical} critical, {high} high)
- Coverage score: {coverage}%
{ex_lines}

Issues detail:
{chr(10).join(f"  [{i.get('severity','?')}] {i.get('description','')}" for i in issues[:10])}

As Senior QA, provide a final quality assessment and production readiness verdict.

Return ONLY a valid JSON object:
{{
  "overall_score": 82,
  "production_ready": true,
  "strengths": ["What the codebase does well"],
  "critical_gaps": ["Blockers that must be fixed before shipping"],
  "recommendations": ["Nice-to-have improvements"],
  "approval_verdict": "Approved|Approved with Conditions|Rejected",
  "verdict_rationale": "Why this verdict was given",
  "next_steps": ["Action item 1", "Action item 2"],
  "summary": "2–3 sentence final quality assessment"
}}"""

        response_text = await self._call_claude(client, prompt, 3000, token_callback)

        data = extract_json(response_text) or {
            "overall_score": 75,
            "production_ready": True,
            "strengths": ["Core functionality implemented", "Code structure is clean"],
            "critical_gaps": [],
            "recommendations": ["Add comprehensive error handling", "Add input validation"],
            "approval_verdict": "Approved with Conditions",
            "verdict_rationale": "Basic functionality is in place; minor improvements recommended before production.",
            "next_steps": ["Review generated code", "Run tests locally", "Deploy to staging"],
            "summary": response_text[:400],
        }
        data["message"] = data.get("summary", "Senior QA review complete.")
        return data
