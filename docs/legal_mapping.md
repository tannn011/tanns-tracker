# Legal mapping (starting references — NOT legal advice)

> **Every row below must be verified against the current Gazette text before citing.**
> This is a B.Pharm academic research prototype using synthetic data. Where the exact rule
> number is uncertain, write **"clause to be confirmed"** rather than guessing.

| Feature | Legal source (starting reference) | Why it exists | Verification |
| --- | --- | --- | --- |
| Manufacture licence for narcotic drugs; consultation with Drugs Controller General (India) | NDPS Rules 1985, Rule 37; consultation under Rule 35 | Supports licence categories and issuing-authority checks | VERIFY against current Gazette text before citing |
| Import certificate and export authorisation | NDPS Rules 1985, Rules 53–59 (exact split between import certificate and export authorisation differs between sources — clause to be confirmed) | Supports IMPORT / EXPORT licence categories and counterparty rules | VERIFY against current Gazette text before citing |
| State-level control of psychotropic substance manufacture quota | NDPS Rules 1985, Rule 64(2) | Basis for per-substance annual quota allotment | VERIFY against current Gazette text before citing |
| Offences, penalties, small quantity and commercial quantity | NDPS Act 1985 (small/commercial quantity figures come from Gazette notifications, not from memory) | `substance.small_quantity` and `commercial_quantity` are seed data only | VERIFY against current Gazette text before citing |
| Controlled substances | NDPS (Controlled Substances) Order 1993 | Substance category `controlled_substance` | VERIFY against current Gazette text before citing |
| International estimates and statistical reporting | INCB conventions and forms (INCB.org) | Basis for INCB-style annual summary report | VERIFY against current Gazette text before citing |
| Records, attribution and data integrity | ALCOA+ principles (FDA data integrity guidance; WHO TRS 996 Annex 5) | Hash-chained append-only audit log and stock ledger | VERIFY against current Gazette text before citing |
| Electronic records and signatures | 21 CFR Part 11 (ecfr.gov, reference standard); Information Technology Act 2000 | Password re-entry e-signature with recorded meaning | VERIFY against current Gazette text before citing |
| CBN forms and issuing authority | CBN website (cbn.gov.in), Exim → Forms and RTI voluntary-disclosure pages | Licence categories, authority levels and demo form fields | VERIFY against current Gazette text before citing |

## Official sources to consult
- CBN: `cbn.gov.in` (Exim forms, Rules page, RTI disclosures)
- India Code: `indiacode.nic.in` (NDPS Act 1985, NDPS Rules 1985)
- Gazette notifications: `egazette.gov.in` (current small/commercial quantity thresholds)
- CDSCO: `cdsco.gov.in` (online licensing benchmark)
- INCB: `incb.org` (estimates and statistical reporting)
- Standards: FDA data integrity guidance, WHO TRS 996 Annex 5, `ecfr.gov` (21 CFR Part 11)

**Three warnings for the viva:** (1) verify every rule and form number from official text,
(2) use synthetic data only and say so on every page, (3) test with real people and fill in
the SUS evaluation sheet.
