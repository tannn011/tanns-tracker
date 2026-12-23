# Usability evaluation template (to be filled with real testers)

> Test with at least **one pharmacist** and **one regulatory person**. Record task times and
> let participants complete the SUS questionnaire without assistance. Synthetic data only.

## Participant
- Role / profession: ____________________  Date: ______________
- Experience with regulatory software: None / Some / Extensive
- Consent to use synthetic demo data: Yes / No

## Task-timing table
| # | Task | Time (s) | Completed? | Notes / errors |
|---|---|---|---|---|
| 1 | Sign in with Authority account and complete TOTP setup | | Y / N | |
| 2 | Find an expiring licence using the register filters | | Y / N | |
| 3 | Open a licence detail and read its covered substances | | Y / N | |
| 4 | Validate and record a transaction, then read the rule results | | Y / N | |
| 5 | Check the stock balance for that substance | | Y / N | |
| 6 | Find an open flag and resolve it with a note | | Y / N | |
| 7 | Submit/approve a renewal with an electronic signature | | Y / N | |
| 8 | Export a signed PDF and verify its hash on `/verify/<id>` | | Y / N | |
| 9 | Use global search (`/`) to find a batch number | | Y / N | |
| 10 | Explain a holder's risk score from the leaderboard breakdown | | Y / N | |

## System Usability Scale (SUS) — 10 questions
Scale: **1 = Strongly disagree, 2 = Disagree, 3 = Neutral, 4 = Agree, 5 = Strongly agree**

| # | Statement | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|---|
| 1 | I think that I would like to use this system frequently. | ☐ | ☐ | ☐ | ☐ | ☐ |
| 2 | I found the system unnecessarily complex. | ☐ | ☐ | ☐ | ☐ | ☐ |
| 3 | I thought the system was easy to use. | ☐ | ☐ | ☐ | ☐ | ☐ |
| 4 | I think that I would need the support of a technical person to use this system. | ☐ | ☐ | ☐ | ☐ | ☐ |
| 5 | I found the various functions in this system were well integrated. | ☐ | ☐ | ☐ | ☐ | ☐ |
| 6 | I thought there was too much inconsistency in this system. | ☐ | ☐ | ☐ | ☐ | ☐ |
| 7 | I would imagine that most people would learn to use this system very quickly. | ☐ | ☐ | ☐ | ☐ | ☐ |
| 8 | I found the system very cumbersome to use. | ☐ | ☐ | ☐ | ☐ | ☐ |
| 9 | I felt very confident using the system. | ☐ | ☐ | ☐ | ☐ | ☐ |
| 10 | I needed to learn a lot of things before I could get going with this system. | ☐ | ☐ | ☐ | ☐ | ☐ |

**SUS score:** for odd questions add (response − 1); for even questions add (5 − response);
multiply the total by 2.5 → score out of 100.

## Open feedback
- Most useful feature: ____________________________________________________
- Biggest confusion: ______________________________________________________
- Suggested improvement: __________________________________________________
