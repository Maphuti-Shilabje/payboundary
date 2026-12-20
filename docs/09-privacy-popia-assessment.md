# 09 — POPIA Privacy Assessment

Status: Baselined (2026-12-20)
Owner: Maphuti
Upstream: [01-product-requirements.md](01-product-requirements.md), [02-software-requirements-spec.md](02-software-requirements-spec.md), [08-security-threat-model.md](08-security-threat-model.md)
Law: Protection of Personal Information Act 4 of 2013 (POPIA, South Africa)
Updated: 2026-12-20

PayBoundary handles sensitive payroll and HR records. This assessment documents what personal information is processed, how it is minimized and redacted before reaching external LLM providers, and how data-subject rights and cross-border transfers are handled.

Note: all demo and CI environments use strictly synthetic South African employee records—zero real employee PII enters the repo or test suites.

## 1. Personal information inventory

| Data element | Sensitivity | Where stored | Sent to external LLM? | Lawful basis (production) |
|---|---|---|---|---|
| SA ID number (13-digit) | High | Encrypted in `pii_vault` only | Never (replaced with token `<SA_ID_1>`) | Contractual / statutory payroll obligation (s11(1)(b)/(c)) |
| Bank account number | High | Encrypted in `pii_vault` only | Never (replaced with `<BANK_ACCT_1>`) | Contractual / statutory obligation |
| Phone number / WhatsApp MSISDN | Medium | Encrypted in `pii_vault` + webhook intake memory | Never (replaced with `<PHONE_1>`) | Consent / contract performance |
| Email address | Medium | Encrypted in `pii_vault` | Never (replaced with `<EMAIL_1>`) | Contract performance |
| Employee name | Medium | Tokenized as `full_name_token` in ERP mock | Never (replaced with `<EMP_NAME_1>`) | Contract performance |
| Employee ID (e.g., `EMP-1042`) | Low (pseudonymous) | `disputes`, `employees`, `mcp_audit_log` | Yes (scoped pseudonym needed for tool calls) | Legitimate interest / contract |
| Salary, OT hours, PAYE, UIF | High (financial) | `employees`, `payslips`, `payroll_adjustments` | Minimal numeric context only; final math runs locally in `engine/` | Statutory payroll compliance |
| Sick-note / medical details | Special personal info (s26) | Never parsed for diagnosis; routed to `ESCALATE_TO_HR` | Redacted / abstained | Explicit HR-only handling (s27) |

## 2. POPIA eight conditions mapping

| Condition | Implementation in PayBoundary |
|---|---|
| 1. Accountability | Named owner (Information Officer role in production); append-only audit trails across MCP, HITL, and HR escalations. |
| 2. Processing limitation | Data minimization: redact direct identifiers pre-LLM; refuse medical diagnosis and CCMA legal interpretation (`ESCALATE_TO_HR`). |
| 3. Purpose specification | Data collected solely to resolve the employee's payroll dispute and maintain statutory audit records. |
| 4. Further processing limitation | Dispute payloads are not used to train models or shared across tenants (`tenant_id` isolation). |
| 5. Information quality | Deterministic SARS/BCEA calculation engine, optimistic-lock `record_version` checks, clarification prompts instead of guessing missing IDs. |
| 6. Openness | Plain-language WhatsApp reply explains what rule applied, links the cited policy clause, and notifies when a case escalates to HR/manager. |
| 7. Security safeguards | TLS in transit, encrypted `pii_vault`, Ed25519 tokens, MCP policy proxy, HMAC webhook verification, 0 unredacted PII leaks in logs/traces. |
| 8. Data-subject participation | Documented access, correction, and deletion workflow (§5 below). |

## 3. Redaction and tokenization pipeline

Before any inbound text or OCR output reaches Pydantic AI, Anthropic/Groq, application logs, or Langfuse:
1. Regex + structured pattern detector scans for SA 13-digit ID numbers (with Luhn check), bank account formats (9–11 digit context patterns), SA phone numbers (`+27...`, `06/07/08...`), and emails.
2. Known employee names fetched for the active tenant are matched and replaced with deterministic per-run tokens (`<EMP_NAME_1>`).
3. Original values are encrypted and inserted into `pii_vault` (`tenant_id`, `run_id`, `purge_after`).
4. Tool outputs returning from the MCP server pass through the same redactor before returning to the probabilistic plane (FR-MCP-006).
5. Unit and integration tests assert zero raw SA IDs, bank accounts, or phone numbers appear in outbound metering-proxy payloads, stdout logs, or Langfuse spans (NFR-SEC-004).

## 4. Cross-border transfers (POPIA Section 72)

External inference calls send **redacted** text and images to Anthropic (US) and Groq (US, Arm 4 comparator). Before any production deployment with real South African employee data:
- Use commercial API tiers with contractual zero-data-retention / no-training-on-customer-data terms and signed Data Processing Agreements (DPAs).
- Verify adequate protection clauses under POPIA s72(1)(a) (binding agreement providing substantially similar safeguards to POPIA).
- Document that direct identifiers (`SA ID`, `bank_account_id`, `phone`, `email`, `full_name`) never leave South African-hosted storage unless explicitly authorized—and are not needed by the LLM.
- Self-hosted Langfuse keeps traces inside our own infrastructure rather than a third-party SaaS trace host.

## 5. Data-subject rights and incident response

- Access / export: operator queries `disputes`, `payroll_adjustments`, and `hitl_approvals` scoped strictly by `(tenant_id, employee_id)`.
- Correction: payroll corrections go through the deterministic engine + normal approval flow (immutable history preserved via compensating adjustments rather than silent overwrites).
- Deletion: `pii_vault` rows are hard-deleted after 90 days post-close or on valid deletion request; statutory adjustment rows remain retained in pseudonymized form for the 5-year payroll record window.
- Breach response (POPIA s22): if an unauthorized disclosure is detected (e.g., MCP `TENANT_SCOPE_DENIED` anomaly or unredacted PII alert), rotate caller/signing keys, freeze affected tenant tokens, preserve `mcp_audit_log` + Langfuse spans, and prepare regulator/data-subject notification timeline.
