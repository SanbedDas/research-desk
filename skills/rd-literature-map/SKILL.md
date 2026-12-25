---
name: rd-literature-map
description: "Map the literature on a research question: key papers, schools of thought, methods, open problems. Use for 'what is known about', literature overviews, or finding where a gap is."
metadata:
  source: Research Desk
---

# Literature map

1. Restate the question in one line and pick 3–5 search phrasings (synonyms, older and newer terms).
2. Search several sources with `mcp__research_desk__scholarly_search` (OpenAlex for breadth, Semantic Scholar for influence, PubMed or
   Europe PMC for biomedicine, INSPIRE for high-energy physics). Also check the user's own papers with `mcp__research_desk__library_search`.
3. Follow the most-cited and the newest relevant papers one step with `mcp__research_desk__citations` (who cites them, what they cite).
4. Group papers into 3–6 strands (approach, method or claim). For each: 2–4 key papers with year and DOI, what they
   established, and where they disagree.
5. End with: open problems, the most promising gap for the user's profile, and 5 papers to read first.
6. Offer to save the map to Notes (`mcp__research_desk__note_save`, folder "Literature") and the key papers to the Library (`mcp__research_desk__library_add`).

Every paper you name must come from a tool result in this session, with its DOI or arXiv id.
