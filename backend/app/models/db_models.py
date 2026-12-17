"""SQLAlchemy ORM models for CodeMind reviews, findings, feedback, and standards."""

from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TeamProfile(Base):
    """Represents a workspace team and its isolated Hindsight bank."""

    __tablename__ = "team_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    team_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    bank_id: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Review(Base):
    """Stores each code submission and its generated review report."""

    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    team_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    bank_id: Mapped[str] = mapped_column(String(128), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    language: Mapped[str] = mapped_column(String(32), default="python")
    description: Mapped[str] = mapped_column(Text, default="")
    code: Mapped[str] = mapped_column(Text, nullable=False)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    memory_used: Mapped[bool] = mapped_column(Boolean, default=False)
    memory_status: Mapped[str] = mapped_column(String(32), default="unavailable")
    memory_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    recalled_memories_json: Mapped[str] = mapped_column(Text, default="[]")
    static_tools_json: Mapped[str] = mapped_column(Text, default="{}")
    comparison_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_resolutions_json: Mapped[str] = mapped_column(Text, default="[]")
    llm_model: Mapped[str] = mapped_column(String(128), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    findings: Mapped[list["Finding"]] = relationship(
        "Finding",
        back_populates="review",
        cascade="all, delete-orphan",
        order_by="Finding.id",
    )


class Finding(Base):
    """Individual issue or recommendation produced for a review."""

    __tablename__ = "findings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    review_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("reviews.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    line_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_line_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String(64), default="llm_groq")
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    why_it_matters: Mapped[str] = mapped_column(Text, default="")
    suggested_correction: Mapped[str] = mapped_column(Text, default="")
    violates_team_rule: Mapped[bool] = mapped_column(Boolean, default=False)
    memory_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    feedback_status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    feedback_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    feedback_scope: Mapped[str | None] = mapped_column(String(64), nullable=True)
    retained_in_hindsight: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    review: Mapped["Review"] = relationship("Review", back_populates="findings")


class FeedbackLog(Base):
    """Audit trail of developer feedback decisions and Hindsight retention outcomes."""

    __tablename__ = "feedback_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    review_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("reviews.id", ondelete="CASCADE"), nullable=False, index=True
    )
    finding_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("findings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    team_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    bank_id: Mapped[str] = mapped_column(String(128), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    scope: Mapped[str] = mapped_column(String(64), default="team_standard")
    retained_in_hindsight: Mapped[bool] = mapped_column(Boolean, default=False)
    retention_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    memory_text: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class CodingStandard(Base):
    """Team coding standards persisted locally and synced to Hindsight."""

    __tablename__ = "coding_standards"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    team_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    bank_id: Mapped[str] = mapped_column(String(128), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    rule_text: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="Team Standards")
    severity: Mapped[str] = mapped_column(String(32), default="High")
    scope: Mapped[str] = mapped_column(String(64), default="team_standard")
    source: Mapped[str] = mapped_column(String(64), default="manual")
    retained_in_hindsight: Mapped[bool] = mapped_column(Boolean, default=False)
    retention_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class SolvedSolution(Base):
    """Stores solved problems, the winning solution method, before/after code, and effectiveness metrics."""

    __tablename__ = "solved_solutions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    team_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    bank_id: Mapped[str] = mapped_column(String(128), nullable=False)
    review_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resolved_in_review_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    finding_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    problem_title: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(32), default="Medium")
    file_name: Mapped[str] = mapped_column(String(255), default="")
    solution_method: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    solution_summary: Mapped[str] = mapped_column(Text, nullable=False)
    problem_code_excerpt: Mapped[str] = mapped_column(Text, default="")
    fixed_code_excerpt: Mapped[str] = mapped_column(Text, default="")
    times_accepted: Mapped[int] = mapped_column(Integer, default=0)
    times_rejected: Mapped[int] = mapped_column(Integer, default=0)
    times_verified_solved: Mapped[int] = mapped_column(Integer, default=0)
    effectiveness_score: Mapped[float] = mapped_column(default=100.0, index=True)
    retained_in_hindsight: Mapped[bool] = mapped_column(Boolean, default=False)
    retention_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
