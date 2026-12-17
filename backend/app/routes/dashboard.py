"""Dashboard analytics and system health endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.config import get_settings
from app.database import get_db
from app.schemas.review import DashboardOut
from app.services.hindsight_service import hindsight_service
from app.services.review_service import build_dashboard, resolve_team_and_bank
from app.services.semgrep_service import _resolve_semgrep_binary

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard", response_model=DashboardOut)
async def get_dashboard(
    team_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> DashboardOut:
    """Return real database-backed analytics and system status."""
    return await build_dashboard(db, team_id=team_id)


@router.get("/health")
async def get_health(
    team_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict:
    """Report configuration and service readiness without exposing any secrets."""
    settings = get_settings()
    resolved_team, bank_id = resolve_team_and_bank(db, team_id)
    hindsight_status = await hindsight_service.check_connection(bank_id)
    return {
        "status": "ok",
        "team_id": resolved_team,
        "bank_id": bank_id,
        "groq_configured": settings.is_groq_configured,
        "groq_model": settings.groq_model,
        "hindsight": hindsight_status,
        "semgrep_binary_found": bool(_resolve_semgrep_binary()),
    }
