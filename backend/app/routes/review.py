"""Code review submission and history endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.database import get_db
from app.schemas.review import ReviewOut, ReviewRequest, ReviewSummaryOut
from app.services.code_analysis import CodeValidationError
from app.services.groq_service import GroqServiceError
from app.services.review_service import execute_code_review, get_review_detail, list_review_summaries

router = APIRouter(prefix="/api", tags=["reviews"])


@router.post("/review", response_model=ReviewOut)
async def create_review(payload: ReviewRequest, db: Session = Depends(get_db)) -> ReviewOut:
    """Submit Python code for static analysis, Hindsight memory recall, and Groq AI review."""
    try:
        return await execute_code_review(db, payload)
    except CodeValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except GroqServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/reviews", response_model=list[ReviewSummaryOut])
def get_reviews(
    team_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[ReviewSummaryOut]:
    """List past code reviews for the team."""
    return list_review_summaries(db, team_id=team_id, limit=limit)


@router.get("/reviews/{review_id}", response_model=ReviewOut)
def get_review(review_id: int, db: Session = Depends(get_db)) -> ReviewOut:
    """Fetch full report and findings for a single review."""
    result = get_review_detail(db, review_id)
    if not result:
        raise HTTPException(status_code=404, detail=f"Review {review_id} not found.")
    return result
