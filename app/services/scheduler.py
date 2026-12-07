from datetime import datetime, timezone
import logging
import os

from apscheduler.executors.pool import ThreadPoolExecutor
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session, sessionmaker

from app.database import DATABASE_URL, SessionLocal
from app.models import PublishAttempt, ScheduleSlot, Variant
from app.services.publisher_service import PublishEligibilityError, publish_schedule_slot

logger = logging.getLogger(__name__)


def _build_jobstore_url(db_url: str) -> str:
    return os.getenv("SCHEDULER_JOBSTORE_URL", db_url)


def create_scheduler(
    db_url: str = DATABASE_URL,
    job_id_prefix: str = "slot",
) -> BackgroundScheduler:
    jobstores = {
        "default": SQLAlchemyJobStore(url=_build_jobstore_url(db_url)),
    }
    executors = {
        "default": ThreadPoolExecutor(max_workers=2),
    }
    job_defaults = {
        "coalesce": True,
        "max_instances": 1,
        "misfire_grace_time": 3600,
    }
    return BackgroundScheduler(
        jobstores=jobstores,
        executors=executors,
        job_defaults=job_defaults,
        timezone=timezone.utc,
    )


def execute_due_slot_job(
    slot_id: int,
    session_factory: sessionmaker[Session] = SessionLocal,
) -> None:
    db = session_factory()
    try:
        slot = db.query(ScheduleSlot).filter(ScheduleSlot.id == slot_id).first()
        if not slot:
            logger.warning("Scheduler skipped missing slot_id=%s", slot_id)
            return
        if slot.status == "published":
            return
        try:
            publish_schedule_slot(db=db, slot=slot)
        except PublishEligibilityError as exc:
            logger.warning("Scheduler skipped ineligible slot_id=%s: %s", slot_id, exc)
    finally:
        db.close()


def schedule_slot_job(
    scheduler: BackgroundScheduler,
    slot: ScheduleSlot,
    job_id_prefix: str = "slot",
) -> str:
    run_dt = slot.scheduled_at
    if run_dt.tzinfo is None:
        run_dt = run_dt.replace(tzinfo=timezone.utc)
    else:
        run_dt = run_dt.astimezone(timezone.utc)

    job_id = f"{job_id_prefix}-{slot.id}"
    scheduler.add_job(
        execute_due_slot_job,
        trigger="date",
        run_date=run_dt,
        args=[slot.id],
        id=job_id,
        replace_existing=True,
    )
    return job_id


def recover_due_and_interrupted_slots(
    session_factory: sessionmaker[Session] = SessionLocal,
    now: datetime | None = None,
) -> list[dict]:
    """Reconcile due or interrupted ('processing') slots after worker start/restart."""
    reference_now = now or datetime.now(timezone.utc)
    if reference_now.tzinfo is None:
        reference_now = reference_now.replace(tzinfo=timezone.utc)
    else:
        reference_now = reference_now.astimezone(timezone.utc)

    results: list[dict] = []
    db = session_factory()
    try:
        candidates = (
            db.query(ScheduleSlot)
            .filter(ScheduleSlot.status.in_(["scheduled", "processing", "failed"]))
            .order_by(ScheduleSlot.scheduled_at.asc(), ScheduleSlot.id.asc())
            .all()
        )
        for slot in candidates:
            slot_dt = slot.scheduled_at
            if slot_dt.tzinfo is None:
                slot_dt = slot_dt.replace(tzinfo=timezone.utc)
            else:
                slot_dt = slot_dt.astimezone(timezone.utc)

            if slot.status == "processing":
                has_success = (
                    db.query(PublishAttempt.id)
                    .filter(
                        PublishAttempt.idempotency_key == slot.idempotency_key,
                        PublishAttempt.status == "success",
                    )
                    .first()
                )
                if has_success:
                    slot.status = "published"
                    variant = db.query(Variant).filter(Variant.id == slot.variant_id).first()
                    if variant and variant.status != "published":
                        variant.status = "published"
                    db.commit()
                    continue
                slot.status = "scheduled"
                db.commit()

            if slot.status == "processing" or slot_dt <= reference_now:
                try:
                    outcome = publish_schedule_slot(db=db, slot=slot)
                    results.append({"slot_id": slot.id, **outcome})
                except PublishEligibilityError as exc:
                    results.append(
                        {
                            "slot_id": slot.id,
                            "status": "skipped",
                            "error_message": str(exc),
                        }
                    )
    finally:
        db.close()
    return results