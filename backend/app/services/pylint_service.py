"""Pylint static quality analysis runner."""

import asyncio
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from app.schemas.review import CategoryName, SeverityLevel, StaticFindingOut

SCORE_RE = re.compile(r"rated at ([\-0-9.]+)/10")


def _map_pylint_severity(msg_type: str) -> SeverityLevel:
    lowered = msg_type.lower()
    if lowered in {"fatal", "error"}:
        return "High"
    if lowered == "warning":
        return "Medium"
    if lowered in {"refactor", "convention"}:
        return "Low"
    return "Informational"


def _map_pylint_category(symbol: str, msg_type: str) -> CategoryName:
    lowered_symbol = symbol.lower()
    if any(k in lowered_symbol for k in ("unused", "redefined", "undefined", "exception", "syntax")):
        return "Bugs" if msg_type.lower() in {"error", "fatal", "warning"} else "Code Quality"
    return "Code Quality"


def _run_pylint_sync(code: str, timeout_seconds: float) -> tuple[str, float | None, str | None, list[StaticFindingOut]]:
    with tempfile.TemporaryDirectory(prefix="codemind_pylint_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        code_file = tmp_path / "submission.py"
        code_file.write_text(code, encoding="utf-8")

        env = os.environ.copy()
        env["PYLINTHOME"] = str(tmp_path / "pylint_cache")

        cmd = [
            sys.executable,
            "-m",
            "pylint",
            "--output-format=json2",
            "--disable=missing-module-docstring,missing-function-docstring,missing-class-docstring,missing-final-newline,trailing-whitespace,trailing-newlines,line-too-long,invalid-name,too-few-public-methods",
            str(code_file),
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                env=env,
                check=False,
            )
        except FileNotFoundError:
            return "unavailable", None, "Pylint executable not found in environment.", []
        except subprocess.TimeoutExpired:
            return "skipped", None, f"Pylint timed out after {timeout_seconds}s.", []
        except OSError as exc:
            return "skipped", None, f"Pylint execution error: {exc}", []

        stdout = (proc.stdout or "").strip()
        stderr = (proc.stderr or "").strip()

        if not stdout and proc.returncode != 0 and stderr:
            return "skipped", None, f"Pylint failed to parse or run: {stderr[:300]}", []

        findings: list[StaticFindingOut] = []
        score: float | None = None

        if stdout:
            try:
                payload = json.loads(stdout)
                if isinstance(payload, dict):
                    messages = payload.get("messages", [])
                    stats = payload.get("statistics", {})
                    raw_score = stats.get("score")
                    if isinstance(raw_score, (int, float)):
                        score = round(float(raw_score), 2)
                elif isinstance(payload, list):
                    messages = payload
                else:
                    messages = []

                for msg in messages:
                    symbol = str(msg.get("symbol") or msg.get("messageId") or "pylint")
                    msg_type = str(msg.get("type") or "convention")
                    findings.append(
                        StaticFindingOut(
                            tool="pylint",
                            rule_id=symbol,
                            severity=_map_pylint_severity(msg_type),
                            category=_map_pylint_category(symbol, msg_type),
                            line_number=msg.get("line"),
                            message=f"[{msg.get('messageId', '')}] {msg.get('message', '')}".strip(),
                        )
                    )
            except json.JSONDecodeError:
                match = SCORE_RE.search(stdout)
                if match:
                    score = float(match.group(1))
                return "skipped", score, "Pylint returned non-JSON output.", []

        return "completed", score, None, findings


async def run_pylint_analysis(
    code: str, timeout_seconds: float = 20.0
) -> tuple[str, float | None, str | None, list[StaticFindingOut]]:
    """Run Pylint asynchronously in a worker thread."""
    return await asyncio.to_thread(_run_pylint_sync, code, timeout_seconds)
