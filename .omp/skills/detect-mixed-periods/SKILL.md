---
name: detect-mixed-periods
description: Use when records may contain stale values or mix reporting periods. Skip if comparable data cover only one period.
---

# Detect mixed reporting periods

**Which period fits?** Align the whole series by stable identifier, preserving original row numbers.
Compare the stated period with plausible earlier and later periods on the same records. For each
candidate, count exact matches, additional matches allowed by rounding and unmatched identifiers.
Compare signed differences. Mark periods without a comparison series as untested.

**Where does the pattern change?** For two candidate periods, mark each comparable value as matching
the earlier period only, the later only, both or neither. In source order, look for runs and report
where they switch. Show gaps and exceptions. Matches to both can leave the boundary uncertain.

**Does the movement fit?** For balances, try adding the independently reported net change to each
suspected stale value. Compare with the current closing balance. Count reconciliations and inspect
remaining differences for transfers or adjustments. Even a clear switch leaves its cause open.
