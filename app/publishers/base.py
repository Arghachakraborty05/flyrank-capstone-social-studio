from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class PublishResult:
    ok: bool
    platform: str
    external_id: str | None = None
    preview: str | None = None
    error_message: str | None = None


class SocialPublisher(ABC):
    platform: str

    @abstractmethod
    def publish(self, content: str, idempotency_key: str) -> dict:
        raise NotImplementedError