import hmac
from dataclasses import dataclass
from typing import Any

import httpx


@dataclass(frozen=True)
class InboundTelegramMessage:
    message_id: str
    chat_id: str
    sender_id: str
    text: str
    file_id: str | None = None
    mime_type: str | None = None
    filename: str | None = None


def verify_telegram_secret(
    secret_header: str | None,
    expected_secret: str,
) -> bool:
    """Verify X-Telegram-Bot-Api-Secret-Token header in constant time (fail-closed)."""
    if not expected_secret or not secret_header:
        return False
    return hmac.compare_digest(secret_header.strip(), expected_secret)


def parse_telegram_update(payload: dict[str, Any]) -> InboundTelegramMessage | None:
    """Extract text, photo, or PDF/document message from a Telegram Bot API Update."""
    update_id = payload.get("update_id")
    msg = payload.get("message") or payload.get("edited_message")
    if update_id is None or not isinstance(msg, dict):
        return None

    chat = msg.get("chat") or {}
    chat_id = str(chat.get("id") or "")
    if not chat_id:
        return None

    sender_id = str((msg.get("from") or {}).get("id") or chat_id)
    text = str(msg.get("text") or msg.get("caption") or "").strip()

    file_id: str | None = None
    mime_type: str | None = None
    filename: str | None = None

    doc = msg.get("document")
    photos = msg.get("photo")
    if isinstance(doc, dict) and doc.get("file_id"):
        file_id = str(doc["file_id"])
        mime_type = str(doc.get("mime_type") or "application/pdf")
        filename = str(doc.get("file_name") or "upload.pdf")
    elif isinstance(photos, list) and photos:
        largest = photos[-1]
        if isinstance(largest, dict) and largest.get("file_id"):
            file_id = str(largest["file_id"])
            mime_type = "image/jpeg"
            filename = f"photo_{update_id}.jpg"

    if not text and not file_id:
        return None

    return InboundTelegramMessage(
        message_id=f"tg:{update_id}",
        chat_id=chat_id,
        sender_id=sender_id,
        text=text,
        file_id=file_id,
        mime_type=mime_type,
        filename=filename,
    )


class TelegramClient:
    """Outbound Telegram Bot API client (no-op stub when bot token is unset)."""

    def __init__(
        self,
        *,
        bot_token: str = "",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._bot_token = bot_token
        self._transport = transport

    def _api_url(self, method: str) -> str:
        return f"https://api.telegram.org/bot{self._bot_token}/{method}"

    async def send_text(self, chat_id: str, body: str) -> dict[str, Any]:
        if not self._bot_token or not chat_id:
            return {"sent": False, "reason": "telegram_not_configured"}
        payload = {"chat_id": chat_id, "text": body[:4096]}
        async with httpx.AsyncClient(transport=self._transport, timeout=15.0) as client:
            resp = await client.post(self._api_url("sendMessage"), json=payload)
        return {"sent": resp.is_success, "status_code": resp.status_code}

    async def fetch_file(self, file_id: str, *, max_bytes: int = 10_485_760) -> bytes | None:
        if not self._bot_token or not file_id:
            return None
        async with httpx.AsyncClient(transport=self._transport, timeout=15.0) as client:
            meta = await client.get(self._api_url("getFile"), params={"file_id": file_id})
            if not meta.is_success:
                return None
            result = (meta.json() or {}).get("result") or {}
            file_path = result.get("file_path")
            file_size = int(result.get("file_size") or 0)
            if not file_path or file_size > max_bytes:
                return None
            dl_url = f"https://api.telegram.org/file/bot{self._bot_token}/{file_path}"
            raw = await client.get(dl_url)
            if not raw.is_success or len(raw.content) > max_bytes:
                return None
            return raw.content

    async def set_webhook(self, webhook_url: str, secret_token: str) -> dict[str, Any]:
        if not self._bot_token:
            return {"ok": False, "reason": "telegram_not_configured"}
        payload = {"url": webhook_url, "secret_token": secret_token}
        async with httpx.AsyncClient(transport=self._transport, timeout=15.0) as client:
            resp = await client.post(self._api_url("setWebhook"), json=payload)
        return {"ok": resp.is_success, "status_code": resp.status_code, "body": resp.text}
