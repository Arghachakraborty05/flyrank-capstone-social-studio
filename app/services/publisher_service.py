from sqlalchemy.orm import Session

from app.models import PublishAttempt, ScheduleSlot, Variant
from app.publishers.base import SocialPublisher
from app.publishers.registry import resolve_publisher_for_variant


class PublishEligibilityError(ValueError):
    pass


def publish_schedule_slot(
    db: Session,
    slot: ScheduleSlot,
    publisher: SocialPublisher | None = None,
    override_adapter: str | None = None,
) -> dict:
    variant = db.query(Variant).filter(Variant.id == slot.variant_id).first()
    if not variant:
        raise PublishEligibilityError(f"Variant {slot.variant_id} not found for schedule slot {slot.id}.")

    existing_success = (
        db.query(PublishAttempt)
        .filter(
            PublishAttempt.idempotency_key == slot.idempotency_key,
            PublishAttempt.status == "success",
        )
        .order_by(PublishAttempt.id.desc())
        .first()
    )
    if existing_success or slot.status == "published":
        if slot.status != "published":
            slot.status = "published"
        if variant.status != "published":
            variant.status = "published"
        db.commit()
        return {
            "idempotent_replay": True,
            "status": "published",
            "attempt_id": existing_success.id if existing_success else None,
            "external_id": existing_success.external_id if existing_success else None,
            "platform": existing_success.platform if existing_success else variant.platform,
            "idempotency_key": slot.idempotency_key,
        }

    if variant.status != "approved":
        raise PublishEligibilityError(
            f"Cannot publish variant in '{variant.status}' status. Variant must be 'approved'."
        )

    claimed = (
        db.query(ScheduleSlot)
        .filter(
            ScheduleSlot.id == slot.id,
            ScheduleSlot.status.in_(["scheduled", "failed"]),
        )
        .update({"status": "processing"}, synchronize_session=False)
    )
    db.commit()
    db.refresh(slot)

    if claimed == 0:
        existing_after = (
            db.query(PublishAttempt)
            .filter(
                PublishAttempt.idempotency_key == slot.idempotency_key,
                PublishAttempt.status == "success",
            )
            .order_by(PublishAttempt.id.desc())
            .first()
        )
        if existing_after or slot.status == "published":
            return {
                "idempotent_replay": True,
                "status": "published",
                "attempt_id": existing_after.id if existing_after else None,
                "external_id": existing_after.external_id if existing_after else None,
                "platform": existing_after.platform if existing_after else variant.platform,
                "idempotency_key": slot.idempotency_key,
            }
        return {
            "idempotent_replay": True,
            "status": slot.status,
            "attempt_id": None,
            "external_id": None,
            "platform": variant.platform,
            "idempotency_key": slot.idempotency_key,
        }

    adapter = publisher or resolve_publisher_for_variant(
        variant_platform=variant.platform,
        override_adapter=override_adapter,
    )
    target_platform = getattr(adapter, "platform", variant.platform)

    try:
        result = adapter.publish(content=variant.content, idempotency_key=slot.idempotency_key)
    except Exception as exc:
        error_msg = str(exc) or exc.__class__.__name__
        attempt = PublishAttempt(
            variant_id=variant.id,
            schedule_slot_id=slot.id,
            platform=target_platform,
            idempotency_key=slot.idempotency_key,
            status="failed",
            external_id=None,
            error_message=error_msg,
        )
        slot.status = "failed"
        db.add(attempt)
        db.commit()
        db.refresh(attempt)
        return {
            "idempotent_replay": False,
            "status": "failed",
            "attempt_id": attempt.id,
            "external_id": None,
            "platform": target_platform,
            "idempotency_key": slot.idempotency_key,
            "error_message": error_msg,
        }

    external_id = result.get("external_id")
    attempt = PublishAttempt(
        variant_id=variant.id,
        schedule_slot_id=slot.id,
        platform=target_platform,
        idempotency_key=slot.idempotency_key,
        status="success",
        external_id=str(external_id) if external_id is not None else None,
        error_message=None,
    )
    slot.status = "published"
    variant.status = "published"
    db.add(attempt)
    db.commit()
    db.refresh(attempt)

    return {
        "idempotent_replay": False,
        "status": "published",
        "attempt_id": attempt.id,
        "external_id": attempt.external_id,
        "platform": target_platform,
        "idempotency_key": slot.idempotency_key,
        "preview": result.get("preview"),
    }