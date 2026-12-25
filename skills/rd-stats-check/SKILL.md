---
name: rd-stats-check
description: "Check the statistics in a paper or draft: tests, sample sizes, error bars, multiple comparisons, effect sizes. Use when asked whether the statistics or error analysis are sound."
metadata:
  source: Research Desk
---

# Statistics check

For each quantitative claim: what was measured, n (and what one unit is: cells, animals, experiments), the test used,
whether its assumptions hold (independence, normality, equal variance), the reported effect size and uncertainty,
and whether error bars are SD, SEM or CI (and say so if unstated).
Flag: pseudoreplication, p-hacking signs (many tests, one reported), missing multiple-comparison correction, n too
small for the claim (estimate power when possible), confusing significance with effect size, fits without residuals.
Where data are given, recompute a number or two in Python and show the code. End with a prioritised list of fixes.
