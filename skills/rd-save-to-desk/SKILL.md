---
name: rd-save-to-desk
description: "Save what was found in this chat into the user's Research Desk: papers to the Library, ideas and summaries to Notes, text and references to a LaTeX paper. Use when the user asks to keep, save, file or add something."
metadata:
  source: Research Desk
---

# Save to the desk

- Papers: `mcp__research_desk__library_add` with the DOI or arXiv id (check with `mcp__research_desk__library_search` first to avoid duplicates).
- Notes: `mcp__research_desk__note_save` with a clear title, the content in Markdown (keep equations in LaTeX), and a folder if the user
  named one.
- A paper being written: find it with `mcp__research_desk__write_projects`; add references with `mcp__research_desk__write_add_reference` (it returns the
  \cite key) and text with `mcp__research_desk__write_add_text` (it is added before \end{document}; tell the user where).
Confirm what was saved, with titles and where to find it. Never delete or overwrite anything.
