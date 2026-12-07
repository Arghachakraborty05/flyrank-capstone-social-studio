from datetime import datetime, timedelta, timezone

from app.database import Base, SessionLocal, engine
from app.models import Post, ScheduleSlot, Variant
from app.services.generator import build_variants_for_post


def seed_sample_data() -> dict:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        existing_post = (
            db.query(Post)
            .filter(Post.title == "Idempotent Publishing with Durable Workers")
            .first()
        )
        if existing_post:
            variants = db.query(Variant).filter(Variant.post_id == existing_post.id).all()
            return {
                "post_id": existing_post.id,
                "variant_ids": [v.id for v in variants],
                "seeded": False,
            }

        post = Post(
            source_type="markdown",
            source_url=None,
            title="Idempotent Publishing with Durable Workers",
            content=(
                "# Reliable Social Campaigns\n\n"
                "Retries and process restarts happen in real systems. Storing the post "
                "as a single source of truth, validating platform rules before review, "
                "and guarding publish attempts with idempotency keys prevents duplicate posts."
            ),
        )
        db.add(post)
        db.commit()
        db.refresh(post)

        generated = build_variants_for_post(
            title=post.title,
            stored_content=post.content,
            platforms=["telegram", "mock_x", "mock_linkedin"],
        )

        created_variants: list[Variant] = []
        for platform, text in generated.items():
            v = Variant(
                post_id=post.id,
                platform=platform,
                content=text,
                status="approved" if platform == "mock_x" else "draft",
            )
            db.add(v)
            created_variants.append(v)

        db.commit()
        for v in created_variants:
            db.refresh(v)

        approved_x = next(v for v in created_variants if v.platform == "mock_x")
        slot_time = (datetime.now(timezone.utc) + timedelta(minutes=2)).replace(microsecond=0)
        idem_key = f"variant-{approved_x.id}-slot-{slot_time.isoformat()}"
        existing_slot = (
            db.query(ScheduleSlot)
            .filter(ScheduleSlot.idempotency_key == idem_key)
            .first()
        )
        if not existing_slot:
            db.add(
                ScheduleSlot(
                    variant_id=approved_x.id,
                    scheduled_at=slot_time,
                    idempotency_key=idem_key,
                    status="scheduled",
                )
            )
            db.commit()

        return {
            "post_id": post.id,
            "variant_ids": [v.id for v in created_variants],
            "seeded": True,
        }
    finally:
        db.close()


if __name__ == "__main__":
    summary = seed_sample_data()
    print(summary)