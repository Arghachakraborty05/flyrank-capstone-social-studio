import os
import requests
from app.publishers.base import SocialPublisher


class TelegramPublishError(RuntimeError):
    pass


class TelegramPublisher(SocialPublisher):
    platform = "telegram"

    def __init__(
        self,
        bot_token: str | None = None,
        chat_id: str | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.bot_token = (bot_token if bot_token is not None else os.getenv("TELEGRAM_BOT_TOKEN", "")).strip()
        self.chat_id = (chat_id if chat_id is not None else os.getenv("TELEGRAM_CHAT_ID", "")).strip()
        self.timeout = timeout

    def publish(self, content: str, idempotency_key: str) -> dict:
        if not self.bot_token or not self.chat_id:
            raise TelegramPublishError("Telegram publisher is missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID.")

        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        payload = {
            "chat_id": self.chat_id,
            "text": content,
        }

        try:
            response = requests.post(url, json=payload, timeout=self.timeout)
            response.raise_for_status()
            data = response.json()
        except requests.RequestException as exc:
            raise TelegramPublishError(f"Telegram request failed for key '{idempotency_key}'.") from exc
        except ValueError as exc:
            raise TelegramPublishError("Invalid JSON response from Telegram API.") from exc

        if not data.get("ok"):
            description = data.get("description", "Telegram API returned ok=false")
            raise TelegramPublishError(f"Telegram publish failed: {description}")

        message_id = (data.get("result") or {}).get("message_id")
        return {
            "status": "published",
            "platform": self.platform,
            "external_id": str(message_id) if message_id is not None else None,
            "preview": content,
            "error_message": None,
        }