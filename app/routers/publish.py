from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import PublishAttempt, ScheduleSlot
from app.schemas import PublishAttemptRead, PublishResultResponse, ScheduleSlotRead
from app.services.publisher_service import PublishEligibilityError, publish_schedule_slot

router = APIRouter(prefix="/api", tags=["publishing-and-history"])


@router.get("/schedules", response_model=list[ScheduleSlotRead])
def list_schedules(db: Session = Depends(get_db)) -> list[ScheduleSlot]:
    return db.query(ScheduleSlot).order_by(ScheduleSlot.id.desc()).all()


@router.post("/schedules/{slot_id}/publish", response_model=PublishResultResponse)
def publish_slot(slot_id: int, db: Session = Depends(get_db)) -> dict:
    slot = db.query(ScheduleSlot).filter(ScheduleSlot.id == slot_id).first()
    if not slot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Schedule slot not found.",
        )

    try:
        return publish_schedule_slot(db=db, slot=slot)
    except PublishEligibilityError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get("/publish-history", response_model=list[PublishAttemptRead])
def list_publish_history(
    variant_id: int | None = Query(default=None),
    schedule_slot_id: int | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> list[PublishAttempt]:
    query = db.query(PublishAttempt)
    if variant_id is not None:
        query = query.filter(PublishAttempt.variant_id == variant_id)
    if schedule_slot_id is not None:
        query = query.filter(PublishAttempt.schedule_slot_id == schedule_slot_id)
    if status_filter is not None:
        query = query.filter(PublishAttempt.status == status_filter)
    return query.order_by(PublishAttempt.id.desc()).all()