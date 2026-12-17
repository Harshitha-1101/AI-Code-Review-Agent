"""API integration tests for validation, error handling, feedback, standards, and dashboard."""

import json
import pytest
from app.schemas.review import FindingOut, RecalledMemoryOut
from app.services.groq_service import GroqServiceError, _extract_json_payload


def test_health_and_empty_dashboard(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.headers.get("x-content-type-options") == "nosniff"
    assert health.headers.get("x-frame-options") == "DENY"
    assert health.json()["groq_configured"] is False
    assert health.json()["hindsight"]["status"] == "unconfigured"

    dash = client.get("/api/dashboard")
    assert dash.status_code == 200
    body = dash.json()
    assert body["total_reviews"] == 0
    assert body["critical_issues"] == 0
    assert body["suggestions_accepted"] == 0


def test_review_missing_groq_key_returns_503_without_fake_review(client):
    resp = client.post(
        "/api/review",
        json={"code": "def f(x):\n    return x\n", "file_name": "ok.py"},
    )
    assert resp.status_code == 503
    assert "GROQ_API_KEY" in resp.json()["detail"]


def test_review_empty_code_returns_422(client):
    resp = client.post(
        "/api/review",
        json={"code": "   ", "file_name": "empty.py"},
    )
    assert resp.status_code == 422


def test_extract_json_payload_handles_malformed_and_think_tags():
    with pytest.raises(GroqServiceError, match="malformed"):
        _extract_json_payload("Not valid JSON at all")

    wrapped = '<think>reasoning...</think>\n```json\n{"summary": "ok", "findings": []}\n```'
    parsed = _extract_json_payload(wrapped)
    assert parsed["summary"] == "ok"
    assert parsed["findings"] == []


def test_missing_validation_feedback_standards_and_recurring_issues(client, monkeypatch):
    from app.services import review_service

    async def fake_groq_review(
        code, file_name, description, static_findings, recalled_memories, use_memory=True, **_kwargs
    ):
        return (
            "Missing input validation and code quality concern detected.",
            [
                FindingOut(
                    title="Missing input validation on user_age",
                    severity="Medium",
                    category="Bugs",
                    line_number=1,
                    source="llm_groq",
                    explanation="register_user does not validate that user_age is a positive integer.",
                    why_it_matters="Negative or non-numeric ages can corrupt downstream state.",
                    suggested_correction="if not isinstance(user_age, int) or user_age < 0:\n    raise ValueError('Invalid age')",
                    violates_team_rule=False,
                    memory_reference=None,
                ),
                FindingOut(
                    title="Consider adding docstring",
                    severity="Low",
                    category="Code Quality",
                    line_number=1,
                    source="llm_groq",
                    explanation="Public function lacks a docstring.",
                    why_it_matters="Improves maintainability.",
                    suggested_correction='"""Register a user."""',
                    violates_team_rule=False,
                    memory_reference=None,
                ),
            ],
            "openai/gpt-oss-120b",
        )

    monkeypatch.setattr(review_service, "generate_groq_review", fake_groq_review)

    # Submit two reviews with the same recurring issue
    r1 = client.post(
        "/api/review",
        json={
            "code": "def register_user(user_age):\n    return {'age': user_age}\n",
            "file_name": "users.py",
        },
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["memory_status"] == "unconfigured"
    assert d1["memory_used"] is False
    assert len(d1["findings"]) == 2

    finding_accept = d1["findings"][0]
    finding_reject = d1["findings"][1]

    # Accept suggestion (Hindsight unconfigured -> retained_in_hindsight must be False, never faked!)
    fb_acc = client.post(
        "/api/feedback",
        json={
            "finding_id": finding_accept["id"],
            "decision": "accepted",
            "reason": "Validate all public inputs at boundary.",
            "scope": "team_standard",
            "promote_to_standard": True,
        },
    )
    assert fb_acc.status_code == 200
    acc_body = fb_acc.json()
    assert acc_body["decision"] == "accepted"
    assert acc_body["retained_in_hindsight"] is False
    assert acc_body["retention_status"] == "failed"
    assert acc_body["standard_created_id"] is not None

    # Reject suggestion with reason
    fb_rej = client.post(
        "/api/feedback",
        json={
            "finding_id": finding_reject["id"],
            "decision": "rejected",
            "reason": "Short internal helpers do not require verbose docstrings.",
            "scope": "developer_preference",
        },
    )
    assert fb_rej.status_code == 200
    assert fb_rej.json()["decision"] == "rejected"

    # Submit second review for recurring issue tracking
    r2 = client.post(
        "/api/review",
        json={
            "code": "def update_user(user_age):\n    return {'age': user_age}\n",
            "file_name": "users_v2.py",
        },
    )
    assert r2.status_code == 200

    # Add manual coding standard
    std_resp = client.post(
        "/api/standards",
        json={
            "title": "Validate API Input Types",
            "rule_text": "All service functions must validate input types and ranges.",
            "category": "Team Standards",
            "severity": "High",
            "scope": "team_standard",
        },
    )
    assert std_resp.status_code == 200
    std_id = std_resp.json()["id"]

    # Check standards list includes 8 inbuilt universal standards + custom/learned, test toggle & delete
    stds = client.get("/api/standards").json()
    inbuilt = [s for s in stds if s["source"] == "inbuilt"]
    custom = [s for s in stds if s["source"] != "inbuilt"]
    assert len(inbuilt) == 8
    assert len(custom) == 2

    # Toggle an inbuilt rule off and back on
    toggled = client.patch(f"/api/standards/{inbuilt[0]['id']}/toggle")
    assert toggled.status_code == 200
    assert toggled.json()["active"] is False

    # Adding same title twice updates rather than creating a duplicate
    dup_resp = client.post(
        "/api/standards",
        json={
            "title": "Validate API Input Types",
            "rule_text": "Updated validation rule text.",
        },
    )
    assert dup_resp.status_code == 200
    assert dup_resp.json()["id"] == std_id

    del_resp = client.delete(f"/api/standards/{std_id}")
    assert del_resp.status_code == 200

    # Dashboard reflects actual SQLite counts
    dash = client.get("/api/dashboard").json()
    assert dash["total_reviews"] == 2
    assert dash["suggestions_accepted"] == 1
    assert dash["suggestions_rejected"] == 1
    assert dash["learned_standards_count"] == 1
    assert any(item["occurrences"] == 2 for item in dash["recurring_issues"])

    # Review history & detail endpoints
    hist = client.get("/api/reviews").json()
    assert len(hist) == 2
    detail = client.get(f"/api/reviews/{d1['id']}").json()
    assert detail["id"] == d1["id"]

    # Non-Python (JavaScript) submission auto-detects language and skips Python-only Pylint
    js_rev = client.post(
        "/api/review",
        json={
            "code": 'const q = "SELECT * FROM items WHERE id = " + id;\n',
            "file_name": "items.js",
            "language": "auto",
        },
    )
    assert js_rev.status_code == 200
    js_data = js_rev.json()
    assert js_data["language"] == "javascript"
    assert js_data["static_tools"]["pylint_status"] == "not_applicable"
    assert any(f["rule_id"] == "pattern-sql-concatenation" for f in js_data["static_tools"]["raw_findings"])


def test_production_spa_serving_when_dist_built(client):
    from app.main import FRONTEND_DIST

    if (FRONTEND_DIST / "index.html").exists():
        root_resp = client.get("/")
        assert root_resp.status_code == 200
        assert "text/html" in root_resp.headers["content-type"]

    missing_api = client.get("/api/does-not-exist")
    assert missing_api.status_code == 404
