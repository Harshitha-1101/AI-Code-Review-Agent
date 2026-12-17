"""Deterministic code validation, Python AST analysis, and cross-language pattern checks."""

import ast
from pathlib import Path
import re
from app.schemas.review import StaticFindingOut

SQL_KEYWORDS_RE = re.compile(r"\b(SELECT|INSERT|UPDATE|DELETE|DROP|ALTER|UNION)\b", re.IGNORECASE)
SECRET_NAME_RE = re.compile(r"(secret|api_key|apikey|password|passwd|token|private_key)", re.IGNORECASE)

EXTENSION_TO_LANGUAGE: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".java": "java",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".c": "c",
    ".h": "c",
    ".cs": "csharp",
    ".go": "go",
    ".rs": "rust",
    ".php": "php",
    ".rb": "ruby",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".swift": "swift",
    ".sql": "sql",
    ".sh": "bash",
    ".bash": "bash",
    ".html": "html",
    ".htm": "html",
    ".css": "css",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".json": "json",
}

LANGUAGE_ALIASES: dict[str, str] = {
    "py": "python",
    "js": "javascript",
    "node": "javascript",
    "ts": "typescript",
    "c++": "cpp",
    "c#": "csharp",
    "golang": "go",
    "shell": "bash",
    "sh": "bash",
}


class CodeValidationError(ValueError):
    """Raised when submitted code fails size or non-empty validation."""


def resolve_language(language: str | None, file_name: str = "") -> str:
    """Resolve programming language from explicit input or file extension."""
    raw = (language or "").strip().lower()
    if raw and raw != "auto":
        return LANGUAGE_ALIASES.get(raw, raw)
    ext = Path(file_name.strip()).suffix.lower()
    if ext in EXTENSION_TO_LANGUAGE:
        return EXTENSION_TO_LANGUAGE[ext]
    return "python" if not ext else ext.lstrip(".")


def validate_submission(code: str, language: str, max_bytes: int) -> str:
    """Validate non-empty source code within configured byte limits for any language."""
    _ = language  # All programming languages are supported
    stripped = code.strip()
    if not stripped:
        raise CodeValidationError("Submitted source code cannot be empty.")
    encoded_len = len(code.encode("utf-8"))
    if encoded_len > max_bytes:
        raise CodeValidationError(
            f"Submitted code exceeds maximum allowed size ({encoded_len} > {max_bytes} bytes)."
        )
    return code


def _contains_sql_keyword(node: ast.AST) -> bool:
    for child in ast.walk(node):
        if isinstance(child, ast.Constant) and isinstance(child.value, str):
            if SQL_KEYWORDS_RE.search(child.value):
                return True
    return False


def _is_dynamic_sql_expr(node: ast.AST) -> bool:
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        return _contains_sql_keyword(node)
    if isinstance(node, ast.JoinedStr):
        return _contains_sql_keyword(node)
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "format"
    ):
        return _contains_sql_keyword(node)
    return False


def _get_call_name(func: ast.AST) -> str:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        prefix = _get_call_name(func.value)
        return f"{prefix}.{func.attr}" if prefix else func.attr
    return ""


def _max_nesting_depth(node: ast.AST, depth: int = 0) -> int:
    nest_types = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try)
    current = depth + (1 if isinstance(node, nest_types) else 0)
    best = current
    for child in ast.iter_child_nodes(node):
        best = max(best, _max_nesting_depth(child, current))
    return best


def analyze_python_ast(code: str) -> tuple[bool, str, list[StaticFindingOut]]:
    """Parse and inspect Python code via AST without executing it."""
    findings: list[StaticFindingOut] = []
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        line_info = f"line {exc.lineno}" if exc.lineno else "unknown line"
        findings.append(
            StaticFindingOut(
                tool="ast",
                rule_id="ast-syntax-error",
                severity="Critical",
                category="Bugs",
                line_number=exc.lineno,
                message=f"Python SyntaxError at {line_info}: {exc.msg}",
            )
        )
        return False, f"syntax_error ({line_info})", findings

    sql_var_names: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            findings.append(
                StaticFindingOut(
                    tool="ast",
                    rule_id="ast-bare-except",
                    severity="Medium",
                    category="Bugs",
                    line_number=node.lineno,
                    message="Bare 'except:' catches SystemExit/KeyboardInterrupt and hides unexpected bugs. Catch specific exceptions.",
                )
            )

        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            all_defaults = list(node.args.defaults) + [
                d for d in node.args.kw_defaults if d is not None
            ]
            for default in all_defaults:
                if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                    findings.append(
                        StaticFindingOut(
                            tool="ast",
                            rule_id="ast-mutable-default",
                            severity="High",
                            category="Bugs",
                            line_number=node.lineno,
                            message=f"Function '{node.name}' uses a mutable default argument, which is shared across calls.",
                        )
                    )
            depth = _max_nesting_depth(node)
            if depth >= 4:
                findings.append(
                    StaticFindingOut(
                        tool="ast",
                        rule_id="ast-deep-nesting",
                        severity="Medium",
                        category="Code Quality",
                        line_number=node.lineno,
                        message=f"Function '{node.name}' has deep control-flow nesting (depth {depth}). Consider early returns or helper functions.",
                    )
                )

        if isinstance(node, ast.Assign):
            if _is_dynamic_sql_expr(node.value):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        sql_var_names.add(target.id)
                findings.append(
                    StaticFindingOut(
                        tool="ast",
                        rule_id="ast-sql-string-construction",
                        severity="Critical",
                        category="Security",
                        line_number=node.lineno,
                        message="SQL statement appears dynamically constructed via string concatenation/interpolation. Use parameterized queries.",
                    )
                )

            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str) and node.value.value.strip():
                for target in node.targets:
                    if isinstance(target, ast.Name) and SECRET_NAME_RE.search(target.id):
                        val = node.value.value.strip()
                        if not val.startswith("os.environ") and val not in {"", "changeme"}:
                            findings.append(
                                StaticFindingOut(
                                    tool="ast",
                                    rule_id="ast-hardcoded-secret",
                                    severity="Critical",
                                    category="Security",
                                    line_number=node.lineno,
                                    message=f"Potential hardcoded secret assigned to '{target.id}'. Load sensitive credentials from environment variables.",
                                )
                            )

        if isinstance(node, ast.Call):
            call_name = _get_call_name(node.func)
            if call_name in {"eval", "exec"}:
                findings.append(
                    StaticFindingOut(
                        tool="ast",
                        rule_id="ast-dangerous-eval-exec",
                        severity="Critical",
                        category="Security",
                        line_number=node.lineno,
                        message=f"Use of '{call_name}()' can execute arbitrary code if inputs are untrusted.",
                    )
                )
            elif call_name in {"pickle.loads", "pickle.load"}:
                findings.append(
                    StaticFindingOut(
                        tool="ast",
                        rule_id="ast-unsafe-pickle",
                        severity="High",
                        category="Security",
                        line_number=node.lineno,
                        message=f"'{call_name}()' deserializes arbitrary Python objects and is unsafe for untrusted data.",
                    )
                )
            elif call_name.startswith("subprocess."):
                for kw in node.keywords:
                    if (
                        kw.arg == "shell"
                        and isinstance(kw.value, ast.Constant)
                        and kw.value.value is True
                    ):
                        findings.append(
                            StaticFindingOut(
                                tool="ast",
                                rule_id="ast-subprocess-shell-true",
                                severity="High",
                                category="Security",
                                line_number=node.lineno,
                                message="Subprocess call with shell=True risks OS command injection. Use argument lists with shell=False.",
                            )
                        )
            elif call_name == "execute" or call_name.endswith(".execute"):
                if node.args:
                    first_arg = node.args[0]
                    if _is_dynamic_sql_expr(first_arg) or (
                        isinstance(first_arg, ast.Name) and first_arg.id in sql_var_names
                    ):
                        findings.append(
                            StaticFindingOut(
                                tool="ast",
                                rule_id="ast-sql-execute-dynamic",
                                severity="Critical",
                                category="Security",
                                line_number=node.lineno,
                                message="Dynamic SQL query passed to execute() without parameterization (SQL injection risk).",
                            )
                        )

    seen: set[tuple[str, int | None]] = set()
    unique_findings: list[StaticFindingOut] = []
    for item in findings:
        key = (item.rule_id, item.line_number)
        if key not in seen:
            seen.add(key)
            unique_findings.append(item)

    return True, "completed", unique_findings


_GENERIC_SQL_CONCAT_RE = re.compile(
    r"""(["'`][^"'`]*\b(SELECT|INSERT|UPDATE|DELETE|DROP)\b[^"'`]*["'`]\s*(\+|\.concat)|\$\{[^}]+\}[^`]*`|\bsprintf\s*\(\s*["'][^"']*\b(SELECT|INSERT|UPDATE|DELETE)\b)""",
    re.IGNORECASE,
)
_GENERIC_SQL_TEMPLATE_RE = re.compile(
    r"""`[^`]*\b(SELECT|INSERT|UPDATE|DELETE)\b[^`]*\$\{[^}]+\}[^`]*`""",
    re.IGNORECASE,
)
_GENERIC_SECRET_RE = re.compile(
    r"""\b\w*(secret|api_?key|password|passwd|token|private_?key)\w*\s*[:=]\s*["'][^"']{4,}["']""",
    re.IGNORECASE,
)
_GENERIC_EVAL_RE = re.compile(r"""\b(eval|exec|execSync|system)\s*\(|new\s+Function\s*\(|Runtime\.getRuntime\(\)\.exec\s*\(""", re.IGNORECASE)
_GENERIC_XSS_RE = re.compile(r"""(\.innerHTML\s*=|dangerouslySetInnerHTML|document\.write\s*\()""")
_EMPTY_CATCH_RE = re.compile(r"""\bcatch\s*\([^)]*\)\s*\{\s*\}""")


def analyze_universal_patterns(code: str, language: str) -> tuple[bool, str, list[StaticFindingOut]]:
    """Run deterministic cross-language security and bug pattern checks."""
    findings: list[StaticFindingOut] = []
    lines = code.splitlines()

    for idx, line in enumerate(lines, start=1):
        if _GENERIC_SQL_CONCAT_RE.search(line) or _GENERIC_SQL_TEMPLATE_RE.search(line):
            findings.append(
                StaticFindingOut(
                    tool="pattern",
                    rule_id="pattern-sql-concatenation",
                    severity="Critical",
                    category="Security",
                    line_number=idx,
                    message=f"Potential SQL injection in {language}: SQL query appears built via string concatenation or template interpolation. Use parameterized queries.",
                )
            )
        if _GENERIC_SECRET_RE.search(line) and "process.env" not in line and "os.getenv" not in line:
            findings.append(
                StaticFindingOut(
                    tool="pattern",
                    rule_id="pattern-hardcoded-secret",
                    severity="Critical",
                    category="Security",
                    line_number=idx,
                    message="Potential hardcoded secret or credential detected. Load secrets from environment variables or a secret manager.",
                )
            )
        if _GENERIC_EVAL_RE.search(line):
            findings.append(
                StaticFindingOut(
                    tool="pattern",
                    rule_id="pattern-dynamic-execution",
                    severity="Critical",
                    category="Security",
                    line_number=idx,
                    message="Dangerous dynamic code or shell execution detected, which risks arbitrary code/command injection.",
                )
            )
        if _GENERIC_XSS_RE.search(line):
            findings.append(
                StaticFindingOut(
                    tool="pattern",
                    rule_id="pattern-dom-xss",
                    severity="High",
                    category="Security",
                    line_number=idx,
                    message="Unsafe HTML injection sink (innerHTML / dangerouslySetInnerHTML / document.write) risks XSS.",
                )
            )

    if _EMPTY_CATCH_RE.search(code):
        findings.append(
            StaticFindingOut(
                tool="pattern",
                rule_id="pattern-empty-catch",
                severity="Medium",
                category="Bugs",
                line_number=None,
                message="Empty catch block silently swallows errors. Log or handle exceptions explicitly.",
            )
        )

    return True, f"pattern_scan ({language})", findings
