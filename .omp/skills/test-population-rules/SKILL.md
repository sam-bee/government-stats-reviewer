---
name: test-population-rules
description: Use when exclusions, changed identifiers or subgroup weights could explain a discrepancy. Skip when membership and weights are already verified.
---

# Test population rules

**Exclusions.** Suppose two rates divide totals of fixed row amounts `A` and `B` by the same
positive count. Let `a` be the first rate’s lower rounding limit and `b` the second’s upper
limit, both positive. Every valid selection needs `Σ(bA − aB) ≥ 0`. Maximise this sum by keeping
all required rows and only the optional rows with positive contributions. For rounded amounts,
use upper bounds for `A` and lower bounds for `B`. A negative maximum rules out every subset
under these assumptions. Passing leaves feasibility open.

**Weights.** Can one set of non-negative subgroup weights summing to one reproduce all the
proposed weighted means within rounding limits? Save feasible weights or show why no set
satisfies all constraints. Several solutions may fit.

**Zeroes.** Compare totals of another measure across positive, negative, exact zero and rounded
zero groups. Keep missing, suppressed and non-reporting records distinct.

**Identifiers.** Retain unmatched keys. Test a mapping for collisions and validate matches
against a field unused in matching.
