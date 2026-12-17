---
name: test-population-rules
description: Consider exclusions, changed identifiers or weights when populations disagree or rates imply conflicting counts. Try a bound before a large subset search.
---

# Test population rules

**Could one rule explain all the affected measures?** Separate documented eligibility rules
from proposed changes. For a few candidate rules or subsets, it may be simplest to test
each one. Recompute counts, totals and rates together and keep the exceptions. A fit alone
cannot identify the rule used.

**Before a large subset search**, consider two rates formed by summing fixed row amounts
`A` and `B` over the same selected rows and dividing both totals by one positive count `n`.
Express both rates per unit. Let `a` be the first rate’s lower rounding limit and `b` the
second’s upper limit, both positive. Since `ΣA ≥ an` and `ΣB ≤ bn`, every valid selection
needs `Σ(bA − aB) ≥ 0`.

Bound this sum from above by counting every required row and only optional rows with
positive contributions. For rounded row amounts use upper bounds for `A` and lower bounds
for `B` before checking the signs. A strictly negative bound rules out every allowed subset
under these assumptions. A non-negative bound leaves feasibility open. Save the limits, row
counts, bound and assumptions so the result can be checked.

**Weights.** Can one set of non-negative subgroup weights summing to one reproduce all the
proposed weighted means within rounding limits? Save feasible weights or show why no set
satisfies all constraints. Several solutions may fit.

**Zeroes.** Compare totals of another measure across positive, negative, exact zero and rounded
zero groups. Keep missing, suppressed and non-reporting records distinct.

**Identifiers.** Retain unmatched keys. Test a mapping for collisions and validate matches
against a field unused in matching.
