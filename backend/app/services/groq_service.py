"""Groq LLM code review service with structured JSON output and error handling."""

import json
import logging
import re
from typing import Any
from groq import APIConnectionError, APIError, APITimeoutError, AsyncGroq, AuthenticationError, RateLimitError
from app.config import get_settings
from app.schemas.review import (
    CategoryName,
    FindingOut,
    RecalledMemoryOut,
    SeverityLevel,
    SolvedSolutionOut,
    StaticFindingOut,
)

logger = logging.getLogger(__name__)

VALID_SEVERITIES: set[str] = {"Critical", "High", "Medium", "Low", "Informational"}
VALID_CATEGORIES: set[str] = {"Security", "Bugs", "Performance", "Code Quality", "Team Standards"}

THINK_TAG_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


class GroqServiceError(RuntimeError):
    """Raised when Groq LLM review cannot be completed."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


def _extract_json_payload(raw_text: str) -> dict[str, Any]:
    cleaned = THINK_TAG_RE.sub("", raw_text).strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    fence_match = FENCE_RE.search(cleaned)
    if fence_match:
        try:
            parsed = json.loads(fence_match.group(1).strip())
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(cleaned[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    raise GroqServiceError("Groq returned a malformed non-JSON review response.", status_code=502)


def _normalize_severity(val: Any) -> SeverityLevel:
    text = str(val or "Medium").strip().title()
    if text == "Info":
        return "Informational"
    if text in VALID_SEVERITIES:
        return text  # type: ignore[return-value]
    return "Medium"


def _normalize_category(val: Any) -> CategoryName:
    raw = str(val or "Code Quality").strip()
    mapping = {
        "security": "Security",
        "bug": "Bugs",
        "bugs": "Bugs",
        "logic": "Bugs",
        "syntax": "Bugs",
        "error handling": "Bugs",
        "performance": "Performance",
        "code quality": "Code Quality",
        "quality": "Code Quality",
        "naming": "Code Quality",
        "team standards": "Team Standards",
        "team standard": "Team Standards",
        "standards": "Team Standards",
    }
    if raw in VALID_CATEGORIES:
        return raw  # type: ignore[return-value]
    return mapping.get(raw.lower(), "Code Quality")  # type: ignore[return-value]


def _build_prompts(
    code: str,
    file_name: str,
    description: str,
    static_findings: list[StaticFindingOut],
    recalled_memories: list[RecalledMemoryOut],
    use_memory: bool,
    proven_solutions: list[SolvedSolutionOut] | None = None,
    language: str = "python",
    active_standards: list[str] | None = None,
) -> tuple[str, str]:
    lang_label = (language or "python").strip()
    system_prompt = (
        f"You are CodeMind, a senior software and security code review engineer reviewing {lang_label} code.\n"
        "Analyze the submitted source code and deterministic static-analysis results.\n"
        "STRICT RULES:\n"
        "1. Never invent vulnerabilities or bugs that are not evidenced in the submitted code.\n"
        "2. Distinguish confirmed static-analysis findings (source='hybrid' or 'static_ast'/'static_pattern'/'static_pylint'/'static_semgrep') "
        "from LLM-identified concerns (source='llm_groq').\n"
        "3. Do NOT claim the code is completely secure simply because no issues were detected.\n"
        "4. Focus ONLY on genuine bugs, security vulnerabilities, logic errors, performance issues, error-handling gaps, "
        "and directly applicable team standards. Do NOT pad the review with trivial cosmetic nitpicks (such as missing "
        "trailing newlines at EOF, whitespace, or short variable names like 'a' and 'b' in simple scripts). If the code "
        "is clean and has no meaningful issues, return an empty findings array [] and a concise summary.\n"
        "5. If recalled team memories/standards or proven past solution methods are provided, check if the code actually "
        "violates or relates to them. Only set violates_team_rule=true when the recalled rule genuinely applies to the code.\n"
        "6. Prioritize recommending the proven best solution method (highest effectiveness score / accepted & verified solved count) "
        "when multiple ways exist to fix an issue, and explicitly note why that method is preferred.\n"
        "7. If a recalled memory or track record indicates the team previously REJECTED a specific method/suggestion for a valid contextual reason "
        "that applies here, respect that team preference and do not blindly repeat the rejected advice.\n"
        "8. Respond ONLY with a valid JSON object matching this schema:\n"
        "{\n"
        '  "summary": "Concise 2-3 sentence executive summary of the review.",\n'
        '  "findings": [\n'
        "    {\n"
        '      "title": "Short finding title",\n'
        '      "severity": "Critical|High|Medium|Low|Informational",\n'
        '      "category": "Security|Bugs|Performance|Code Quality|Team Standards",\n'
        '      "line_number": 1,\n'
        '      "end_line_number": null,\n'
        '      "source": "hybrid|llm_groq|static_ast|static_pattern|static_pylint|static_semgrep",\n'
        '      "explanation": "Clear explanation of what is wrong in the code.",\n'
        '      "why_it_matters": "Concrete risk or engineering impact.",\n'
        f'      "suggested_correction": "Actionable {lang_label} fix or code snippet.",\n'
        '      "violates_team_rule": false,\n'
        '      "memory_reference": null\n'
        "    }\n"
        "  ]\n"
        "}"
    )

    numbered_code = "\n".join(f"{idx:4d} | {line}" for idx, line in enumerate(code.splitlines(), start=1))

    static_block = (
        "\n".join(
            f"- [{f.tool.upper()}] ({f.severity} / {f.category}) line {f.line_number or '?'}: {f.rule_id} -> {f.message}"
            for f in static_findings
        )
        if static_findings
        else "None detected by deterministic static analyzers."
    )

    if use_memory and recalled_memories:
        memory_block = "\n".join(
            f"- Memory {idx} [{m.type or 'fact'} | tags={','.join(m.tags) or 'none'}]: {m.text}"
            for idx, m in enumerate(recalled_memories, start=1)
        )
    elif use_memory:
        memory_block = "No prior matching team memories were recalled from Hindsight for this code."
    else:
        memory_block = "MEMORY DISABLED (Baseline comparison mode — review using general knowledge only)."

    if use_memory and proven_solutions:
        solutions_block = "\n".join(
            f"- [{s.category}] Problem: {s.problem_title} -> Best Method: '{s.solution_method}' "
            f"(Score: {s.effectiveness_score}%, Accepted: {s.times_accepted}x, Verified Solved: {s.times_verified_solved}x, Rejected: {s.times_rejected}x) | "
            f"Summary: {s.solution_summary[:260]}"
            for s in proven_solutions
        )
    elif use_memory:
        solutions_block = "No previously solved solution methods recorded yet."
    else:
        solutions_block = "DISABLED (Baseline comparison mode)."

    standards_block = (
        "\n".join(f"- {s}" for s in active_standards)
        if (use_memory and active_standards)
        else "None applicable beyond general engineering hygiene."
    )

    user_prompt = (
        f"File: {file_name}\n"
        f"Language: {lang_label}\n"
        f"Developer Description/Context: {description.strip() or 'None provided'}\n\n"
        f"--- {lang_label.upper()} SOURCE CODE (with line numbers) ---\n{numbered_code}\n\n"
        f"--- DETERMINISTIC STATIC / PATTERN ANALYSIS ---\n{static_block}\n\n"
        f"--- TEAM MEMORY FROM HINDSIGHT ---\n{memory_block}\n\n"
        f"--- ACTIVE UNIVERSAL & TEAM STANDARDS ---\n{standards_block}\n\n"
        f"--- PROVEN BEST SOLUTION METHODS (Learned Track Record) ---\n{solutions_block}\n\n"
        "Return the structured JSON code review now."
    )
    return system_prompt, user_prompt


async def generate_groq_review(
    code: str,
    file_name: str,
    description: str,
    static_findings: list[StaticFindingOut],
    recalled_memories: list[RecalledMemoryOut],
    use_memory: bool = True,
    proven_solutions: list[SolvedSolutionOut] | None = None,
    language: str = "python",
    active_standards: list[str] | None = None,
) -> tuple[str, list[FindingOut], str]:
    """Call Groq chat completions to generate a structured review report."""
    settings = get_settings()
    if not settings.is_groq_configured:
        raise GroqServiceError(
            "GROQ_API_KEY is missing or placeholder. Add your Groq API key to .env to enable AI code reviews.",
            status_code=503,
        )

    system_prompt, user_prompt = _build_prompts(
        code=code,
        file_name=file_name,
        description=description,
        static_findings=static_findings,
        recalled_memories=recalled_memories,
        use_memory=use_memory,
        proven_solutions=proven_solutions,
        language=language,
        active_standards=active_standards,
    )

    client = AsyncGroq(
        api_key=settings.groq_api_key.strip(),
        timeout=settings.groq_timeout_seconds,
        max_retries=1,
    )

    models_to_try = [settings.groq_model]
    if settings.groq_fallback_model and settings.groq_fallback_model != settings.groq_model:
        models_to_try.append(settings.groq_fallback_model)

    last_error: Exception | None = None
    used_model = settings.groq_model
    raw_content = ""

    try:
        for model_name in models_to_try:
            used_model = model_name
            try:
                try:
                    completion = await client.chat.completions.create(
                        model=model_name,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        temperature=0.15,
                        max_tokens=3000,
                        response_format={"type": "json_object"},
                    )
                except APIError as fmt_err:
                    # Some models/endpoints may reject response_format; retry once without it
                    if "response_format" in str(fmt_err).lower():
                        completion = await client.chat.completions.create(
                            model=model_name,
                            messages=[
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": user_prompt},
                            ],
                            temperature=0.15,
                            max_tokens=3000,
                        )
                    else:
                        raise

                raw_content = (completion.choices[0].message.content or "").strip()
                if raw_content:
                    break
            except AuthenticationError as exc:
                raise GroqServiceError(
                    "Groq authentication failed: check GROQ_API_KEY.",
                    status_code=401,
                ) from exc
            except RateLimitError as exc:
                last_error = exc
                logger.warning("Groq rate limit hit on model %s; trying fallback if available.", model_name)
                continue
            except APITimeoutError as exc:
                last_error = exc
                raise GroqServiceError("Groq API request timed out.", status_code=504) from exc
            except APIConnectionError as exc:
                last_error = exc
                raise GroqServiceError("Unable to reach Groq API service.", status_code=503) from exc
            except APIError as exc:
                last_error = exc
                if "model" in str(exc).lower() and model_name != models_to_try[-1]:
                    continue
                raise GroqServiceError(f"Groq API error: {str(exc)[:220]}", status_code=502) from exc
    finally:
        await client.close()

    if not raw_content:
        if isinstance(last_error, RateLimitError):
            raise GroqServiceError("Groq API rate limit exceeded. Please retry shortly.", status_code=429)
        raise GroqServiceError("Groq returned an empty response.", status_code=502)

    payload = _extract_json_payload(raw_content)
    summary = str(payload.get("summary") or "Code review completed.").strip()
    raw_findings = payload.get("findings") or []
    if not isinstance(raw_findings, list):
        raise GroqServiceError("Groq returned invalid 'findings' structure.", status_code=502)

    parsed_findings: list[FindingOut] = []
    for item in raw_findings:
        if not isinstance(item, dict):
            continue
        line_no = item.get("line_number")
        end_line_no = item.get("end_line_number")
        parsed_findings.append(
            FindingOut(
                title=str(item.get("title") or "Code Finding")[:250],
                severity=_normalize_severity(item.get("severity")),
                category=_normalize_category(item.get("category")),
                line_number=int(line_no) if isinstance(line_no, (int, float)) else None,
                end_line_number=int(end_line_no) if isinstance(end_line_no, (int, float)) else None,
                source=str(item.get("source") or "llm_groq")[:64],
                explanation=str(item.get("explanation") or "No explanation provided."),
                why_it_matters=str(item.get("why_it_matters") or ""),
                suggested_correction=str(item.get("suggested_correction") or ""),
                violates_team_rule=bool(item.get("violates_team_rule", False)) if use_memory else False,
                memory_reference=(
                    str(item["memory_reference"])
                    if use_memory and item.get("memory_reference")
                    else None
                ),
            )
        )

    return summary, parsed_findings, used_model
