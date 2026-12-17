"""Semgrep Community Edition security analysis runner."""

import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from app.schemas.review import SeverityLevel, StaticFindingOut

RULES_FILE = Path(__file__).resolve().parent.parent.parent / "semgrep_rules" / "python_security.yaml"
_HOST_SKIP_REASON: str | None = None


def _resolve_semgrep_binary() -> str | None:
    venv_scripts = Path(sys.executable).resolve().parent
    candidates = [
        venv_scripts / "semgrep.exe",
        venv_scripts / "semgrep",
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return shutil.which("semgrep")


def _map_semgrep_severity(sev: str) -> SeverityLevel:
    upper = sev.upper()
    if upper == "ERROR":
        return "Critical"
    if upper == "WARNING":
        return "High"
    if upper == "INFO":
        return "Medium"
    return "Low"


def _run_semgrep_sync(
    code: str, timeout_seconds: float, file_name: str = "submission.py"
) -> tuple[str, str | None, list[StaticFindingOut]]:
    global _HOST_SKIP_REASON
    if _HOST_SKIP_REASON:
        return "skipped", _HOST_SKIP_REASON, []
    semgrep_bin = _resolve_semgrep_binary()
    if not semgrep_bin:
        _HOST_SKIP_REASON = "Semgrep CLI is not installed in the backend environment."
        return "unavailable", _HOST_SKIP_REASON, []
    if not RULES_FILE.exists():
        return "skipped", f"Semgrep rules file not found at {RULES_FILE.name}.", []

    safe_ext = Path(file_name).suffix or ".py"
    with tempfile.TemporaryDirectory(prefix="codemind_semgrep_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        code_file = tmp_path / f"submission{safe_ext}"
        code_file.write_text(code, encoding="utf-8")

        home_dir = tmp_path / "semgrep_home"
        home_dir.mkdir(parents=True, exist_ok=True)

        env = os.environ.copy()
        env["HOME"] = str(home_dir)
        env["USERPROFILE"] = str(home_dir)
        env["SEMGREP_USER_LOG_FILE"] = str(home_dir / "semgrep.log")
        env["SEMGREP_SETTINGS_FILE"] = str(home_dir / "settings.yml")
        env["SEMGREP_VERSION_CACHE_PATH"] = str(home_dir / "version_cache")
        env["SEMGREP_ENABLE_VERSION_CHECK"] = "0"
        env["SEMGREP_SEND_METRICS"] = "off"

        cmd = [
            semgrep_bin,
            "scan",
            "--config",
            str(RULES_FILE),
            "--json",
            "--no-git-ignore",
            "--disable-version-check",
            "--metrics=off",
            "--quiet",
            str(code_file),
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=min(timeout_seconds, 10.0),
                env=env,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return "skipped", f"Semgrep timed out after {min(timeout_seconds, 10.0)}s.", []
        except OSError as exc:
            _HOST_SKIP_REASON = f"Semgrep could not execute on this host: {exc}"
            return "unavailable", _HOST_SKIP_REASON, []

        stdout = (proc.stdout or "").strip()
        stderr = (proc.stderr or "").strip()

        if not stdout:
            reason = stderr.splitlines()[-1] if stderr else f"Semgrep exited with code {proc.returncode}"
            if "rpc subprocess failed" in stderr.lower() or "semgrep-core exited" in stderr.lower():
                _HOST_SKIP_REASON = f"Semgrep Community Edition unavailable on this host: {reason[:200]}"
                return "skipped", _HOST_SKIP_REASON, []
            return "skipped", f"Semgrep Community Edition unavailable/skipped on host: {reason[:240]}", []

        try:
            payload = json.loads(stdout)
        except json.JSONDecodeError:
            reason = stderr.splitlines()[-1] if stderr else stdout[:200]
            if "rpc subprocess failed" in stderr.lower() or "semgrep-core exited" in stderr.lower() or "<error: missing output>" in stdout.lower():
                _HOST_SKIP_REASON = f"Semgrep Community Edition unavailable on this host: {reason[:200]}"
                return "skipped", _HOST_SKIP_REASON, []
            return "skipped", f"Semgrep Community Edition skipped on host: {reason[:240]}", []

        results = payload.get("results", [])
        findings: list[StaticFindingOut] = []
        for item in results:
            extra = item.get("extra", {})
            start = item.get("start", {})
            findings.append(
                StaticFindingOut(
                    tool="semgrep",
                    rule_id=str(item.get("check_id", "semgrep-rule")),
                    severity=_map_semgrep_severity(str(extra.get("severity", "WARNING"))),
                    category="Security",
                    line_number=start.get("line"),
                    message=str(extra.get("message", "Semgrep security pattern matched.")),
                )
            )
        return "completed", None, findings


async def run_semgrep_analysis(
    code: str, timeout_seconds: float = 25.0, file_name: str = "submission.py"
) -> tuple[str, str | None, list[StaticFindingOut]]:
    """Run Semgrep CE asynchronously in a worker thread."""
    return await asyncio.to_thread(_run_semgrep_sync, code, timeout_seconds, file_name)
