import logging
import uuid
from decimal import Decimal
from typing import Any

import psycopg

logger = logging.getLogger(__name__)


def _is_uuid(val: str) -> bool:
    try:
        uuid.UUID(val)
    except ValueError:
        return False
    return True


def record_metering_event(db_url: str, event: dict[str, Any]) -> None:
    """Persist a provider metering event into Postgres metering_events."""
    run_id = str(event.get("run_id") or "")
    if not db_url or not _is_uuid(run_id):
        return
    try:
        with psycopg.connect(db_url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO metering_events (
                        run_id, tenant_id, ablation_arm, provider, model, router_tier,
                        step_number, fresh_input_tokens, cache_read_tokens,
                        cache_write_tokens, output_tokens, proxy_billed_usd,
                        latency_ms, breaker_tripped
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        run_id,
                        str(event.get("tenant_id") or "tenant_logistics_za"),
                        str(event.get("ablation_arm") or "arm4_groq_scout"),
                        str(event.get("provider") or "groq"),
                        str(event.get("model") or ""),
                        str(event.get("router_tier") or "tier1_scout"),
                        int(event.get("step_number") or 1),
                        int(event.get("fresh_input_tokens") or 0),
                        int(event.get("cache_read_tokens") or 0),
                        int(event.get("cache_write_tokens") or 0),
                        int(event.get("output_tokens") or 0),
                        Decimal(str(event.get("proxy_billed_usd") or "0")),
                        int(event.get("latency_ms") or 0),
                        bool(event.get("breaker_tripped", False)),
                    ),
                )
                cur.execute(
                    """
                    UPDATE disputes
                    SET ablation_arm = %s, updated_at = NOW()
                    WHERE run_id = %s
                    """,
                    (str(event.get("ablation_arm") or "arm4_groq_scout"), run_id),
                )
            conn.commit()
    except psycopg.Error:
        logger.warning(
            "Failed to persist metering_events row for run_id=%s",
            run_id,
            exc_info=True,
        )
