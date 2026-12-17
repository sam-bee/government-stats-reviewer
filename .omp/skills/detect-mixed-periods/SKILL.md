---
name: detect-mixed-periods
description: Consider a period mix when mismatches cluster in source order, values fit an adjacent period or a correction resolves only part of a discrepancy. Useful when comparable records span periods.
---

# Detect mixed reporting periods

**Which period fits?** Preserve original row numbers and order before filtering or joining.
Align comparable records by stable keys and check uniqueness. Compare all rows in scope, including
apparent passes, with the stated period and plausible adjacent periods. For each, count exact
matches and additional matches allowed by rounding. Compare signed differences.

**Where does the fit change?** For each alternative, classify rows with both comparisons
as matching the stated period only, the alternative only, both or neither.
Count each group. Keep missing returns, suppressed values and unmatched keys separate. Mark
unavailable comparisons as untested.

Trace runs in source order, showing gaps and exceptions. Cite exact rows and keys where adjacent
rows switch between exclusive matches. If ambiguous or missing rows intervene, give the range
between the last clear match and the next. A match to both cannot locate a switch.

**What explains the pattern?** Check reference dates, reporting lags and legitimate carry-forwards.
For balances, test whether adding independently reported net movement to the earlier value gives
the current closing balance. Count reconciliations and check residuals for transfers or adjustments.
For corrections in scope, compare available editions to identify resolved and remaining gaps.
Limit conclusions to the fields, periods and editions tested. A switch alone leaves the cause open.
