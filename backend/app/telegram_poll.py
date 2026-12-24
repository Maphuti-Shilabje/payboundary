"""Zero-tunnel local Telegram long-polling bridge for PayBoundary development.

Usage:
    TELEGRAM_BOT_TOKEN=... TELEGRAM_WEBHOOK_SECRET=dev-telegram-secret \\
        uv run python -m backend.app.telegram_poll
"""

import asyncio
import logging
import os

import httpx

logger = logging.getLogger("payboundary.telegram_poll")


async def run_polling_bridge() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is required")
    secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "dev-telegram-secret").strip()
    api_base = os.environ.get("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    tg_base = f"https://api.telegram.org/bot{token}"

    offset: int | None = None
    async with httpx.AsyncClient(timeout=35.0) as client:
        # Remove any prior webhook so getUpdates succeeds.
        await client.post(f"{tg_base}/deleteWebhook", json={"drop_pending_updates": False})
        logger.info("Telegram polling bridge active -> %s/webhooks/telegram", api_base)

        while True:
            try:
                params: dict[str, int] = {"timeout": 25}
                if offset is not None:
                    params["offset"] = offset
                resp = await client.get(f"{tg_base}/getUpdates", params=params)
                resp.raise_for_status()
                updates = (resp.json() or {}).get("result") or []
                for upd in updates:
                    upd_id = upd.get("update_id")
                    if upd_id is not None:
                        offset = int(upd_id) + 1
                    fwd = await client.post(
                        f"{api_base}/webhooks/telegram",
                        json=upd,
                        headers={"X-Telegram-Bot-Api-Secret-Token": secret},
                    )
                    logger.info("Forwarded update_id=%s -> HTTP %s", upd_id, fwd.status_code)
            except (httpx.HTTPError, ValueError) as exc:
                logger.warning("Polling error: %s — retrying in 2s", exc)
                await asyncio.sleep(2.0)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    asyncio.run(run_polling_bridge())


if __name__ == "__main__":
    main()
