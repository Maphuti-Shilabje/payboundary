import hashlib
import hmac
from dataclasses import dataclass
from typing import Any

import httpx


@dataclass(frozen=True)
class InboundWhatsAppMessage:
    message_id: str
    sender_msisdn: str
    text: str
    media_id: str | None = None
    mime_type: str | None = None
    filename: str | None = None


def verify_meta_signature(
    raw_body: bytes,
    signature_header: str | None,
    app_secret: str,
) -> bool:
    """Verify Meta X-Hub-Signature-256 HMAC header in constant time (fail-closed)."""
    if not app_secret or not signature_header or not signature_header.startswith("sha256="):
        return False
    expected_hex = hmac.new(
        app_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    provided_hex = signature_header[len("sha256=") :].strip().lower()
    return hmac.compare_digest(expected_hex, provided_hex)


def parse_whatsapp_payload(payload: dict[str, Any]) -> list[InboundWhatsAppMessage]:
    """Extract inbound text/image/document messages from a Meta WhatsApp webhook payload."""
    messages: list[InboundWhatsAppMessage] = []
    for entry in payload.get("entry") or ():
        for change in entry.get("changes") or ():
            value = change.get("value") or {}
            for msg in value.get("messages") or ():
                msg_id = str(msg.get("id") or "")
                sender = str(msg.get("from") or "")
                if not msg_id:
                    continue
                mtype = str(msg.get("type") or "text")
                text = ""
                media_id: str | None = None
                mime_type: str | None = None
                filename: str | None = None
                if mtype == "text":
                    text = str((msg.get("text") or {}).get("body") or "")
                elif mtype == "image":
                    img = msg.get("image") or {}
                    text = str(img.get("caption") or "")
                    media_id = img.get("id")
                    mime_type = img.get("mime_type") or "image/jpeg"
                elif mtype == "document":
                    doc = msg.get("document") or {}
                    text = str(doc.get("caption") or "")
                    media_id = doc.get("id")
                    mime_type = doc.get("mime_type") or "application/pdf"
                    filename = doc.get("filename") or "upload.pdf"
                messages.append(
                    InboundWhatsAppMessage(
                        message_id=msg_id,
                        sender_msisdn=sender,
                        text=text,
                        media_id=media_id,
                        mime_type=mime_type,
                        filename=filename,
                    )
                )
    return messages


class WhatsAppClient:
    """Outbound Meta WhatsApp Cloud API client (no-op stub when access token is unset)."""

    def __init__(
        self,
        *,
        access_token: str = "",
        phone_number_id: str = "",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._access_token = access_token
        self._phone_number_id = phone_number_id
        self._transport = transport

    async def send_text(self, to_msisdn: str, body: str) -> dict[str, Any]:
        if not self._access_token or not self._phone_number_id:
            return {"sent": False, "reason": "whatsapp_not_configured"}
        url = f"https://graph.facebook.com/v21.0/{self._phone_number_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "to": to_msisdn,
            "type": "text",
            "text": {"body": body[:4096]},
        }
        headers = {"Authorization": f"Bearer {self._access_token}"}
        async with httpx.AsyncClient(transport=self._transport, timeout=15.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
        return {"sent": resp.is_success, "status_code": resp.status_code}

    async def fetch_media(self, media_id: str) -> bytes | None:
        if not self._access_token or not media_id:
            return None
        headers = {"Authorization": f"Bearer {self._access_token}"}
        async with httpx.AsyncClient(transport=self._transport, timeout=15.0) as client:
            meta = await client.get(
                f"https://graph.facebook.com/v21.0/{media_id}",
                headers=headers,
            )
            if not meta.is_success:
                return None
            dl_url = meta.json().get("url")
            if not dl_url:
                return None
            raw = await client.get(dl_url, headers=headers)
            return raw.content if raw.is_success else None
