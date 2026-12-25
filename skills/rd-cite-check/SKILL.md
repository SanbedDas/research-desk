---
name: rd-cite-check
description: "Check every citation and factual claim in a draft or answer against its source. Use when asked to verify references, check citations, or make sure claims are supported."
metadata:
  source: Research Desk
---

# Cite every claim

Goal: every factual claim rests on a source you actually checked, and every reference is real and correct.

1. List the claims and references in the text (file path, pasted text or the previous answer). Number them.
2. For each reference, call `mcp__research_desk__verify_citation` with its DOI, or with title, first author and year. Record the verdict:
   **verified**, **mismatch** (say what differs: title, year, authors, journal) or **not found**.
3. For each claim, open the cited source (`mcp__research_desk__paper_details`, the open-access link, or fetch the page) and quote the
   sentence that supports it. If you cannot open it, say so; never mark a claim supported from memory.
4. Report a table: claim · source · verdict · supporting quote (≤ 25 words) · fix.
5. Suggest corrected references (with DOIs) and flag claims that need a source or should be softened.

Rules: never invent a DOI, page number or quote. "Not verified" is an acceptable answer; a guess is not.
