"""Team coding standards management endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.db_models import CodingStandard
from app.schemas.review import StandardCreateRequest, StandardOut
from app.services.review_service import (
    create_coding_standard,
    resolve_team_and_bank,
    sync_inbuilt_standards_to_hindsight,
)

router = APIRouter(prefix="/api", tags=["standards"])


@router.get("/standards", response_model=list[StandardOut])
def list_standards(
    team_id: str | None = Query(default=None),
    include_inactive: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> list[StandardOut]:
    """List coding standards (inbuilt universal rules + custom/learned standards)."""
    resolved_team, _ = resolve_team_and_bank(db, team_id)
    stmt = select(CodingStandard).where(CodingStandard.team_id == resolved_team)
    if not include_inactive:
        stmt = stmt.where(CodingStandard.active.is_(True))
    rows = db.scalars(stmt.order_by(desc(CodingStandard.created_at), desc(CodingStandard.id))).all()
    return [StandardOut.model_validate(row, from_attributes=True) for row in rows]


@router.post("/standards", response_model=StandardOut)
async def add_standard(
    payload: StandardCreateRequest, db: Session = Depends(get_db)
) -> StandardOut:
    """Add or update a team coding standard and retain it in Hindsight."""
    return await create_coding_standard(db, payload)


@router.patch("/standards/{standard_id}/toggle", response_model=StandardOut)
def toggle_standard(standard_id: int, db: Session = Depends(get_db)) -> StandardOut:
    """Enable or disable an inbuilt or custom coding standard."""
    row = db.scalar(select(CodingStandard).where(CodingStandard.id == standard_id))
    if not row:
        raise HTTPException(status_code=404, detail=f"Standard {standard_id} not found.")
    row.active = not row.active
    db.commit()
    db.refresh(row)
    return StandardOut.model_validate(row, from_attributes=True)


@router.post("/standards/inbuilt/sync")
async def sync_inbuilt(
    team_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict:
    """Retain enabled inbuilt universal standards into Hindsight."""
    return await sync_inbuilt_standards_to_hindsight(db, team_id=team_id)


@router.delete("/standards/{standard_id}")
def deactivate_standard(standard_id: int, db: Session = Depends(get_db)) -> dict[str, bool]:
    """Soft-deactivate a coding standard."""
    row = db.scalar(select(CodingStandard).where(CodingStandard.id == standard_id))
    if not row:
        raise HTTPException(status_code=404, detail=f"Standard {standard_id} not found.")
    row.active = False
    db.commit()
    return {"ok": True}
