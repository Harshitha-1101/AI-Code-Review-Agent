"""Hindsight Cloud persistent memory service (retain, recall, reflect, list)."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging
import re
from typing import Any
from hindsight_client import Hindsight
from app.config import get_settings
from app.schemas.review import MemoryItemOut, RecalledMemoryOut, StaticFindingOut

logger = logging.getLogger(__name__)

_SQL_CODE_RE = re.compile(r"\b(select|insert|update|delete|drop|alter|join|where|sql|execute|cursor|query)\b", re.I)
_FUNC_CODE_RE = re.compile(r"(^\s*(async\s+)?def\s+\w+|\bfunction\b|\bfn\s+\w+|\bfunc\s+\w+|=>|\b(public|private|protected)\s+[\w<>\[\]]+\s+\w+\s*\()", re.M)
_EXEC_CODE_RE = re.compile(r"\b(eval|exec|Function)\s*\(", re.I)
_SHELL_CODE_RE = re.compile(r"\b(os\.system|subprocess|child_process|Runtime\.getRuntime|execSync|spawn|shell\s*=\s*True)\b", re.I)
_SECRET_CODE_RE = re.compile(r"(secret|api_key|apikey|password|passwd|token|private_key)", re.I)
_PICKLE_CODE_RE = re.compile(r"\bpickle\.(load|loads)\b", re.I)
_EXCEPT_CODE_RE = re.compile(r"\b(except|catch|try)\b", re.I)


def get_code_construct_flags(code: str, static_findings: list[StaticFindingOut]) -> dict[str, bool]:
    """Extract construct presence flags used to filter relevant memories and proven solutions."""
    combined_static = " ".join(f"{f.rule_id} {f.message}" for f in static_findings)
    haystack = f"{code}\n{combined_static}"
    has_func = bool(_FUNC_CODE_RE.search(code))
    return {
        "sql": bool(_SQL_CODE_RE.search(haystack)),
        "func": has_func,
        "eval": bool(_EXEC_CODE_RE.search(haystack)),
        "shell": bool(_SHELL_CODE_RE.search(haystack)),
        "secret": bool(_SECRET_CODE_RE.search(haystack)),
        "pickle": bool(_PICKLE_CODE_RE.search(haystack)),
        "except": bool(_EXCEPT_CODE_RE.search(haystack)),
        "mutable_default": "mutable-default" in combined_static.lower()
        or (has_func and ("=[]" in code.replace(" ", "") or "={}" in code.replace(" ", ""))),
    }


def matches_code_constructs(text: str, flags: dict[str, bool]) -> bool:
    """Return True if a rule/memory/solution text is relevant to the active code constructs."""
    norm = " ".join(text.lower().split())
    if "blank line" in norm or "final newline" in norm or "newline character" in norm:
        return False
    if any(k in norm for k in ("sql", "parameterized", "string concatenation")) and not flags["sql"]:
        return False
    if any(k in norm for k in ("eval", "exec(")) and not flags["eval"]:
        return False
    if any(k in norm for k in ("os.system", "subprocess", "shell=true", "command injection")) and not flags["shell"]:
        return False
    if "mutable default" in norm and not flags["mutable_default"]:
        return False
    if any(k in norm for k in ("pickle", "deserializ")) and not flags["pickle"]:
        return False
    if any(k in norm for k in ("hardcoded", "secret", "api_key", "password", "environment variable")) and not flags["secret"]:
        return False
    if any(k in norm for k in ("bare except", "catch block", "swallow exception")) and not flags["except"]:
        return False
    if any(k in norm for k in ("type annotation", "type hint", "docstring", "function definition")) and not flags["func"]:
        return False
    return True


def filter_relevant_memories(
    code: str,
    static_findings: list[StaticFindingOut],
    memories: list[RecalledMemoryOut],
    max_items: int = 6,
) -> list[RecalledMemoryOut]:
    """Keep only deduplicated memories whose technical topic actually applies to the submitted code."""
    flags = get_code_construct_flags(code, static_findings)
    filtered: list[RecalledMemoryOut] = []
    seen_texts: set[str] = set()

    for mem in memories:
        text = (mem.text or "").strip()
        if not text:
            continue
        norm = " ".join(text.lower().split())
        if norm in seen_texts:
            continue
        if not matches_code_constructs(text, flags):
            continue
        if mem.score is not None and mem.score < 0.25:
            continue

        seen_texts.add(norm)
        filtered.append(mem)
        if len(filtered) >= max_items:
            break

    return filtered


def _format_error(exc: Exception) -> str:
    body = getattr(exc, "body", None)
    if isinstance(body, str) and "detail" in body:
        try:
            import json as _json
            detail = _json.loads(body).get("detail")
            if detail:
                return f"Hindsight API error: {detail}"
        except Exception:
            pass
    msg = str(exc).strip()
    lowered = msg.lower()
    if "401" in lowered or "403" in lowered or "unauthorized" in lowered or ("invalid" in lowered and "key" in lowered):
        return "Hindsight authentication failed: check HINDSIGHT_API_KEY."
    if "timeout" in lowered or "timed out" in lowered:
        return "Hindsight request timed out."
    if "connect" in lowered or "name or service" in lowered or "nodename" in lowered or "dns" in lowered:
        return "Hindsight service is unreachable from this network."
    return f"Hindsight error: {msg[:240]}" if msg else f"Hindsight error: {type(exc).__name__}"


class HindsightService:
    """Wrapper around the official hindsight-client SDK with strict bank isolation."""

    def __init__(self) -> None:
        self._ensured_banks: set[str] = set()

    @asynccontextmanager
    async def _client(self):
        settings = get_settings()
        client = Hindsight(
            base_url=settings.hindsight_base_url,
            api_key=settings.hindsight_api_key.strip() or None,
            timeout=settings.hindsight_timeout_seconds,
            max_attempts=2,
        )
        try:
            yield client
        finally:
            try:
                await client.aclose()
            except Exception:
                pass

    async def ensure_bank(self, bank_id: str) -> tuple[bool, str | None]:
        """Ensure the isolated team memory bank exists in Hindsight."""
        settings = get_settings()
        if not settings.is_hindsight_configured:
            return False, "HINDSIGHT_API_KEY is not configured."
        if bank_id in self._ensured_banks:
            return True, None
        try:
            async with self._client() as client:
                await client.acreate_bank(
                    bank_id=bank_id,
                    name=f"CodeMind Team ({bank_id})",
                    retain_mission=(
                        "Extract coding standards, security rules, accepted code review fixes, "
                        "rejected suggestions with reasons, and recurring Python anti-patterns."
                    ),
                    reflect_mission=(
                        "Synthesize recurring Python mistakes, established team coding standards, "
                        "and developer review preferences for this team."
                    ),
                )
            self._ensured_banks.add(bank_id)
            return True, None
        except Exception as exc:
            msg = str(exc).lower()
            if "already exists" in msg or "409" in msg:
                self._ensured_banks.add(bank_id)
                return True, None
            err = _format_error(exc)
            logger.warning("Hindsight ensure_bank failed for bank=%s: %s", bank_id, err)
            return False, err

    @staticmethod
    def build_recall_query(
        code: str,
        file_name: str,
        description: str,
        static_findings: list[StaticFindingOut],
        language: str = "python",
    ) -> str:
        """Build a semantic query focused on actual code constructs rather than filename matching."""
        constructs: list[str] = []
        if _SQL_CODE_RE.search(code):
            constructs.append("SQL queries, database operations, parameterization")
        if _FUNC_CODE_RE.search(code):
            constructs.append("function definitions, signatures, type annotations")
        if _EXEC_CODE_RE.search(code):
            constructs.append("eval or exec dynamic code execution")
        if _SHELL_CODE_RE.search(code):
            constructs.append("subprocess or shell command execution")
        if _SECRET_CODE_RE.search(code):
            constructs.append("secrets, credentials, API keys")
        if _EXCEPT_CODE_RE.search(code):
            constructs.append("exception and error handling")

        parts = [f"Team coding standards and past review feedback for {language} code."]
        if constructs:
            parts.append("Code patterns present: " + "; ".join(constructs))
        if description.strip():
            parts.append(f"Context: {description.strip()}")
        if static_findings:
            rules = ", ".join(f"{f.category}:{f.rule_id} ({f.message[:80]})" for f in static_findings[:6])
            parts.append(f"Static findings: {rules}")
        snippet = " ".join(code.split())[:500]
        parts.append(f"Code excerpt: {snippet}")
        return "\n".join(parts)

    async def recall_memories(
        self,
        bank_id: str,
        query: str,
        max_tokens: int = 1024,
    ) -> tuple[str, list[RecalledMemoryOut], str | None]:
        """Recall relevant memories from the team's Hindsight bank."""
        settings = get_settings()
        if not settings.is_hindsight_configured:
            return "unconfigured", [], "HINDSIGHT_API_KEY is not configured. Running without persistent team memory."

        ok, bank_err = await self.ensure_bank(bank_id)
        if not ok:
            return "unavailable", [], bank_err

        try:
            async with self._client() as client:
                response = await client.arecall(
                    bank_id=bank_id,
                    query=query,
                    max_tokens=max_tokens,
                    budget="low",
                )
            items: list[RecalledMemoryOut] = []
            for r in getattr(response, "results", None) or []:
                ts = getattr(r, "mentioned_at", None) or getattr(r, "occurred_start", None)
                scores = getattr(r, "scores", None)
                top_score = None
                if isinstance(scores, dict) and scores:
                    numeric = [float(v) for v in scores.values() if isinstance(v, (int, float))]
                    if numeric:
                        top_score = round(max(numeric), 4)
                items.append(
                    RecalledMemoryOut(
                        id=getattr(r, "id", None),
                        text=getattr(r, "text", ""),
                        type=getattr(r, "type", None),
                        context=getattr(r, "context", None),
                        tags=list(getattr(r, "tags", None) or []),
                        timestamp=str(ts) if ts else None,
                        score=top_score,
                    )
                )
            return "connected", items, None
        except Exception as exc:
            err = _format_error(exc)
            logger.warning("Hindsight recall failed for bank=%s: %s", bank_id, err)
            return "unavailable", [], err

    async def retain_memory(
        self,
        bank_id: str,
        content: str,
        context: str,
        tags: list[str] | None = None,
        metadata: dict[str, str] | None = None,
        document_id: str | None = None,
    ) -> tuple[bool, str | None]:
        """Retain a new coding standard, feedback decision, or pattern into Hindsight."""
        settings = get_settings()
        if not settings.is_hindsight_configured:
            return False, "HINDSIGHT_API_KEY is not configured."

        ok, bank_err = await self.ensure_bank(bank_id)
        if not ok:
            return False, bank_err

        try:
            async with self._client() as client:
                await client.aretain(
                    bank_id=bank_id,
                    content=content,
                    timestamp=datetime.now(timezone.utc),
                    context=context,
                    tags=tags or [],
                    metadata=metadata or {},
                    document_id=document_id,
                    retain_async=False,
                )
            return True, None
        except Exception as exc:
            err = _format_error(exc)
            logger.warning("Hindsight retain failed for bank=%s: %s", bank_id, err)
            return False, err

    async def list_memories(
        self,
        bank_id: str,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[str, list[MemoryItemOut], int, str | None]:
        """List stored memory items from the team's Hindsight bank."""
        settings = get_settings()
        if not settings.is_hindsight_configured:
            return "unconfigured", [], 0, "HINDSIGHT_API_KEY is not configured."

        ok, bank_err = await self.ensure_bank(bank_id)
        if not ok:
            return "unavailable", [], 0, bank_err

        try:
            async with self._client() as client:
                response = await client.alist_memories(
                    bank_id=bank_id,
                    limit=limit,
                    offset=offset,
                )
            raw_items = getattr(response, "items", None) or []
            total = int(getattr(response, "total", len(raw_items)) or 0)
            items: list[MemoryItemOut] = []
            for item in raw_items:
                ts = (
                    getattr(item, "var_date", None)
                    or getattr(item, "mentioned_at", None)
                    or getattr(item, "occurred_start", None)
                    or getattr(item, "updated_at", None)
                )
                meta = getattr(item, "metadata", None)
                items.append(
                    MemoryItemOut(
                        id=getattr(item, "id", None),
                        text=getattr(item, "text", ""),
                        fact_type=getattr(item, "fact_type", None),
                        context=getattr(item, "context", None),
                        tags=list(getattr(item, "tags", None) or []),
                        created_at=str(ts) if ts else None,
                        metadata=dict(meta) if isinstance(meta, dict) else {},
                    )
                )
            return "connected", items, total, None
        except Exception as exc:
            err = _format_error(exc)
            logger.warning("Hindsight list_memories failed for bank=%s: %s", bank_id, err)
            return "unavailable", [], 0, err

    async def reflect_team_patterns(
        self,
        bank_id: str,
        query: str | None = None,
    ) -> tuple[str, str | None, str | None]:
        """Use Hindsight reflect to synthesize team patterns and recurring issues."""
        settings = get_settings()
        if not settings.is_hindsight_configured:
            return "unconfigured", None, "HINDSIGHT_API_KEY is not configured."

        ok, bank_err = await self.ensure_bank(bank_id)
        if not ok:
            return "unavailable", None, bank_err

        prompt = query or (
            "Summarize the engineering team's established coding standards, security rules, "
            "frequently accepted review improvements, rejected suggestions and their reasons, "
            "and any recurring code quality or security mistakes."
        )
        try:
            async with self._client() as client:
                response = await client.areflect(
                    bank_id=bank_id,
                    query=prompt,
                    budget="low",
                )
            text = (getattr(response, "text", None) or "").strip()
            return "completed", text or "No consolidated patterns yet.", None
        except Exception as exc:
            err = _format_error(exc)
            logger.warning("Hindsight reflect failed for bank=%s: %s", bank_id, err)
            return "unavailable", None, err

    async def check_connection(self, bank_id: str) -> dict[str, Any]:
        """Lightweight health check for dashboard/status display."""
        settings = get_settings()
        if not settings.is_hindsight_configured:
            return {"status": "unconfigured", "bank_id": bank_id, "error": "HINDSIGHT_API_KEY not set"}
        ok, err = await self.ensure_bank(bank_id)
        return {
            "status": "connected" if ok else "unavailable",
            "bank_id": bank_id,
            "base_url": settings.hindsight_base_url,
            "error": err,
        }


hindsight_service = HindsightService()
