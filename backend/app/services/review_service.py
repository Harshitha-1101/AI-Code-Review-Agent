"""Core orchestration service for CodeMind reviews, feedback learning, and memory insights."""

import asyncio
from collections import defaultdict
import hashlib
import json
import re
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload
from app.config import get_settings
from app.models.db_models import (
    CodingStandard,
    FeedbackLog,
    Finding,
    Review,
    SolvedSolution,
    TeamProfile,
)
from app.schemas.review import (
    ComparisonBaselineOut,
    DashboardOut,
    FeedbackHistoryItemOut,
    FeedbackRequest,
    FeedbackResponse,
    FindingOut,
    MemoryOverviewOut,
    MemoryRuleRequest,
    RecalledMemoryOut,
    RecurringIssueOut,
    ReviewOut,
    ReviewRequest,
    ReviewSummaryOut,
    SolvedSolutionCreateRequest,
    SolvedSolutionOut,
    StandardCreateRequest,
    StandardOut,
    StaticFindingOut,
    StaticToolsSummary,
    VerifiedResolutionOut,
)
from app.services.code_analysis import (
    analyze_python_ast,
    analyze_universal_patterns,
    resolve_language,
    validate_submission,
)
from app.services.groq_service import generate_groq_review
from app.services.hindsight_service import (
    filter_relevant_memories,
    get_code_construct_flags,
    hindsight_service,
    matches_code_constructs,
)
from app.services.pylint_service import run_pylint_analysis
from app.services.semgrep_service import run_semgrep_analysis

TEAM_SLUG_RE = re.compile(r"[^a-zA-Z0-9_-]+")


INBUILT_STANDARDS: list[dict[str, str]] = [
    {
        "title": "Use Parameterized Queries (No SQL Concatenation)",
        "rule_text": "Always use parameterized queries or prepared statements for database access. Never construct SQL queries by concatenating or interpolating user input.",
        "category": "Security",
        "severity": "Critical",
    },
    {
        "title": "No Hardcoded Secrets or Credentials",
        "rule_text": "Never hardcode API keys, passwords, tokens, or private keys in source code. Load credentials from environment variables or a secret manager.",
        "category": "Security",
        "severity": "Critical",
    },
    {
        "title": "Validate and Sanitize External Inputs",
        "rule_text": "Validate types, ranges, formats, and boundaries for all user, API, and external inputs before processing or persisting data.",
        "category": "Security",
        "severity": "High",
    },
    {
        "title": "Avoid Dynamic Code & Unsafe Shell Execution",
        "rule_text": "Avoid dynamic code execution (eval, exec, Function) and unsafe shell invocation (shell=True, os.system, Runtime.exec) with untrusted input.",
        "category": "Security",
        "severity": "Critical",
    },
    {
        "title": "Explicit Error Handling (Never Swallow Exceptions)",
        "rule_text": "Catch specific errors/exceptions and log or propagate failures cleanly. Never leave empty catch or bare except blocks.",
        "category": "Bugs",
        "severity": "High",
    },
    {
        "title": "Safe Resource Cleanup (Files, Connections, Streams)",
        "rule_text": "Always close files, database connections, sockets, and streams using safe resource constructs (with, try-with-resources, defer, using).",
        "category": "Performance",
        "severity": "High",
    },
    {
        "title": "Bound Loops & Avoid N+1 Queries",
        "rule_text": "Avoid unbounded iterations or executing database/network calls inside loops where batching, pagination, or indexing should be used.",
        "category": "Performance",
        "severity": "Medium",
    },
    {
        "title": "Clear Naming & Single-Responsibility Functions",
        "rule_text": "Keep functions focused on a single responsibility with descriptive names and shallow control-flow nesting across all languages.",
        "category": "Code Quality",
        "severity": "Medium",
    },
]


def ensure_inbuilt_standards(db: Session, team_id: str, bank_id: str) -> None:
    """Seed universal cross-language inbuilt coding standards for a team if missing."""
    existing_titles = {
        t.lower()
        for t in db.scalars(
            select(CodingStandard.title).where(CodingStandard.team_id == team_id)
        ).all()
    }
    added = False
    for item in INBUILT_STANDARDS:
        if item["title"].lower() not in existing_titles:
            db.add(
                CodingStandard(
                    team_id=team_id,
                    bank_id=bank_id,
                    title=item["title"],
                    rule_text=item["rule_text"],
                    category=item["category"],
                    severity=item["severity"],
                    scope="team_standard",
                    source="inbuilt",
                    active=True,
                    retained_in_hindsight=False,
                )
            )
            added = True
    if added:
        db.commit()


def resolve_team_and_bank(db: Session, requested_team_id: str | None) -> tuple[str, str]:
    """Resolve isolated team_id and Hindsight bank_id, creating TeamProfile if needed."""
    settings = get_settings()
    clean_team = TEAM_SLUG_RE.sub("-", (requested_team_id or "default-team").strip()).strip("-") or "default-team"
    profile = db.scalar(select(TeamProfile).where(TeamProfile.team_id == clean_team))
    if profile:
        ensure_inbuilt_standards(db, profile.team_id, profile.bank_id)
        return profile.team_id, profile.bank_id

    bank_id = (
        settings.hindsight_bank_id
        if clean_team == "default-team"
        else f"{settings.hindsight_bank_id}-{clean_team}"
    )
    profile = TeamProfile(
        team_id=clean_team,
        bank_id=bank_id,
        name="Primary Engineering Team" if clean_team == "default-team" else clean_team,
        description="Isolated CodeMind workspace and Hindsight memory bank.",
    )
    db.add(profile)
    db.commit()
    ensure_inbuilt_standards(db, profile.team_id, profile.bank_id)
    return profile.team_id, profile.bank_id


def _ensure_static_coverage(
    llm_findings: list[FindingOut],
    static_findings: list[StaticFindingOut],
) -> list[FindingOut]:
    """Ensure confirmed critical/high AST or Semgrep findings are never dropped."""
    existing_lines_and_cats = {
        (f.line_number, f.category) for f in llm_findings
    }
    augmented = list(llm_findings)
    for sf in static_findings:
        if sf.severity in {"Critical", "High"} and (sf.line_number, sf.category) not in existing_lines_and_cats:
            augmented.append(
                FindingOut(
                    title=f"Static Analysis: {sf.rule_id}",
                    severity=sf.severity,
                    category=sf.category,
                    line_number=sf.line_number,
                    source=f"static_{sf.tool}",
                    explanation=sf.message,
                    why_it_matters="Confirmed deterministically by static analysis.",
                    suggested_correction="Review and resolve this static-analysis finding on the flagged line.",
                    violates_team_rule=False,
                    memory_reference=None,
                )
            )
            existing_lines_and_cats.add((sf.line_number, sf.category))
    return augmented


def _finding_to_out(f: Finding) -> FindingOut:
    return FindingOut(
        id=f.id,
        title=f.title,
        severity=f.severity,  # type: ignore[arg-type]
        category=f.category,  # type: ignore[arg-type]
        line_number=f.line_number,
        end_line_number=f.end_line_number,
        source=f.source,
        explanation=f.explanation,
        why_it_matters=f.why_it_matters,
        suggested_correction=f.suggested_correction,
        violates_team_rule=f.violates_team_rule,
        memory_reference=f.memory_reference,
        feedback_status=f.feedback_status,
        feedback_reason=f.feedback_reason,
        feedback_scope=f.feedback_scope,
        retained_in_hindsight=f.retained_in_hindsight,
    )


def _compute_effectiveness(accepted: int, verified_solved: int, rejected: int) -> float:
    positive = accepted * 1.0 + verified_solved * 1.5
    total = positive + rejected * 1.2
    if total <= 0:
        return 0.0
    return round((positive / total) * 100.0, 1)


def _infer_solution_method(
    title: str, category: str, suggestion: str = "", custom_method: str = ""
) -> str:
    if custom_method.strip():
        return custom_method.strip()[:250]
    combined = f"{title} {suggestion}".lower()
    if any(k in combined for k in ("parameterized", "bind", "placeholder", "sql injection", "sql")):
        return "Parameterized SQL Queries"
    if any(k in combined for k in ("hardcoded", "secret", "api_key", "os.environ", "environment variable")):
        return "Environment Variable Secret Management"
    if any(k in combined for k in ("eval", "exec", "literal_eval")):
        return "Safe Parsing / Remove eval or exec"
    if any(k in combined for k in ("shell=true", "shell=false", "subprocess")):
        return "Subprocess Argument List (shell=False)"
    if "pickle" in combined:
        return "Safe JSON Serialization instead of pickle"
    if "bare" in combined and "except" in combined:
        return "Specific Exception Handling"
    if "mutable default" in combined:
        return "None Default with Inside-Function Initialization"
    if any(k in combined for k in ("validation", "isinstance", "valueerror", "sanitize")):
        return "Explicit Input & Type Validation"
    if "docstring" in combined:
        return "Function Docstring Documentation"
    clean = re.sub(r"^static analysis:\s*", "", title.strip(), flags=re.IGNORECASE)
    return f"{category}: {clean}"[:250]


def _problem_family_key(title: str, category: str) -> str:
    text = f"{title} {category}".lower()
    for key, tokens in (
        ("sql_injection", ("sql", "parameterized", "execute")),
        ("hardcoded_secret", ("secret", "password", "api_key", "token", "credential")),
        ("dynamic_eval", ("eval", "exec")),
        ("subprocess_shell", ("subprocess", "shell=true")),
        ("unsafe_pickle", ("pickle",)),
        ("bare_except", ("bare", "except")),
        ("mutable_default", ("mutable default",)),
        ("input_validation", ("validation", "validate", "sanitize")),
        ("syntax_error", ("syntaxerror", "syntax error")),
    ):
        if any(tok in text for tok in tokens):
            return f"{category}:{key}"
    return f"{category}:{re.sub(r'[^a-z0-9]+', '_', title.lower()).strip('_')[:60]}"


def _upsert_solution_record(
    db: Session,
    *,
    team_id: str,
    bank_id: str,
    problem_title: str,
    category: str,
    severity: str,
    file_name: str,
    solution_method: str,
    solution_summary: str,
    review_id: int | None = None,
    resolved_in_review_id: int | None = None,
    finding_id: int | None = None,
    problem_code_excerpt: str = "",
    fixed_code_excerpt: str = "",
    accept_delta: int = 0,
    reject_delta: int = 0,
    verified_delta: int = 0,
    retained: bool | None = None,
    retention_error: str | None = None,
) -> SolvedSolution:
    existing = db.scalar(
        select(SolvedSolution).where(
            SolvedSolution.team_id == team_id,
            SolvedSolution.category == category,
            SolvedSolution.solution_method == solution_method,
        )
    )
    if existing:
        existing.times_accepted += accept_delta
        existing.times_rejected += reject_delta
        existing.times_verified_solved += verified_delta
        existing.effectiveness_score = _compute_effectiveness(
            existing.times_accepted, existing.times_verified_solved, existing.times_rejected
        )
        if solution_summary and (accept_delta > 0 or verified_delta > 0):
            existing.solution_summary = solution_summary
        if problem_code_excerpt:
            existing.problem_code_excerpt = problem_code_excerpt
        if fixed_code_excerpt:
            existing.fixed_code_excerpt = fixed_code_excerpt
        if resolved_in_review_id is not None:
            existing.resolved_in_review_id = resolved_in_review_id
        if retained is True:
            existing.retained_in_hindsight = True
            existing.retention_error = None
        elif retained is False and not existing.retained_in_hindsight:
            existing.retention_error = retention_error
        return existing

    score = _compute_effectiveness(accept_delta, verified_delta, reject_delta)
    row = SolvedSolution(
        team_id=team_id,
        bank_id=bank_id,
        review_id=review_id,
        resolved_in_review_id=resolved_in_review_id,
        finding_id=finding_id,
        problem_title=problem_title[:250],
        category=category,
        severity=severity,
        file_name=file_name,
        solution_method=solution_method[:250],
        solution_summary=solution_summary,
        problem_code_excerpt=problem_code_excerpt,
        fixed_code_excerpt=fixed_code_excerpt,
        times_accepted=accept_delta,
        times_rejected=reject_delta,
        times_verified_solved=verified_delta,
        effectiveness_score=score,
        retained_in_hindsight=bool(retained),
        retention_error=retention_error if retained is False else None,
    )
    db.add(row)
    db.flush()
    return row


def list_solved_solutions(
    db: Session, team_id: str | None = None, limit: int = 25
) -> list[SolvedSolutionOut]:
    resolved_team, _ = resolve_team_and_bank(db, team_id)
    rows = db.scalars(
        select(SolvedSolution)
        .where(SolvedSolution.team_id == resolved_team)
        .order_by(
            desc(SolvedSolution.effectiveness_score),
            desc(SolvedSolution.times_verified_solved),
            desc(SolvedSolution.times_accepted),
            desc(SolvedSolution.updated_at),
        )
        .limit(limit)
    ).all()
    return [SolvedSolutionOut.model_validate(r, from_attributes=True) for r in rows]


def _filter_relevant_solutions(
    code: str,
    static_findings: list[StaticFindingOut],
    solutions: list[SolvedSolutionOut],
) -> list[SolvedSolutionOut]:
    """Only pass proven solutions whose category/method is actually relevant to the submitted code."""
    flags = get_code_construct_flags(code, static_findings)
    return [
        sol
        for sol in solutions
        if matches_code_constructs(f"{sol.problem_title} {sol.solution_method}", flags)
    ]


def _get_proven_solutions(db: Session, team_id: str, limit: int = 6) -> list[SolvedSolutionOut]:
    rows = db.scalars(
        select(SolvedSolution)
        .where(
            SolvedSolution.team_id == team_id,
            SolvedSolution.effectiveness_score > 0.0,
        )
        .order_by(
            desc(SolvedSolution.effectiveness_score),
            desc(SolvedSolution.times_verified_solved),
            desc(SolvedSolution.times_accepted),
        )
        .limit(limit)
    ).all()
    return [SolvedSolutionOut.model_validate(r, from_attributes=True) for r in rows]


def _review_to_out(
    review: Review,
    proven_solutions_used: list[SolvedSolutionOut] | None = None,
) -> ReviewOut:
    recalled_raw = json.loads(review.recalled_memories_json or "[]")
    static_raw = json.loads(review.static_tools_json or "{}")
    comparison_raw = json.loads(review.comparison_json) if review.comparison_json else None
    verified_raw = json.loads(getattr(review, "verified_resolutions_json", None) or "[]")

    return ReviewOut(
        id=review.id,
        team_id=review.team_id,
        bank_id=review.bank_id,
        file_name=review.file_name,
        language=review.language,
        description=review.description,
        code=review.code,
        summary=review.summary,
        memory_used=review.memory_used,
        memory_status=review.memory_status,
        memory_error=review.memory_error,
        recalled_memories=[RecalledMemoryOut(**m) for m in recalled_raw],
        static_tools=StaticToolsSummary(**static_raw),
        findings=[_finding_to_out(f) for f in review.findings],
        verified_resolutions=[VerifiedResolutionOut(**v) for v in verified_raw],
        proven_solutions_used=proven_solutions_used or [],
        comparison_without_memory=(
            ComparisonBaselineOut(**comparison_raw) if comparison_raw else None
        ),
        llm_model=review.llm_model,
        created_at=review.created_at,
    )


async def execute_code_review(db: Session, payload: ReviewRequest) -> ReviewOut:
    """Run full CodeMind review pipeline for any programming language."""
    settings = get_settings()
    language = resolve_language(payload.language, payload.file_name)
    code = validate_submission(payload.code, language, settings.max_code_bytes)
    team_id, bank_id = resolve_team_and_bank(db, payload.team_id)

    # Step 2: Language-appropriate deterministic analysis (Python AST or Universal Pattern Scan)
    if language == "python":
        ast_valid, ast_status, ast_findings = analyze_python_ast(code)
    else:
        ast_valid, ast_status, ast_findings = analyze_universal_patterns(code, language)

    # Build Hindsight recall query from AST/pattern findings so recall runs IN PARALLEL with Pylint & Semgrep
    recall_query = hindsight_service.build_recall_query(
        code=code,
        file_name=payload.file_name,
        description=payload.description,
        static_findings=ast_findings,
        language=language,
    )

    # Step 3, 4 & 5: Run Pylint, Semgrep, and Hindsight recall concurrently
    if language == "python" and ast_valid:
        (pylint_status, pylint_score, pylint_reason, pylint_findings), (
            semgrep_status,
            semgrep_reason,
            semgrep_findings,
        ), (memory_status, raw_recalled_memories, memory_error) = await asyncio.gather(
            run_pylint_analysis(code, timeout_seconds=settings.analysis_timeout_seconds),
            run_semgrep_analysis(
                code,
                timeout_seconds=settings.analysis_timeout_seconds,
                file_name=payload.file_name,
            ),
            hindsight_service.recall_memories(bank_id=bank_id, query=recall_query),
        )
    elif language != "python":
        pylint_status, pylint_score, pylint_reason, pylint_findings = (
            "not_applicable",
            None,
            f"Pylint supports Python only (submitted language: {language}).",
            [],
        )
        (semgrep_status, semgrep_reason, semgrep_findings), (
            memory_status,
            raw_recalled_memories,
            memory_error,
        ) = await asyncio.gather(
            run_semgrep_analysis(
                code,
                timeout_seconds=settings.analysis_timeout_seconds,
                file_name=payload.file_name,
            ),
            hindsight_service.recall_memories(bank_id=bank_id, query=recall_query),
        )
    else:
        pylint_status, pylint_score, pylint_reason, pylint_findings = (
            "skipped",
            None,
            "Skipped because submitted Python code has syntax errors.",
            [],
        )
        semgrep_status, semgrep_reason, semgrep_findings = (
            "skipped",
            "Skipped because submitted Python code has syntax errors.",
            [],
        )
        memory_status, raw_recalled_memories, memory_error = await hindsight_service.recall_memories(
            bank_id=bank_id,
            query=recall_query,
        )

    all_static_findings = ast_findings + semgrep_findings + pylint_findings
    static_summary = StaticToolsSummary(
        ast_valid_syntax=ast_valid,
        ast_status=ast_status,
        pylint_status=pylint_status,
        pylint_score=pylint_score,
        pylint_skipped_reason=pylint_reason,
        semgrep_status=semgrep_status,
        semgrep_skipped_reason=semgrep_reason,
        raw_findings=all_static_findings,
    )

    # Filter recalled memories & proven solutions to those relevant to this code
    all_proven = _get_proven_solutions(db, team_id, limit=12)
    proven_solutions = _filter_relevant_solutions(code, all_static_findings, all_proven)[:6]
    flags = get_code_construct_flags(code, all_static_findings)
    active_standard_rows = db.scalars(
        select(CodingStandard).where(
            CodingStandard.team_id == team_id,
            CodingStandard.active.is_(True),
        )
    ).all()
    relevant_standards = [
        f"[{s.category}/{s.severity}] {s.title}: {s.rule_text}"
        for s in active_standard_rows
        if matches_code_constructs(f"{s.title} {s.rule_text}", flags)
    ][:8]

    recalled_memories = filter_relevant_memories(
        code=code,
        static_findings=all_static_findings,
        memories=raw_recalled_memories,
        max_items=6,
    )
    memory_used = memory_status == "connected" and len(recalled_memories) > 0

    # Step 6: Generate structured review via Groq (plus optional baseline comparison)
    import inspect as _inspect

    groq_sig = _inspect.signature(generate_groq_review)
    llm_kwargs: dict = {}
    if proven_solutions and "proven_solutions" in groq_sig.parameters:
        llm_kwargs["proven_solutions"] = proven_solutions
    if "language" in groq_sig.parameters:
        llm_kwargs["language"] = language
    if relevant_standards and "active_standards" in groq_sig.parameters:
        llm_kwargs["active_standards"] = relevant_standards

    base_kwargs = {"language": language} if "language" in groq_sig.parameters else {}
    if payload.compare_without_memory:
        (summary, llm_findings, used_model), (base_summary, base_findings, base_model) = await asyncio.gather(
            generate_groq_review(
                code=code,
                file_name=payload.file_name,
                description=payload.description,
                static_findings=all_static_findings,
                recalled_memories=recalled_memories,
                use_memory=True,
                **llm_kwargs,
            ),
            generate_groq_review(
                code=code,
                file_name=payload.file_name,
                description=payload.description,
                static_findings=all_static_findings,
                recalled_memories=[],
                use_memory=False,
                **base_kwargs,
            ),
        )
        comparison = ComparisonBaselineOut(
            summary=base_summary,
            findings=_ensure_static_coverage(base_findings, all_static_findings),
            llm_model=base_model,
        )
    else:
        summary, llm_findings, used_model = await generate_groq_review(
            code=code,
            file_name=payload.file_name,
            description=payload.description,
            static_findings=all_static_findings,
            recalled_memories=recalled_memories,
            use_memory=True,
            **llm_kwargs,
        )
        comparison = None

    final_findings = _ensure_static_coverage(llm_findings, all_static_findings)

    # Step 7: Detect if this submission fixed issues from a prior review of the same file
    code_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()
    verified_resolutions: list[VerifiedResolutionOut] = []
    if ast_valid:
        prior_review = db.scalar(
            select(Review)
            .options(selectinload(Review.findings))
            .where(
                Review.team_id == team_id,
                Review.file_name == payload.file_name.strip(),
            )
            .order_by(desc(Review.id))
            .limit(1)
        )
        if prior_review and prior_review.code_hash != code_hash and prior_review.findings:
            new_keys = {_problem_family_key(f.title, f.category) for f in final_findings}
            seen_resolved_keys: set[str] = set()
            for pf in prior_review.findings:
                if pf.feedback_status == "rejected":
                    continue
                p_key = _problem_family_key(pf.title, pf.category)
                if p_key not in new_keys and p_key not in seen_resolved_keys:
                    seen_resolved_keys.add(p_key)
                    method = _infer_solution_method(pf.title, pf.category, pf.suggested_correction)
                    summary_text = (
                        f"Verified fix for '{pf.title}' in {payload.file_name.strip()} using {method}. "
                        f"Previous issue resolved in updated code."
                    )
                    retained_fix, fix_err = await hindsight_service.retain_memory(
                        bank_id=bank_id,
                        content=(
                            f"Solved Case [{pf.category}/{pf.severity}] in {payload.file_name.strip()}: "
                            f"Problem '{pf.title}' was solved using method '{method}'. "
                            f"Recommended pattern: {pf.suggested_correction or pf.explanation}. "
                            f"Verified fixed snippet:\n{code[:600]}"
                        ),
                        context="solved_case:verified_fix",
                        tags=[
                            "solved_case",
                            "verified_fix",
                            f"category:{pf.category.lower().replace(' ', '_')}",
                            f"team:{team_id}",
                        ],
                        metadata={
                            "previous_review_id": str(prior_review.id),
                            "file_name": payload.file_name.strip(),
                            "solution_method": method,
                        },
                        document_id=f"solved-{team_id}-{prior_review.id}-{pf.id}",
                    )
                    _upsert_solution_record(
                        db,
                        team_id=team_id,
                        bank_id=bank_id,
                        problem_title=pf.title,
                        category=pf.category,
                        severity=pf.severity,
                        file_name=payload.file_name.strip(),
                        solution_method=method,
                        solution_summary=summary_text,
                        review_id=prior_review.id,
                        finding_id=pf.id,
                        problem_code_excerpt=prior_review.code[:1200],
                        fixed_code_excerpt=code[:1200],
                        verified_delta=1,
                        retained=retained_fix,
                        retention_error=fix_err,
                    )
                    verified_resolutions.append(
                        VerifiedResolutionOut(
                            problem_title=pf.title,
                            category=pf.category,
                            solution_method=method,
                            previous_review_id=prior_review.id,
                            retained_in_hindsight=retained_fix,
                        )
                    )

    # Step 8: Persist review & findings in SQLite
    review_row = Review(
        team_id=team_id,
        bank_id=bank_id,
        file_name=payload.file_name.strip(),
        language=language,
        description=payload.description.strip(),
        code=code,
        code_hash=code_hash,
        summary=summary,
        memory_used=memory_used,
        memory_status=memory_status,
        memory_error=memory_error,
        recalled_memories_json=json.dumps([m.model_dump() for m in recalled_memories]),
        static_tools_json=json.dumps(static_summary.model_dump()),
        comparison_json=json.dumps(comparison.model_dump()) if comparison else None,
        verified_resolutions_json=json.dumps([v.model_dump() for v in verified_resolutions]),
        llm_model=used_model,
    )
    db.add(review_row)
    db.flush()

    if verified_resolutions:
        for sol in db.scalars(
            select(SolvedSolution).where(
                SolvedSolution.team_id == team_id,
                SolvedSolution.file_name == payload.file_name.strip(),
                SolvedSolution.resolved_in_review_id.is_(None),
            )
        ).all():
            sol.resolved_in_review_id = review_row.id

    for f in final_findings:
        db.add(
            Finding(
                review_id=review_row.id,
                title=f.title,
                severity=f.severity,
                category=f.category,
                line_number=f.line_number,
                end_line_number=f.end_line_number,
                source=f.source,
                explanation=f.explanation,
                why_it_matters=f.why_it_matters,
                suggested_correction=f.suggested_correction,
                violates_team_rule=f.violates_team_rule,
                memory_reference=f.memory_reference,
            )
        )

    db.commit()
    db.refresh(review_row)
    loaded = db.scalar(
        select(Review).options(selectinload(Review.findings)).where(Review.id == review_row.id)
    )
    return _review_to_out(loaded or review_row, proven_solutions_used=proven_solutions)


async def process_feedback(db: Session, payload: FeedbackRequest) -> FeedbackResponse:
    """Record developer accept/reject feedback in SQLite and retain meaningful rules in Hindsight."""
    finding = db.scalar(
        select(Finding).options(selectinload(Finding.review)).where(Finding.id == payload.finding_id)
    )
    if not finding:
        raise KeyError(f"Finding {payload.finding_id} not found.")

    review = finding.review
    reason_clean = payload.reason.strip()
    solution_method = _infer_solution_method(
        finding.title,
        finding.category,
        finding.suggested_correction,
        payload.solution_method,
    )
    scope_label = {
        "team_standard": "Team-wide coding standard",
        "developer_preference": "Developer preference",
        "context_specific": "Context-specific decision",
    }[payload.scope]

    if payload.decision == "accepted":
        memory_text = (
            f"{scope_label} (Accepted in {review.file_name} [{finding.category}/{finding.severity}]): "
            f"{finding.title}. Best Method: {solution_method}. "
            f"Rule/Correction: {finding.suggested_correction or finding.explanation}."
        )
        if reason_clean:
            memory_text += f" Developer note: {reason_clean}"
    else:
        memory_text = (
            f"{scope_label} (Rejected recommendation in {review.file_name} [{finding.category}]): "
            f"Do NOT blindly suggest '{finding.title}' (Method: {solution_method}) when similar context applies."
        )
        if reason_clean:
            memory_text += f" Reason for rejection: {reason_clean}"
        else:
            memory_text += " Developer rejected this suggestion without additional note."

    # Decide whether to retain in Hindsight:
    # Always retain team_standard and developer_preference, and retain context_specific when a reason is provided
    should_retain = payload.scope in {"team_standard", "developer_preference"} or bool(reason_clean)

    retained = False
    retention_error: str | None = None
    retention_status = "skipped_no_reason"

    if should_retain:
        retained, retention_error = await hindsight_service.retain_memory(
            bank_id=review.bank_id,
            content=memory_text,
            context=f"code_review_feedback:{payload.decision}:{payload.scope}",
            tags=[
                f"decision:{payload.decision}",
                f"scope:{payload.scope}",
                f"category:{finding.category.lower().replace(' ', '_')}",
                f"team:{review.team_id}",
            ],
            metadata={
                "review_id": str(review.id),
                "finding_id": str(finding.id),
                "file_name": review.file_name,
                "decision": payload.decision,
                "scope": payload.scope,
                "solution_method": solution_method,
            },
            document_id=f"feedback-{review.team_id}-{finding.id}",
        )
        retention_status = "retained" if retained else "failed"

    finding.feedback_status = payload.decision
    finding.feedback_reason = reason_clean or None
    finding.feedback_scope = payload.scope
    finding.retained_in_hindsight = retained

    solution_row = _upsert_solution_record(
        db,
        team_id=review.team_id,
        bank_id=review.bank_id,
        problem_title=finding.title,
        category=finding.category,
        severity=finding.severity,
        file_name=review.file_name,
        solution_method=solution_method,
        solution_summary=finding.suggested_correction or finding.explanation,
        review_id=review.id,
        finding_id=finding.id,
        problem_code_excerpt=review.code[:1200],
        accept_delta=1 if payload.decision == "accepted" else 0,
        reject_delta=1 if payload.decision == "rejected" else 0,
        retained=retained if should_retain else None,
        retention_error=retention_error,
    )

    log_entry = FeedbackLog(
        review_id=review.id,
        finding_id=finding.id,
        team_id=review.team_id,
        bank_id=review.bank_id,
        decision=payload.decision,
        reason=reason_clean or None,
        scope=payload.scope,
        retained_in_hindsight=retained,
        retention_error=retention_error,
        memory_text=memory_text,
    )
    db.add(log_entry)

    standard_created_id: int | None = None
    if payload.decision == "accepted" and (payload.promote_to_standard or payload.scope == "team_standard"):
        rule_body = finding.suggested_correction or finding.explanation
        existing = db.scalar(
            select(CodingStandard).where(
                CodingStandard.team_id == review.team_id,
                CodingStandard.title == finding.title,
            )
        )
        if not existing:
            std = CodingStandard(
                team_id=review.team_id,
                bank_id=review.bank_id,
                title=finding.title,
                rule_text=rule_body if not reason_clean else f"{rule_body} ({reason_clean})",
                category=finding.category,
                severity=finding.severity,
                scope=payload.scope,
                source="learned_from_feedback",
                retained_in_hindsight=retained,
                retention_error=retention_error,
            )
            db.add(std)
            db.flush()
            standard_created_id = std.id

    db.commit()

    return FeedbackResponse(
        finding_id=finding.id,
        decision=payload.decision,
        scope=payload.scope,
        reason=reason_clean or None,
        retained_in_hindsight=retained,
        retention_status=retention_status,
        retention_error=retention_error,
        memory_text=memory_text,
        standard_created_id=standard_created_id,
        solution_id=solution_row.id,
        solution_method=solution_row.solution_method,
    )


async def create_coding_standard(db: Session, payload: StandardCreateRequest) -> StandardOut:
    """Create or update a manual coding standard in SQLite and retain it in Hindsight."""
    team_id, bank_id = resolve_team_and_bank(db, payload.team_id)
    rule_clean = payload.rule_text.strip()
    title_clean = payload.title.strip() or rule_clean[:70].rstrip(".")
    scope_prefix = {
        "team_standard": "Team standard",
        "developer_preference": "Developer preference",
        "context_specific": "Contextual rule",
    }[payload.scope]
    memory_content = (
        f"{scope_prefix} [{payload.category} | {payload.severity}]: "
        f"{title_clean} — {rule_clean}"
    )
    retained, retention_error = await hindsight_service.retain_memory(
        bank_id=bank_id,
        content=memory_content,
        context=f"coding_standard:{payload.scope}",
        tags=[
            "coding_standard",
            f"scope:{payload.scope}",
            f"category:{payload.category.lower().replace(' ', '_')}",
            f"team:{team_id}",
        ],
        metadata={
            "title": title_clean,
            "category": payload.category,
            "severity": payload.severity,
            "scope": payload.scope,
        },
    )
    existing = db.scalar(
        select(CodingStandard).where(
            CodingStandard.team_id == team_id,
            CodingStandard.title == title_clean,
        )
    )
    if existing:
        existing.rule_text = rule_clean
        existing.category = payload.category
        existing.severity = payload.severity
        existing.scope = payload.scope
        existing.active = True
        if retained:
            existing.retained_in_hindsight = True
            existing.retention_error = None
        else:
            existing.retention_error = retention_error
        db.commit()
        db.refresh(existing)
        return StandardOut.model_validate(existing, from_attributes=True)

    row = CodingStandard(
        team_id=team_id,
        bank_id=bank_id,
        title=title_clean,
        rule_text=rule_clean,
        category=payload.category,
        severity=payload.severity,
        scope=payload.scope,
        source="manual",
        retained_in_hindsight=retained,
        retention_error=retention_error,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return StandardOut.model_validate(row, from_attributes=True)


async def sync_inbuilt_standards_to_hindsight(
    db: Session, team_id: str | None = None
) -> dict[str, int | str | None]:
    """Retain enabled inbuilt universal standards into the team's Hindsight bank."""
    resolved_team, bank_id = resolve_team_and_bank(db, team_id)
    rows = db.scalars(
        select(CodingStandard).where(
            CodingStandard.team_id == resolved_team,
            CodingStandard.source == "inbuilt",
            CodingStandard.active.is_(True),
            CodingStandard.retained_in_hindsight.is_(False),
        )
    ).all()
    synced = 0
    last_err: str | None = None
    for row in rows:
        content = f"Universal coding standard [{row.category} | {row.severity}]: {row.title} — {row.rule_text}"
        ok, err = await hindsight_service.retain_memory(
            bank_id=bank_id,
            content=content,
            context="coding_standard:inbuilt",
            tags=["coding_standard", "inbuilt", f"category:{row.category.lower().replace(' ', '_')}", f"team:{resolved_team}"],
            document_id=f"inbuilt-{resolved_team}-{row.id}",
        )
        if ok:
            row.retained_in_hindsight = True
            row.retention_error = None
            synced += 1
        else:
            row.retention_error = err
            last_err = err
    db.commit()
    return {"synced": synced, "error": last_err}


async def retain_memory_rule(db: Session, payload: MemoryRuleRequest) -> StandardOut:
    """Alias endpoint handler to add a coding rule directly into memory and standards."""
    title = (payload.title or payload.rule_text[:80]).strip()
    std_req = StandardCreateRequest(
        title=title,
        rule_text=payload.rule_text,
        category=payload.category,
        severity=payload.severity,
        scope=payload.scope,
        team_id=payload.team_id,
    )
    return await create_coding_standard(db, std_req)


def _compute_recurring_issues(db: Session, team_id: str, limit: int = 8) -> list[RecurringIssueOut]:
    rows = db.scalars(
        select(Finding).join(Review).where(Review.team_id == team_id)
    ).all()
    grouped: dict[tuple[str, str], dict] = defaultdict(
        lambda: {"severity": "Medium", "occurrences": 0, "accepted": 0, "rejected": 0}
    )
    severity_rank = {"Critical": 5, "High": 4, "Medium": 3, "Low": 2, "Informational": 1}
    for f in rows:
        key = (f.title.strip(), f.category)
        entry = grouped[key]
        entry["occurrences"] += 1
        if severity_rank.get(f.severity, 0) > severity_rank.get(entry["severity"], 0):
            entry["severity"] = f.severity
        if f.feedback_status == "accepted":
            entry["accepted"] += 1
        elif f.feedback_status == "rejected":
            entry["rejected"] += 1

    sorted_items = sorted(grouped.items(), key=lambda kv: kv[1]["occurrences"], reverse=True)[:limit]
    return [
        RecurringIssueOut(
            title=title,
            category=category,
            severity=info["severity"],
            occurrences=info["occurrences"],
            accepted_count=info["accepted"],
            rejected_count=info["rejected"],
        )
        for (title, category), info in sorted_items
    ]


def list_review_summaries(db: Session, team_id: str | None = None, limit: int = 50) -> list[ReviewSummaryOut]:
    resolved_team, _ = resolve_team_and_bank(db, team_id)
    reviews = db.scalars(
        select(Review)
        .options(selectinload(Review.findings))
        .where(Review.team_id == resolved_team)
        .order_by(desc(Review.created_at), desc(Review.id))
        .limit(limit)
    ).all()
    summaries: list[ReviewSummaryOut] = []
    for r in reviews:
        summaries.append(
            ReviewSummaryOut(
                id=r.id,
                team_id=r.team_id,
                bank_id=r.bank_id,
                file_name=r.file_name,
                description=r.description,
                summary=r.summary,
                memory_used=r.memory_used,
                memory_status=r.memory_status,
                finding_count=len(r.findings),
                critical_count=sum(1 for f in r.findings if f.severity == "Critical"),
                security_count=sum(1 for f in r.findings if f.category == "Security"),
                accepted_count=sum(1 for f in r.findings if f.feedback_status == "accepted"),
                rejected_count=sum(1 for f in r.findings if f.feedback_status == "rejected"),
                llm_model=r.llm_model,
                created_at=r.created_at,
            )
        )
    return summaries


def get_review_detail(db: Session, review_id: int) -> ReviewOut | None:
    review = db.scalar(
        select(Review).options(selectinload(Review.findings)).where(Review.id == review_id)
    )
    return _review_to_out(review) if review else None


async def record_solved_solution(
    db: Session, payload: SolvedSolutionCreateRequest
) -> SolvedSolutionOut:
    """Explicitly store a solved case, winning method, and fixed snippet in SQLite and Hindsight."""
    team_id, bank_id = resolve_team_and_bank(db, payload.team_id)
    memory_text = (
        f"Solved Case [{payload.category}/{payload.severity}] in {payload.file_name}: "
        f"Problem '{payload.problem_title.strip()}' solved using method '{payload.solution_method.strip()}'. "
        f"Summary: {payload.solution_summary.strip()}"
    )
    if payload.fixed_code_excerpt.strip():
        memory_text += f"\nFixed code:\n{payload.fixed_code_excerpt.strip()[:600]}"

    retained, retention_error = await hindsight_service.retain_memory(
        bank_id=bank_id,
        content=memory_text,
        context="solved_case:manual",
        tags=[
            "solved_case",
            f"category:{payload.category.lower().replace(' ', '_')}",
            f"team:{team_id}",
        ],
        metadata={
            "problem_title": payload.problem_title.strip(),
            "solution_method": payload.solution_method.strip(),
            "file_name": payload.file_name,
        },
    )
    row = _upsert_solution_record(
        db,
        team_id=team_id,
        bank_id=bank_id,
        problem_title=payload.problem_title.strip(),
        category=payload.category,
        severity=payload.severity,
        file_name=payload.file_name,
        solution_method=payload.solution_method.strip(),
        solution_summary=payload.solution_summary.strip(),
        problem_code_excerpt=payload.problem_code_excerpt.strip(),
        fixed_code_excerpt=payload.fixed_code_excerpt.strip(),
        verified_delta=1,
        retained=retained,
        retention_error=retention_error,
    )
    db.commit()
    db.refresh(row)
    return SolvedSolutionOut.model_validate(row, from_attributes=True)


async def build_memory_overview(
    db: Session,
    team_id: str | None = None,
    include_reflect: bool = False,
) -> MemoryOverviewOut:
    resolved_team, bank_id = resolve_team_and_bank(db, team_id)
    hindsight_status, memories, total, hindsight_error = await hindsight_service.list_memories(bank_id=bank_id)

    standards = db.scalars(
        select(CodingStandard)
        .where(CodingStandard.team_id == resolved_team, CodingStandard.active.is_(True))
        .order_by(desc(CodingStandard.created_at), desc(CodingStandard.id))
    ).all()

    solved_solutions = list_solved_solutions(db, team_id=resolved_team, limit=25)

    feedback_rows = db.execute(
        select(FeedbackLog, Finding.title, Review.file_name)
        .join(Finding, FeedbackLog.finding_id == Finding.id)
        .join(Review, FeedbackLog.review_id == Review.id)
        .where(FeedbackLog.team_id == resolved_team)
        .order_by(desc(FeedbackLog.created_at), desc(FeedbackLog.id))
        .limit(50)
    ).all()

    feedback_history = [
        FeedbackHistoryItemOut(
            id=fb.id,
            review_id=fb.review_id,
            finding_id=fb.finding_id,
            finding_title=finding_title,
            file_name=file_name,
            decision=fb.decision,
            reason=fb.reason,
            scope=fb.scope,
            retained_in_hindsight=fb.retained_in_hindsight,
            retention_error=fb.retention_error,
            memory_text=fb.memory_text,
            created_at=fb.created_at,
        )
        for fb, finding_title, file_name in feedback_rows
    ]

    reflection_summary = None
    reflection_status = "not_requested"
    reflection_error = None
    if include_reflect:
        reflection_status, reflection_summary, reflection_error = await hindsight_service.reflect_team_patterns(
            bank_id=bank_id
        )

    return MemoryOverviewOut(
        team_id=resolved_team,
        bank_id=bank_id,
        hindsight_status=hindsight_status,
        hindsight_error=hindsight_error,
        memories=memories,
        total_memories=total,
        learned_rules=[StandardOut.model_validate(s, from_attributes=True) for s in standards],
        solved_solutions=solved_solutions,
        feedback_history=feedback_history,
        recurring_issues=_compute_recurring_issues(db, resolved_team),
        reflection_summary=reflection_summary,
        reflection_status=reflection_status,
        reflection_error=reflection_error,
    )


async def build_dashboard(db: Session, team_id: str | None = None) -> DashboardOut:
    settings = get_settings()
    resolved_team, bank_id = resolve_team_and_bank(db, team_id)

    reviews = db.scalars(
        select(Review)
        .options(selectinload(Review.findings))
        .where(Review.team_id == resolved_team)
        .order_by(desc(Review.created_at), desc(Review.id))
    ).all()

    all_findings = [f for r in reviews for f in r.findings]
    standards_count = len(
        db.scalars(
            select(CodingStandard.id).where(
                CodingStandard.team_id == resolved_team,
                CodingStandard.active.is_(True),
                CodingStandard.source != "inbuilt",
            )
        ).all()
    )
    inbuilt_count = len(
        db.scalars(
            select(CodingStandard.id).where(
                CodingStandard.team_id == resolved_team,
                CodingStandard.active.is_(True),
                CodingStandard.source == "inbuilt",
            )
        ).all()
    )
    solved_rows = list_solved_solutions(db, team_id=resolved_team, limit=25)
    verified_fixes_count = sum(s.times_verified_solved for s in solved_rows)

    recent_summaries = list_review_summaries(db, team_id=resolved_team, limit=8)
    hindsight_health = await hindsight_service.check_connection(bank_id)

    return DashboardOut(
        team_id=resolved_team,
        bank_id=bank_id,
        total_reviews=len(reviews),
        critical_issues=sum(1 for f in all_findings if f.severity == "Critical"),
        security_issues=sum(1 for f in all_findings if f.category == "Security"),
        suggestions_accepted=sum(1 for f in all_findings if f.feedback_status == "accepted"),
        suggestions_rejected=sum(1 for f in all_findings if f.feedback_status == "rejected"),
        learned_standards_count=standards_count,
        inbuilt_standards_count=inbuilt_count,
        solved_cases_count=len(solved_rows),
        verified_fixes_count=verified_fixes_count,
        memory_influenced_reviews=sum(1 for r in reviews if r.memory_used),
        recent_reviews=recent_summaries,
        recurring_issues=_compute_recurring_issues(db, resolved_team, limit=6),
        best_solution_methods=[s for s in solved_rows if s.effectiveness_score > 0][:5],
        system_health={
            "groq_configured": settings.is_groq_configured,
            "groq_model": settings.groq_model,
            "hindsight": hindsight_health,
        },
    )
