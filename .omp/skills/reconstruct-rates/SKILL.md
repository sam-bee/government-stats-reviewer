---
name: reconstruct-rates
description: Infer missing inputs or investigate conflicting rates, counts and amounts. Skip measures without a simple numerator and denominator.
---

# Reconstruct published rates

Express rate `r` per unit. Given count `n`, the implied numerator is `r × n`. To estimate a component
omitted from the rate, sum `C − r × n` across disjoint groups with published amounts `C`.
Record how many components you searched and all matches within rounding bounds.

For rounding to nearest, let `h` be half the rate's rounding increment, also per unit.
With exact `C > 0` and `r > h`, counts lie between `C/(r+h)` and `C/(r−h)`. For rounded amounts,
substitute their lower and upper limits respectively. Apply tie rules and any whole-count requirement.

Intersect ranges for measures sharing a count. Where counts add, compare summed group bounds
with the total’s range. Disjoint ranges rule out changing counts alone.

A shared denominator cancels in rate ratios. Compare these with numerator ratios including and
excluding a disputed component. Try rounding before and after summing. Test hypotheses in a
control period or another breakdown and retain counterexamples.
