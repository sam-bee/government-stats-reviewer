---
name: check-narrative-claims
description: Use when prose or charts make claims that tables can test. Skip comparisons between tables alone.
---

# Check narrative claims against tables

Link each claim to its page, measure, comparison periods and source cells. Test direction, magnitude,
unit, share and qualifiers separately where relevant. For a rise from 40 to 45, “rose by five” agrees.
“Fell by five” gets the magnitude right and the direction wrong. “Rose every period” needs the
intervening values too.

If text extraction misses a chart label and `audit_shell` has a local renderer, save a crop with the
page number and crop coordinates. Record the period, axis, scale and legend alongside any transcription.
Treat the reading as provisional until someone checks it visually. If rendering is unavailable, flag
the page for visual review. Leave unreadable endpoints unknown.

For broad scans, keep claim-level results in `misc-notes/`. Report separate coverage counts for
numerical statements, qualitative claims and charts, identifying any charts you could not inspect.
