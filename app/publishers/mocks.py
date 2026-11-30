import hashlib
from app.publishers.base import SocialPublisher


class _BaseMockPublisher(SocialPublisher):
    def publish(self, content: str, idempotency_key: str) -> dict:
        digest = hashlib.sha256(f"{self.platform}:{idempotency_key}".encode("utf-8")).hexdigest()[:12]
        external_id = f"{self.platform}-{digest}"
        preview = f"[{self.platform} preview] {content}"
        return {
            "status": "published",
            "platform": self.platform,
            "external_id": external_id,
            "preview": preview,
            "error_message": None,
        }


class MockXPublisher(_BaseMockPublisher):
    platform = "mock_x"


class MockLinkedInPublisher(_BaseMockPublisher):
    platform = "mock_linkedin"