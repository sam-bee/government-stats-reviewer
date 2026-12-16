---
name: audit-public-statistics
description: Plan, reproduce, validate or review published statistical claims. Use for coverage checks, evidence records, negative findings and severity and confidence ratings.
---

# Audit public statistics

## Optional research methods

Skip all guides below if none fits. Open a useful one with `cat /skills/<name>/SKILL.md` in `audit_shell`.

- `reconstruct-rates` — a rate conflicts with its inputs or one is unknown.
- `detect-mixed-periods` — values may belong to another period you can check.
- `trace-discrepancies` — linked totals or equations disagree.
- `test-population-rules` — exclusions, identifiers or weights could explain a gap.
- `audit-revisions` — editions overlap on the same measure and period.
- `check-narrative-claims` — tables can test a statement or chart.

## Specify the check

Maintain a coverage ledger for the team. Give each claim a stable ID. List the edition, table or passage, period, population, proposed test, owner, status and evidence path. Include unavailable inputs and untested areas. Mark exploratory checks added after seeing results.

Give each assistant a bounded question, exact inputs, comparison rule, output path and completion test. Have each write a separate result. The researcher reconciles the ledger. For an independent check, withhold the first calculation, code and suspected answer.

## Reconstruct and test

- Link each claim to the acquisition record, document version, exact page or sheet and cell, and source rows or selection keys. Distinguish the original release from subsequent corrections.
- Reconstruct the expected result from the documented method and underlying records. A repeated value in a second publication only demonstrates consistency if both share the same calculation.
- Match units, geography, period, eligibility, definitions, weights and denominators. Check duplicate keys, join losses, overlapping totals, omissions and revisions. Decode missing and suppressed values before aggregation. Never silently replace them with zero.
- Compute at available precision, round at the documented stage and justify the tolerance before judging the difference. For rounded components, propagate the range of plausible inputs. A match within that range establishes compatibility only. Distinguish percentage points from percentage change.
- Preserve the exact inputs by reference, runnable steps or explicit arithmetic, relevant software versions, row counts, exclusions, intermediate totals and output. Record published value, reconstructed value and signed difference (reconstructed minus published), with units.

## Validate and classify

Recheck consequential discrepancies from the originals using another extraction or method. Investigate competing explanations, including release changes and transcription errors. For broad scans, report the number of comparisons and validate flagged cases on fresh evidence where possible. Record shared code, data and prior knowledge. Agreement between teams alone cannot establish correctness.

| Outcome | Required evidence |
|---|---|
| Negative finding | A completed test found no issue within its stated scope and precision. Name exactly what passed. |
| Explained difference | Cite the cause and show how it reconciles the values. |
| Candidate issue | The difference persists under the stated assumptions. Identify unresolved alternatives. |
| Verified issue | Direct evidence and an independent check establish the contradiction after plausible alternatives have been tested. |
| Inconclusive or untested | Record the failed attempt, missing evidence or gap and the next useful test. Exclude these from pass counts. |

## Report and revisit

Rate important findings on two separate axes and justify each with evidence.

- **Severity** measures impact. Use none for a passed check, low for a local defect with negligible effect, moderate for a material change to a component or comparison, high for a changed headline, direction or major interpretation, and unknown when impact cannot be bounded. Label potential impacts as conditional.
- **Confidence** measures support for the stated conclusion. Use low for ambiguous or incomplete evidence, moderate for reproducible evidence with a material uncertainty, and high for a conclusive check independently validated against primary evidence.

Reconcile the ledger against the brief, including every requested period. Revisit gaps, failed reproductions and a sample of passed checks. Link the final report to evidence by ID. State the tested and planned counts, unresolved limitations and strongest positive and negative results. Preserve superseded conclusions and reasons for changes. Avoid extrapolating beyond the tested claims.

## Guard against overstatement

- Test repeated identifiers before removing rows. Compare the full record, relevant period and historical
  columns separately. Name the fields that agree and differ. Recalculate the residual after any proposed
  adjustment. Never infer an error in another aggregate from repeated keys alone.
- Check that the numerator, denominator, population and edition are demonstrably comparable. A rate that
  fits one alternative numerator suggests a hypothesis. To establish the calculation actually used, seek
  release-specific methods or reproduce the eligible population. Do not extend a sample to a national series.
- Reconcile every claim of exact agreement against its exception count, rounding and scope. Separate a
  verified contradiction, likely mechanism and possible impact into claims with their own confidence.
  A discrepancy between published measures does not establish an accounting loss.

## Write for a human reader

Research teams keep only Markdown findings and reports in research-outcomes/. Use a descriptive title and a short
section for each finding, including negative findings. A good entry answers these questions in order.

1. **What did we find?** Give the outcome in one plain sentence naming the claim, period and population.
2. **How important and how certain?** Write severity and confidence in words. Justify each separately.
   A passed test has severity none within its scope. Missing evidence is inconclusive, never a pass.
3. **What shows it?** Give the exact release and locator, critical numbers, signed difference and tolerance.
   State a credible alternative explanation, limitation or next check.
4. **How can I check it?** Link to the script and evidence or show the complete short arithmetic.
   Research teams link to ../tools/ and ../misc-notes/<ID>/. The Reviewer links from /output/review.md
   to scripts, calculations and extracts in ../work/.

Use a short ranked summary in the draft and final report. Group related symptoms without adding them
together. Give passed checks their own section with the number tested and the limits of those tests.
