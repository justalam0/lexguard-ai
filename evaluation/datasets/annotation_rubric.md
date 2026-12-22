# LexGuard AI — Day 1 Risk Taxonomy & Annotation Rubric

**Prepared by:** Mohd Mehtab Alam

## 1. Split Policy
- Fixtures are split **by document** into `dev` and `test` before any model/rule tuning.
- Zero `doc_id` overlap is permitted between `dev` and `test`.
- All Day 1 fixtures are 100% synthetic (`contains_private_data: false`).

## 2. Categories Covered
- `rental` — Residential / commercial lease & leave-and-license agreements
- `employment` — Offer letters & service agreements
- `insurance` — Health insurance policy schedules

## 3. Initial Risk Taxonomy
| Type | Meaning | Example |
|---|---|---|
| `risk` | Clause imposing material financial, lock-in, or claim-loss exposure | 6–9 mo lock-in penalty, 90-day notice buyout, room-rent sub-limit |
| `ambiguity` | Vague or unilateral discretion clause | Landlord entry without notice, unilateral CTC changes |
| `missing_information` | Expected safeguard absent | Security deposit missing refund timeline |

## 4. Support Status Rubric (for Day 5+)
- `supported`: Grounded in real owner-scoped evidence ID with exact numbers/negations intact.
- `partially_supported`: Core claim supported, modifying exception/proviso requires review.
- `unsupported`: Fabricated ID, altered amount, conflicting negation, or mismatched quote (dropped).
- `abstained`: Insufficient document evidence to answer.
