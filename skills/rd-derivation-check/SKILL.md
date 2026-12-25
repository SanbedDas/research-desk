---
name: rd-derivation-check
description: "Check a mathematical derivation step by step with SymPy, including units and limiting cases. Use when asked to verify an equation, a derivation or a calculation."
metadata:
  source: Research Desk
---

# Derivation check

1. Write each step of the derivation as a separate equation, with the assumptions it uses.
2. Verify each step symbolically in Python with SymPy (simplify the difference of both sides to zero, or show the
   counterexample). Run the code; show it and its output.
3. Check dimensions of every term (use sympy.physics.units or a manual dimension table).
4. Test limiting cases and a numerical spot check with random values.
5. Report: the first step that fails (if any), why, and the corrected result.
Do not claim a step is correct without running the check.
