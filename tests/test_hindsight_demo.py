"""Tests for Hindsight retain/recall/reflect persistence and the two-review SQL demo."""

from types import SimpleNamespace
import pytest
from app.schemas.review import FindingOut


class FakeHindsightSDK:
    """In-memory stand-in matching hindsight_client.Hindsight async methods for deterministic CI tests."""

    def __init__(self, store: dict[str, list[dict]]):
        self.store = store

    async def acreate_bank(self, bank_id: str, **_kwargs):
        self.store.setdefault(bank_id, [])
        return SimpleNamespace(bank_id=bank_id)

    async def aretain(self, bank_id: str, content: str, context=None, tags=None, metadata=None, **_kwargs):
        self.store.setdefault(bank_id, []).append(
            {
                "id": f"mem-{len(self.store[bank_id]) + 1}",
                "text": content,
                "context": context,
                "tags": tags or [],
                "metadata": metadata or {},
                "fact_type": "experience",
                "var_date": "2026-12-17T08:00:00Z",
            }
        )
        return SimpleNamespace(success=True)

    async def arecall(self, bank_id: str, query: str, **_kwargs):
        items = self.store.get(bank_id, [])
        q_lower = query.lower()
        matched = []
        for item in items:
            t_lower = item["text"].lower()
            if "sql" in q_lower or "select" in q_lower or "execute" in q_lower:
                if "sql" in t_lower or "parameterized" in t_lower:
                    matched.append(
                        SimpleNamespace(
                            id=item["id"],
                            text=item["text"],
                            type=item["fact_type"],
                            context=item["context"],
                            tags=item["tags"],
                            mentioned_at=item["var_date"],
                            occurred_start=None,
                            scores={"combined": 0.94},
                        )
                    )
        return SimpleNamespace(results=matched)

    async def alist_memories(self, bank_id: str, **_kwargs):
        items = [SimpleNamespace(**m) for m in self.store.get(bank_id, [])]
        return SimpleNamespace(items=items, total=len(items), limit=100, offset=0)

    async def areflect(self, bank_id: str, **_kwargs):
        items = self.store.get(bank_id, [])
        summary = " | ".join(m["text"] for m in items) if items else "No memories yet."
        return SimpleNamespace(text=f"Consolidated patterns: {summary}")

    async def aclose(self):
        return None


def test_two_review_memory_demonstration_and_bank_isolation(client, monkeypatch):
    """Verify Review 1 -> Accept -> Retain in Hindsight -> Review 2 recalls SQL rule -> Comparison works."""
    from contextlib import asynccontextmanager
    from app.services.hindsight_service import hindsight_service
    from app.services import review_service

    shared_hindsight_banks: dict[str, list[dict]] = {}

    monkeypatch.setenv("HINDSIGHT_API_KEY", "test-hindsight-key")
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    from app.config import get_settings
    get_settings.cache_clear()

    @asynccontextmanager
    async def fake_client_ctx():
        yield FakeHindsightSDK(shared_hindsight_banks)

    monkeypatch.setattr(hindsight_service, "_client", fake_client_ctx)

    async def fake_groq(
        code, file_name, description, static_findings, recalled_memories, use_memory=True, proven_solutions=None
    ):
        has_sql_rule = use_memory and any(
            "parameterized" in m.text.lower() or "sql" in m.text.lower()
            for m in recalled_memories
        )
        if "SELECT * FROM users WHERE id = ?" in code:
            return (
                "Code uses parameterized SQL queries cleanly.",
                [],
                "openai/gpt-oss-120b",
            )
        if has_sql_rule:
            return (
                "Code violates the team's established SQL parameterization standard.",
                [
                    FindingOut(
                        title="SQL Injection via String Concatenation (Team Standard Violation)",
                        severity="Critical",
                        category="Security",
                        line_number=2,
                        source="hybrid",
                        explanation=(
                            "The query concatenates order_id directly into a SELECT string, violating "
                            "the team's previously established parameterized SQL standard."
                        ),
                        why_it_matters="Allows attackers to manipulate SQL execution.",
                        suggested_correction='query = "SELECT * FROM orders WHERE id = ?"\nreturn execute(query, (order_id,))',
                        violates_team_rule=True,
                        memory_reference=recalled_memories[0].text,
                    )
                ],
                "openai/gpt-oss-120b",
            )
        return (
            "Potential SQL injection detected via string concatenation.",
            [
                FindingOut(
                    title="Potential SQL Injection",
                    severity="Critical",
                    category="Security",
                    line_number=2,
                    source="hybrid",
                    explanation="Query is built with string concatenation.",
                    why_it_matters="Untrusted input can alter SQL query structure.",
                    suggested_correction='Use parameterized queries, e.g. execute("SELECT * FROM users WHERE id = ?", (user_id,))',
                    violates_team_rule=False,
                    memory_reference=None,
                )
            ],
            "openai/gpt-oss-120b",
        )

    monkeypatch.setattr(review_service, "generate_groq_review", fake_groq)

    # FIRST REVIEW: get_user
    rev1_resp = client.post(
        "/api/review",
        json={
            "file_name": "user_repo.py",
            "code": (
                "def get_user(user_id):\n"
                '    query = "SELECT * FROM users WHERE id = " + user_id\n'
                "    return execute(query)\n"
            ),
        },
    )
    assert rev1_resp.status_code == 200
    rev1 = rev1_resp.json()
    assert rev1["memory_status"] == "connected"
    assert rev1["memory_used"] is False
    assert rev1["findings"][0]["violates_team_rule"] is False

    # Developer accepts parameterized SQL suggestion -> retained in Hindsight
    fb_resp = client.post(
        "/api/feedback",
        json={
            "finding_id": rev1["findings"][0]["id"],
            "decision": "accepted",
            "reason": "Always use parameterized SQL queries; never concatenate strings.",
            "scope": "team_standard",
            "promote_to_standard": True,
        },
    )
    assert fb_resp.status_code == 200
    assert fb_resp.json()["retained_in_hindsight"] is True

    # SECOND REVIEW: get_order (with side-by-side comparison enabled)
    rev2_resp = client.post(
        "/api/review",
        json={
            "file_name": "order_repo.py",
            "compare_without_memory": True,
            "code": (
                "def get_order(order_id):\n"
                '    query = "SELECT * FROM orders WHERE id = " + order_id\n'
                "    return execute(query)\n"
            ),
        },
    )
    assert rev2_resp.status_code == 200
    rev2 = rev2_resp.json()
    assert rev2["memory_status"] == "connected"
    assert rev2["memory_used"] is True
    assert len(rev2["recalled_memories"]) >= 1
    assert rev2["findings"][0]["violates_team_rule"] is True
    assert "parameterized" in (rev2["findings"][0]["memory_reference"] or "").lower()

    # Verify side-by-side comparison shows difference WITHOUT vs WITH memory
    assert rev2["comparison_without_memory"] is not None
    assert rev2["comparison_without_memory"]["findings"][0]["violates_team_rule"] is False

    # Verify Team Memory dashboard & Reflect endpoint
    mem_resp = client.get("/api/memory?reflect=true")
    assert mem_resp.status_code == 200
    mem = mem_resp.json()
    assert mem["hindsight_status"] == "connected"
    assert mem["total_memories"] >= 1
    assert mem["reflection_status"] == "completed"
    assert "parameterized" in mem["reflection_summary"].lower()

    # Verify Bank Isolation for a second team
    other_team_rev = client.post(
        "/api/review",
        json={
            "team_id": "team-beta",
            "file_name": "order_repo.py",
            "code": (
                "def get_order(order_id):\n"
                '    query = "SELECT * FROM orders WHERE id = " + order_id\n'
                "    return execute(query)\n"
            ),
        },
    )
    assert other_team_rev.status_code == 200
    assert other_team_rev.json()["bank_id"] == "codemind-test-bank-team-beta"
    assert other_team_rev.json()["memory_used"] is False

    # Verify proven solution methods were passed into rev2
    assert len(rev2["proven_solutions_used"]) >= 1
    assert rev2["proven_solutions_used"][0]["solution_method"] == "Parameterized SQL Queries"

    # Re-submit fixed user_repo.py -> CodeMind auto-detects solved issue & retains verified fix
    fixed_rev = client.post(
        "/api/review",
        json={
            "file_name": "user_repo.py",
            "code": (
                "def get_user(user_id):\n"
                '    query = "SELECT * FROM users WHERE id = ?"\n'
                "    return execute(query, (user_id,))\n"
            ),
        },
    )
    assert fixed_rev.status_code == 200
    fixed_data = fixed_rev.json()
    assert len(fixed_data["verified_resolutions"]) >= 1
    assert fixed_data["verified_resolutions"][0]["solution_method"] == "Parameterized SQL Queries"
    assert fixed_data["verified_resolutions"][0]["retained_in_hindsight"] is True

    # Verify /api/solutions ranks Parameterized SQL Queries with verified solved count
    sols = client.get("/api/solutions").json()
    assert len(sols) >= 1
    assert sols[0]["solution_method"] == "Parameterized SQL Queries"
    assert sols[0]["times_accepted"] >= 1
    assert sols[0]["times_verified_solved"] >= 1
    assert sols[0]["effectiveness_score"] == 100.0

    # Verify manual POST /api/solutions
    manual_sol = client.post(
        "/api/solutions",
        json={
            "problem_title": "Hardcoded API Token",
            "category": "Security",
            "severity": "Critical",
            "file_name": "config.py",
            "solution_method": "Environment Variable Secret Management",
            "solution_summary": "Load secrets from os.environ instead of string literals.",
            "fixed_code_excerpt": "API_KEY = os.environ['API_KEY']",
        },
    )
    assert manual_sol.status_code == 200
    assert manual_sol.json()["retained_in_hindsight"] is True

    dash = client.get("/api/dashboard").json()
    assert dash["solved_cases_count"] >= 2
    assert dash["verified_fixes_count"] >= 2

    # Simple arithmetic script should NOT recall unrelated SQL/eval/type-hint memories
    simple_rev = client.post(
        "/api/review",
        json={
            "file_name": "user_repo.py",
            "code": "a = 10\nb = 20\nprint(a+b)",
        },
    )
    assert simple_rev.status_code == 200
    simple_data = simple_rev.json()
    assert simple_data["memory_used"] is False
    assert simple_data["recalled_memories"] == []
    assert simple_data["proven_solutions_used"] == []
    assert simple_data["static_tools"]["raw_findings"] == []
