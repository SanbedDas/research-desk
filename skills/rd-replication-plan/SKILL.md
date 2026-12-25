---
name: rd-replication-plan
description: "Plan how to reproduce a paper's key result: data, methods, parameters, checks. Use when asked to replicate, reproduce or re-implement a study."
metadata:
  source: Research Desk
---

# Replication plan

1. Identify the one or two key results (figure/table) worth reproducing and state them quantitatively.
2. Extract everything needed: data sources and versions, preprocessing, model or protocol, every parameter (with the
   page where it is stated), random seeds, software versions. Mark missing or ambiguous items.
3. Write the plan as steps with expected intermediate numbers, so a deviation is caught early.
4. Define success (tolerance) and the checks: sanity checks, a known limiting case, a sensitivity test.
5. Estimate effort and compute; list what to ask the authors.
If the user wants, start step 1 in code and report results against the paper's numbers.
