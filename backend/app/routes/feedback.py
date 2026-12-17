"""Developer feedback endpoint for accepting/rejecting findings."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.schemas.review import FeedbackRequest, FeedbackResponse
from app.services.review_service import process_feedback

router = APIRouter(prefix="/api", tags=["feedback"])


@router.post("/feedback", response_model=FeedbackResponse)
async def submit_feedback(payload: FeedbackRequest, db: Session = Depends(get_db)) -> FeedbackResponse:
    """Record developer accept/reject feedback in SQLite and retain in Hindsight."""
    try:
        return await process_feedback(db, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
