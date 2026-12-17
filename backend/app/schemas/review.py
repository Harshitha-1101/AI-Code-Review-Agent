"""Pydantic request and response schemas for CodeMind API."""

from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, Field


SeverityLevel = Literal["Critical", "High", "Medium", "Low", "Informational"]
CategoryName = Literal["Security", "Bugs", "Performance", "Code Quality", "Team Standards"]
FeedbackDecision = Literal["accepted", "rejected"]
FeedbackScope = Literal["team_standard", "developer_preference", "context_specific"]


class ReviewRequest(BaseModel):
    """Payload to submit source code for review in any programming language."""

    code: str = Field(..., min_length=1, description="Source code to review")
    file_name: str = Field(default="snippet.py", min_length=1, max_length=255)
    description: str = Field(default="", max_length=2000)
    language: str = Field(default="auto")
    team_id: str | None = Field(default=None, max_length=64)
    compare_without_memory: bool = Field(
        default=False,
        description="When true, also runs a baseline review without Hindsight memory for comparison.",
    )


class StaticFindingOut(BaseModel):
    """Normalized static analysis finding from AST, Pylint, or Semgrep."""

    tool: str
    rule_id: str
    severity: SeverityLevel
    category: CategoryName
    line_number: int | None = None
    message: str


class StaticToolsSummary(BaseModel):
    """Execution status of deterministic static analysis tools."""

    ast_valid_syntax: bool
    ast_status: str
    pylint_status: str
    pylint_score: float | None = None
    pylint_skipped_reason: str | None = None
    semgrep_status: str
    semgrep_skipped_reason: str | None = None
    raw_findings: list[StaticFindingOut] = Field(default_factory=list)


class RecalledMemoryOut(BaseModel):
    """A single memory retrieved from Hindsight."""

    id: str | None = None
    text: str
    type: str | None = None
    context: str | None = None
    tags: list[str] = Field(default_factory=list)
    timestamp: str | None = None
    score: float | None = None


class FindingOut(BaseModel):
    """Structured review finding returned by the API."""

    id: int | None = None
    title: str
    severity: SeverityLevel
    category: CategoryName
    line_number: int | None = None
    end_line_number: int | None = None
    source: str
    explanation: str
    why_it_matters: str
    suggested_correction: str
    violates_team_rule: bool = False
    memory_reference: str | None = None
    feedback_status: str = "pending"
    feedback_reason: str | None = None
    feedback_scope: str | None = None
    retained_in_hindsight: bool = False


class ComparisonBaselineOut(BaseModel):
    """Baseline review generated without Hindsight memory for demo comparison."""

    summary: str
    findings: list[FindingOut]
    llm_model: str


class VerifiedResolutionOut(BaseModel):
    """Issue from a previous review that was verified as fixed in this submission."""

    problem_title: str
    category: str
    solution_method: str
    previous_review_id: int
    retained_in_hindsight: bool = False


class SolvedSolutionOut(BaseModel):
    """Tracked solved case and winning solution method ranked by effectiveness."""

    id: int
    team_id: str
    bank_id: str
    review_id: int | None = None
    resolved_in_review_id: int | None = None
    finding_id: int | None = None
    problem_title: str
    category: str
    severity: str
    file_name: str
    solution_method: str
    solution_summary: str
    problem_code_excerpt: str = ""
    fixed_code_excerpt: str = ""
    times_accepted: int = 0
    times_rejected: int = 0
    times_verified_solved: int = 0
    effectiveness_score: float = 100.0
    retained_in_hindsight: bool = False
    retention_error: str | None = None
    created_at: datetime
    updated_at: datetime


class SolvedSolutionCreateRequest(BaseModel):
    """Manual or explicit record of a solved issue and the winning method used."""

    problem_title: str = Field(..., min_length=3, max_length=255)
    category: CategoryName = Field(default="Security")
    severity: SeverityLevel = Field(default="High")
    file_name: str = Field(default="snippet.py", max_length=255)
    solution_method: str = Field(..., min_length=3, max_length=255)
    solution_summary: str = Field(..., min_length=5, max_length=3000)
    problem_code_excerpt: str = Field(default="", max_length=4000)
    fixed_code_excerpt: str = Field(default="", max_length=4000)
    team_id: str | None = Field(default=None, max_length=64)


class ReviewOut(BaseModel):
    """Complete code review report."""

    id: int
    team_id: str
    bank_id: str
    file_name: str
    language: str
    description: str
    code: str
    summary: str
    memory_used: bool
    memory_status: str
    memory_error: str | None = None
    recalled_memories: list[RecalledMemoryOut] = Field(default_factory=list)
    static_tools: StaticToolsSummary
    findings: list[FindingOut]
    verified_resolutions: list[VerifiedResolutionOut] = Field(default_factory=list)
    proven_solutions_used: list[SolvedSolutionOut] = Field(default_factory=list)
    comparison_without_memory: ComparisonBaselineOut | None = None
    llm_model: str
    created_at: datetime


class ReviewSummaryOut(BaseModel):
    """Compact review row for history and dashboard tables."""

    id: int
    team_id: str
    bank_id: str
    file_name: str
    description: str
    summary: str
    memory_used: bool
    memory_status: str
    finding_count: int
    critical_count: int
    security_count: int
    accepted_count: int
    rejected_count: int
    llm_model: str
    created_at: datetime


class FeedbackRequest(BaseModel):
    """Developer feedback on a specific finding."""

    finding_id: int
    decision: FeedbackDecision
    reason: str = Field(default="", max_length=2000)
    scope: FeedbackScope = Field(default="team_standard")
    solution_method: str = Field(
        default="",
        max_length=255,
        description="Optional short name of the solution method used or rejected.",
    )
    promote_to_standard: bool = Field(
        default=False,
        description="If true and accepted, also adds a CodingStandard record.",
    )


class FeedbackResponse(BaseModel):
    """Result of recording feedback and retaining it in Hindsight."""

    finding_id: int
    decision: FeedbackDecision
    scope: FeedbackScope
    reason: str | None = None
    retained_in_hindsight: bool
    retention_status: str
    retention_error: str | None = None
    memory_text: str
    standard_created_id: int | None = None
    solution_id: int | None = None
    solution_method: str | None = None


class StandardCreateRequest(BaseModel):
    """Manual coding standard creation payload."""

    title: str = Field(default="", max_length=255)
    rule_text: str = Field(..., min_length=5, max_length=2000)
    category: CategoryName = Field(default="Team Standards")
    severity: SeverityLevel = Field(default="High")
    scope: FeedbackScope = Field(default="team_standard")
    team_id: str | None = Field(default=None, max_length=64)


class StandardOut(BaseModel):
    """Coding standard record."""

    id: int
    team_id: str
    bank_id: str
    title: str
    rule_text: str
    category: str
    severity: str
    scope: str
    source: str
    retained_in_hindsight: bool
    retention_error: str | None = None
    active: bool
    created_at: datetime


class MemoryItemOut(BaseModel):
    """Memory item from Hindsight."""

    id: str | None = None
    text: str
    fact_type: str | None = None
    context: str | None = None
    tags: list[str] = Field(default_factory=list)
    created_at: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class FeedbackHistoryItemOut(BaseModel):
    """Recorded developer feedback decision."""

    id: int
    review_id: int
    finding_id: int
    finding_title: str
    file_name: str
    decision: str
    reason: str | None = None
    scope: str
    retained_in_hindsight: bool
    retention_error: str | None = None
    memory_text: str
    created_at: datetime


class RecurringIssueOut(BaseModel):
    """Repeated finding pattern aggregated from review history."""

    title: str
    category: str
    severity: str
    occurrences: int
    accepted_count: int
    rejected_count: int


class MemoryOverviewOut(BaseModel):
    """Team Memory dashboard payload."""

    team_id: str
    bank_id: str
    hindsight_status: str
    hindsight_error: str | None = None
    memories: list[MemoryItemOut] = Field(default_factory=list)
    total_memories: int = 0
    learned_rules: list[StandardOut] = Field(default_factory=list)
    solved_solutions: list[SolvedSolutionOut] = Field(default_factory=list)
    feedback_history: list[FeedbackHistoryItemOut] = Field(default_factory=list)
    recurring_issues: list[RecurringIssueOut] = Field(default_factory=list)
    reflection_summary: str | None = None
    reflection_status: str = "not_requested"
    reflection_error: str | None = None


class MemoryRuleRequest(BaseModel):
    """Payload to directly retain a memory rule in Hindsight."""

    rule_text: str = Field(..., min_length=5, max_length=2000)
    title: str | None = Field(default=None, max_length=255)
    category: CategoryName = Field(default="Team Standards")
    severity: SeverityLevel = Field(default="High")
    scope: FeedbackScope = Field(default="team_standard")
    team_id: str | None = Field(default=None, max_length=64)


class DashboardOut(BaseModel):
    """Dashboard metrics computed from actual SQLite & Hindsight state."""

    team_id: str
    bank_id: str
    total_reviews: int
    critical_issues: int
    security_issues: int
    suggestions_accepted: int
    suggestions_rejected: int
    learned_standards_count: int
    inbuilt_standards_count: int = 0
    solved_cases_count: int = 0
    verified_fixes_count: int = 0
    memory_influenced_reviews: int
    recent_reviews: list[ReviewSummaryOut]
    recurring_issues: list[RecurringIssueOut]
    best_solution_methods: list[SolvedSolutionOut] = Field(default_factory=list)
    system_health: dict[str, Any]
