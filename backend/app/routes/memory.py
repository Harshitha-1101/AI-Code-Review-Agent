"""Team memory endpoints backed by Hindsight Cloud."""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.database import get_db
from app.schemas.review import (
    MemoryOverviewOut,
    MemoryRuleRequest,
    SolvedSolutionCreateRequest,
    SolvedSolutionOut,
    StandardOut,
)
from app.services.hindsight_service import hindsight_service
from app.services.review_service import (
    build_memory_overview,
    list_solved_solutions,
    record_solved_solution,
    resolve_team_and_bank,
    retain_memory_rule,
)

router = APIRouter(prefix="/api", tags=["memory"])


class ReflectRequest(BaseModel):
    team_id: str | None = None
    query: str | None = None


class ReflectResponseOut(BaseModel):
    team_id: str
    bank_id: str
    status: str
    summary: str | None = None
    error: str | None = None


@router.get("/memory", response_model=MemoryOverviewOut)
async def get_memory(
    team_id: str | None = Query(default=None),
    reflect: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> MemoryOverviewOut:
    """Return Hindsight memories, learned rules, feedback history, and recurring issues."""
    return await build_memory_overview(db, team_id=team_id, include_reflect=reflect)


@router.post("/memory/reflect", response_model=ReflectResponseOut)
async def trigger_reflect(payload: ReflectRequest, db: Session = Depends(get_db)) -> ReflectResponseOut:
    """Invoke Hindsight reflect on demand to synthesize team patterns."""
    team_id, bank_id = resolve_team_and_bank(db, payload.team_id)
    status, summary, error = await hindsight_service.reflect_team_patterns(
        bank_id=bank_id,
        query=payload.query,
    )
    return ReflectResponseOut(
        team_id=team_id,
        bank_id=bank_id,
        status=status,
        summary=summary,
        error=error,
    )


@router.post("/memory/rules", response_model=StandardOut)
async def add_memory_rule(payload: MemoryRuleRequest, db: Session = Depends(get_db)) -> StandardOut:
    """Manually retain a coding rule into Hindsight and Coding Standards."""
    return await retain_memory_rule(db, payload)


@router.get("/solutions", response_model=list[SolvedSolutionOut])
def get_solved_solutions(
    team_id: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[SolvedSolutionOut]:
    """List solved issues and best-supported solution methods ranked by effectiveness."""
    return list_solved_solutions(db, team_id=team_id, limit=limit)


@router.post("/solutions", response_model=SolvedSolutionOut)
async def add_solved_solution(
    payload: SolvedSolutionCreateRequest, db: Session = Depends(get_db)
) -> SolvedSolutionOut:
    """Record a solved case and winning solution method into SQLite and Hindsight."""
    return await record_solved_solution(db, payload)
