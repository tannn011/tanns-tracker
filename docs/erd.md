# Tann's Tracker v2 — Entity Relationship Diagram

```mermaid
erDiagram
  COMPANY ||--o{ USER : employs
  COMPANY ||--o{ LICENCE : holds
  COMPANY ||--o{ QUOTA : allotted
  COMPANY ||--o{ BATCH : produces
  COMPANY ||--o{ TXN : owns
  AUTHORITY ||--o{ LICENCE : issues
  AUTHORITY ||--o{ QUOTA : allots
  LICENCE ||--o{ LICENCE_SUBSTANCE : covers
  LICENCE ||--o{ RENEWAL : renewed_by
  SUBSTANCE ||--o{ LICENCE_SUBSTANCE : listed_in
  SUBSTANCE ||--o{ QUOTA : limited_by
  SUBSTANCE ||--o{ BATCH : batched_as
  SUBSTANCE ||--o{ TXN : moved_as
  SUBSTANCE ||--o{ STOCK_LEDGER : balanced_by
  TXN ||--o{ STOCK_LEDGER : posts
  TXN ||--o{ RULE_RESULT : evaluated_by
  TXN ||--o{ FLAG : raises
  INSPECTION ||--o{ FLAG : raises
  USER ||--o{ NOTIFICATION : receives
  NOTIFICATION ||--o{ OUTBOX : dispatched_as
  USER ||--o{ AUDIT_LOG : acts_in
  USER ||--o{ REPORT_EXPORT : exports
  COMPANY ||--o| WHATSAPP_CONTACT : contact
  ALERT_FLAG {
    int scope_id
    string scope_type
    string threshold_key
  }
  SETTINGS {
    string key PK
    string value
  }
```

`TXN` has self-referential `references_txn_id` for Rule 15 ADJUSTMENT corrections, and
`counterparty_txn_id` for reciprocity pairing. `STOCK_LEDGER` stores opening, change and
closing for every movement and is never updated in place.
