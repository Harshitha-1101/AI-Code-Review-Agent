"""Unit tests for deterministic Python AST, Pylint, Semgrep, and input validation."""

import pytest
from app.services.code_analysis import (
    CodeValidationError,
    analyze_python_ast,
    analyze_universal_patterns,
    resolve_language,
    validate_submission,
)
from app.services.pylint_service import run_pylint_analysis
from app.services.semgrep_service import run_semgrep_analysis


def test_validate_submission_and_language_resolution():
    with pytest.raises(CodeValidationError, match="empty"):
        validate_submission("   \n  ", "python", 10000)

    assert validate_submission("console.log(1);", "javascript", 10000) == "console.log(1);"
    assert resolve_language("auto", "controller.js") == "javascript"
    assert resolve_language("auto", "Service.java") == "java"
    assert resolve_language("auto", "orders.go") == "go"

    with pytest.raises(CodeValidationError, match="exceeds"):
        validate_submission("x = 1\n" * 500, "python", 100)


def test_universal_patterns_for_javascript_and_java():
    js_code = '''const q = "SELECT * FROM users WHERE id = " + req.params.id;
const fn = eval(req.query.f);
'''
    valid, status, findings = analyze_universal_patterns(js_code, "javascript")
    assert valid is True
    assert "javascript" in status
    rule_ids = {f.rule_id for f in findings}
    assert "pattern-sql-concatenation" in rule_ids
    assert "pattern-dynamic-execution" in rule_ids

    java_code = '''public class Auth {
    private static final String API_SECRET = "sk_live_secret_999";
    public void run() {
        try { doWork(); } catch (Exception e) {}
    }
}'''
    _v, _s, java_findings = analyze_universal_patterns(java_code, "java")
    java_rules = {f.rule_id for f in java_findings}
    assert "pattern-hardcoded-secret" in java_rules
    assert "pattern-empty-catch" in java_rules

    # Normal JS template literal without SQL should not false-positive as SQL injection
    clean_js = "const url = `/api/reviews/${reviewId}`;\n"
    _v2, _s2, clean_findings = analyze_universal_patterns(clean_js, "javascript")
    assert clean_findings == []


def test_ast_valid_python_code():
    code = '''def add(a: int, b: int) -> int:
    """Return sum of two integers."""
    return a + b
'''
    valid, status, findings = analyze_python_ast(code)
    assert valid is True
    assert status == "completed"
    assert findings == []


def test_ast_invalid_python_syntax():
    code = "def broken(x)\n    return x\n"
    valid, status, findings = analyze_python_ast(code)
    assert valid is False
    assert "syntax_error" in status
    assert len(findings) == 1
    assert findings[0].rule_id == "ast-syntax-error"
    assert findings[0].severity == "Critical"


def test_ast_sql_injection_pattern():
    code = '''def get_user(user_id):
    query = "SELECT * FROM users WHERE id = " + user_id
    return execute(query)
'''
    valid, _status, findings = analyze_python_ast(code)
    assert valid is True
    rule_ids = {f.rule_id for f in findings}
    assert "ast-sql-string-construction" in rule_ids
    assert "ast-sql-execute-dynamic" in rule_ids


def test_ast_hardcoded_secret_and_eval():
    code = '''API_SECRET_KEY = "sk_live_secret_123"

def run_expr(expr):
    return eval(expr)
'''
    valid, _status, findings = analyze_python_ast(code)
    assert valid is True
    rule_ids = {f.rule_id for f in findings}
    assert "ast-hardcoded-secret" in rule_ids
    assert "ast-dangerous-eval-exec" in rule_ids


@pytest.mark.asyncio
async def test_pylint_runs_on_python_snippet():
    code = '''def get_user(user_id):
    unused_var = 42
    query = "SELECT * FROM users WHERE id = " + user_id
    return execute(query)
'''
    status, score, skipped_reason, findings = await run_pylint_analysis(code, timeout_seconds=15.0)
    assert status == "completed"
    assert skipped_reason is None
    assert score is not None
    assert any(f.tool == "pylint" for f in findings)


@pytest.mark.asyncio
async def test_semgrep_returns_completed_or_graceful_skip():
    code = '''def get_user(user_id):
    query = "SELECT * FROM users WHERE id = " + user_id
    return execute(query)
'''
    status, reason, findings = await run_semgrep_analysis(code, timeout_seconds=15.0)
    assert status in {"completed", "skipped", "unavailable"}
    if status != "completed":
        assert reason
    else:
        assert isinstance(findings, list)
