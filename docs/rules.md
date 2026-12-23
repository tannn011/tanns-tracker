# Rule catalogue (`app/services/rules.py`)

Every rule returns a `Result(code, ok, message, severity, action)` where `action` is
`ALLOW`, `WARN`, `FLAG` or `BLOCK`. Results are stored on transactions in `rule_result`
and can be inspected on the transaction detail page.

| # | Code | Logic | Example |
|---|---|---|---|
| 1 | `LICENCE_VALID_AT_TXN` | Licence used (and counterparty licence, if given) must be `ACTIVE` on the transaction date (`status_engine.compute_status`). | SALE on 24 Dec 2026 against an EXPIRED licence → BLOCK. |
| 2 | `LICENCE_COVERS_SUBSTANCE` | `licence_substance` contains the substance for both licences. | Morphine entered on a licence covering only Codeine → BLOCK. |
| 3 | `COUNTERPARTY_CATEGORY` | Seller category must be compatible with the counterparty category (`COMPATIBLE` map). | MANUFACTURE selling to an unlicensed party → BLOCK. |
| 4 | `NO_NEGATIVE_STOCK` | `balance + delta >= 0`, where delta is positive for inbound types and negative for outbound. | 100 g on hand, sale of 200 g → BLOCK. |
| 5 | `QUOTA_80`, `QUOTA_100`, `QUOTA_EXCEEDED` | Cumulative outbound use / annual allotment: ≥80% warns, ≥100% flags, >100% blocks unless an Authority supplies an override reason (downgrades to FLAG). | 90% of 1000 g → WARN; 1000 g → FLAG; 1100 g → BLOCK. |
| 6 | `POSSESSION_LIMIT_EXCEEDED` | Projected closing stock above `licence_substance.possession_limit`. | Limit 500 g, projected 700 g → FLAG. |
| 7 | `RECIPROCITY_MISMATCH` | Reciprocity job: a CONFIRMED SALE must have a matching buyer PURCHASE (same substance and quantity) within `RECIPROCITY_WINDOW_DAYS` (7). | Unmatched sale older than 7 days → FLAG. |
| 8 | `STOCK_VARIANCE` | Auditor physical count differs from book stock by more than `VARIANCE_MAX_PCT` (5%). | Book 100 g, physical 130 g → 30% variance → FLAG. |
| 9 | `WASTAGE_HIGH` | Wastage/destruction exceeds `WASTAGE_MAX_PCT` (2%) of period throughput, or DESTRUCTION lacks `witness_by`. | 20 g wasted against 100 g receipts → FLAG. |
| 10 | `STRUCTURING_PATTERN` | ≥`STRUCTURING_MIN_COUNT` (3) entries between 90% and 100% of `STRUCTURING_THRESHOLD` within 7 days. | Three sales of 95 g under a 100 g threshold → FLAG. |
| 11 | `CIRCULAR_TRANSFER` | A→B→A movement of the same substance within `CIRCULAR_WINDOW_DAYS` (14). | Return from B to A on day 5 → FLAG. |
| 12 | `OFF_HOURS_ENTRY` | Weekend or outside `OFF_HOURS_START`–`OFF_HOURS_END` (06:00–20:00). | Entry at 02:00 Monday → LOW WARN. |
| 13 | `EXPIRY_ALERTS` | `expiry_job.run()` sends 90/60/30/7-day, expiry-day and daily overdue alerts; unacknowledged alerts escalate to Authority after `ESCALATION_HOURS` (72). | Licence with 7 days left → notification; no ack for 72 h → ESCALATION. |
| 14 | `RENEWAL_WINDOW` | Renewal workflow stages (SUBMITTED, SCRUTINY, QUERY_RAISED, QUERY_REPLIED, APPROVED, REJECTED); application after expiry is a risk factor. | Late renewal → +6 risk points. |
| 15 | Rule 15 (immutability) | `can_edit(txn)` rejects edits to `CONFIRMED` transactions; corrections use a new `ADJUSTMENT` with `references_txn_id` and `adjustment_reason`. | Editing a confirmed sale → blocked; new ADJUSTMENT with reason → allowed. |

## Risk score (`app/services/risk_service.py`)
Weights in `Config.RISK_WEIGHTS`: open flags (LOW 2, MEDIUM 5, HIGH 10, capped 40), quota
usage ≥80% (10), reciprocity mismatch (8 each, capped 20), wastage ratio (7), late renewal
(6 each, capped 12), inspection variance (9 each, capped 18). Total capped at 100.
Bands: **LOW 0–33**, **MEDIUM 34–66**, **HIGH 67–100**.
