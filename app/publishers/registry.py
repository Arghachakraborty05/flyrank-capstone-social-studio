import os
from app.publishers.base import SocialPublisher
from app.publishers.mocks import MockLinkedInPublisher, MockXPublisher
from app.publishers.telegram import TelegramPublisher


class PublisherRegistry:
    def __init__(self, adapters: dict[str, SocialPublisher] | None = None) -> None:
        self._adapters: dict[str, SocialPublisher] = dict(adapters) if adapters is not None else {}

    def register(self, key: str, adapter: SocialPublisher) -> None:
        self._adapters[key.strip().lower()] = adapter

    def resolve(self, target_key: str) -> SocialPublisher:
        normalized = target_key.strip().lower()
        if normalized not in self._adapters:
            raise KeyError(f"No publisher adapter registered for '{target_key}'.")
        return self._adapters[normalized]


def get_default_registry() -> PublisherRegistry:
    registry = PublisherRegistry()
    registry.register("telegram", TelegramPublisher())
    registry.register("mock_x", MockXPublisher())
    registry.register("mock_linkedin", MockLinkedInPublisher())
    return registry


def resolve_publisher_for_variant(
    variant_platform: str,
    override_adapter: str | None = None,
    registry: PublisherRegistry | None = None,
) -> SocialPublisher:
    active_registry = registry or get_default_registry()
    env_override = (os.getenv("PUBLISHER_DEFAULT_ADAPTER") or "").strip()
    chosen = (override_adapter or env_override or variant_platform).strip().lower()
    return active_registry.resolve(chosen)