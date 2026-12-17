---
name: audit-public-statistics
description: Plan, reproduce, validate or review published statistical claims. Use for coverage checks, evidence records, negative findings and severity and confidence ratings.
---

# Audit public statistics

## Optional methods

Use this index when planning, when a result surprises you and when reviewing gaps.
Open a relevant guide with `cat /skills/<name>/SKILL.md` in `audit_shell`. Skip any or all.

- `trace-discrepancies` — Could subtotals or linked equations disagree even when the headline agrees?
- `audit-revisions` — Correction notice, replacement file, repeated prior period or changed baseline?
  Even one release may allow a partial check.
- `reconstruct-rates` — A rate conflicts with its inputs or implies an unexpected denominator.
- `test-population-rules` — Could exclusions, identifiers or weights explain a gap? For rates sharing
  a denominator, try bounding the effect before a large subset search.
- `detect-mixed-periods` — Mismatches cluster in source order, fit an adjacent period or persist
  after a partial correction. Keep original row numbers and look for a switch.
- `check-narrative-claims` — Tables can test prose, qualifiers or chart labels.

## Reconstruct the claim

Match edition, period, geography, definitions, units, eligibility, weights and denominator. Use the documented
method and original records. Publishing the same calculation twice shows consistency only.

Check join losses, omissions and overlaps. Keep missing and suppressed values distinct from zero. For
duplicate keys, compare full rows, current and historical fields before excluding anything. Show the
remaining gap after any adjustment. Repeated keys alone cannot prove a total is wrong.

Justify tolerance before judging results. Keep available precision and round at the documented stage.
Propagate rounding bounds through calculations. A fit shows compatibility only. An exact fit alone cannot establish
which numerator the publisher used. Distinguish percentage points from percentage change.

Cite the source page or cell and row selection. Save runnable steps or arithmetic, relevant software
versions, counts, exclusions and intermediate totals. Give both values and the signed difference
(reconstructed minus published) in stated units. Label exploratory tests. For scans, count comparisons
and exceptions. Validate leads on fresh evidence where possible. Recheck consequential gaps from
the originals by another method. Retain superseded results with reasons for corrections.

## Judge the evidence

- **Negative finding** — Name the completed test that passed, its scope and precision. Limit the claim to what was tested.
- **Explained difference** — Cite the cause and show the reconciliation.
- **Candidate issue** — State the persistent gap, assumptions and unresolved alternatives.
- **Verified issue** — Direct evidence and an independent check establish a contradiction after testing plausible alternatives.
- **Inconclusive or untested** — Identify failed attempts and gaps separately. Neither counts as a pass.

Judge the observation, cause and impact separately. Avoid double counting related effects. Justify both ratings.

- **Severity** — none for a pass, low for negligible impact, moderate for a material component or comparison
  change, high for a changed headline, direction or major interpretation, unknown if impact cannot be bounded.
  Mark potential effects as conditional.
- **Confidence** — low for ambiguous or incomplete evidence, moderate for reproducible results with material
  uncertainty, high for a conclusive check independently validated against primary evidence.
