-- Outbox vs ERP reconciliation check (must return zero rows).
SELECT
    o.tenant_id,
    o.idempotency_key,
    COUNT(a.adjustment_id) AS erp_write_count
FROM idempotency_outbox o
LEFT JOIN payroll_adjustments a
    ON a.tenant_id = o.tenant_id
   AND a.idempotency_key = o.idempotency_key
WHERE o.status = 'COMMITTED'
GROUP BY o.tenant_id, o.idempotency_key
HAVING COUNT(a.adjustment_id) <> 1;
