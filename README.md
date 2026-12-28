<p align="center"><img src="assets/logo.png" alt="Research Desk logo: a magnifying glass with an orbit of linked nodes" width="160"></p>

# Research Desk

[![test](https://github.com/SanbedDas/research-desk/actions/workflows/test.yml/badge.svg)](https://github.com/SanbedDas/research-desk/actions/workflows/test.yml)
![macOS · Windows · Linux](https://img.shields.io/badge/runs%20on-macOS%20%C2%B7%20Windows%20%C2%B7%20Linux-5b7bc0)
![MIT licence](https://img.shields.io/badge/licence-MIT-3f8f7f)

### For the researchers.

**One desk for the whole research loop, on your own computer.** It reads the new literature and ranks it against
your questions, keeps your library, notes and equations, collects the talks and podcasts worth watching, and gives
you Feynman, a research agent with your desk as its tools, or local models that can search the web and the research
databases. It checks what an answer or a manuscript cites against the sources themselves, helps you choose a journal,
and lets you write the paper in LaTeX next to a live PDF, with references from Zotero or Mendeley. Everything you
collect stays on your machine. It runs on macOS, Windows and Linux.

**What makes it different is not how many AI tools it has.** It is that scientific discovery, evidence-grounded
analysis and manuscript writing happen in one workspace. A paper the feed finds can be saved, read, linked to a
research project, cited in the manuscript you are writing, and then checked against that same paper's text, all on
one desk. The parts that judge evidence (checking sources, matching quotes, linking equations across papers) use no AI,
so their findings can be traced back to the papers themselves.

![Writing a thesis in Research Desk: files and outline, LaTeX source, and the compiled PDF beside it](docs/screenshots/write-dark.jpg)

## Key features

**Know what to read next.** Home shows where every project stands and which papers are waiting; **Read PDF** opens one in
the desk's own reader. The feed ranks new papers from arXiv, bioRxiv and journals against your questions, and still works,
by your search terms, without any AI.

| Home | The feed |
|---|---|
| ![Home: active projects, papers waiting to be read, open questions and manuscripts](docs/screenshots/home.jpg) | ![The feed of new papers, each with its closeness to your questions and its DOI](docs/screenshots/desk.jpg) |

**Read, highlight and connect.** Highlight in four colours, send a passage to a note, and see a paper's contents, equations,
references and figures beside it. The library links papers by citations, notes, tags and shared equations.

| The PDF reader | The library |
|---|---|
| ![The reader: a selected sentence with the highlight menu, and the paper's notes in the side panel](docs/screenshots/reader.jpg) | ![The library with one paper open: tags, notes and its connections](docs/screenshots/library.jpg) |

**Keep the reasoning, not only the papers.** A project holds its question, hypotheses, results, methods and papers, linked
into a map. Notes take Markdown and LaTeX with a live preview.

| A research project's map | Notes |
|---|---|
| ![A project's map: results that support hypotheses, and the methods and papers they use](docs/screenshots/project.jpg) | ![A note in Markdown and LaTeX with its typeset preview](docs/screenshots/notes.jpg) |

**Write it beautifully.** A LaTeX and Typst editor with a live PDF, 63 templates and a **style library** with pictures: journal
papers, thesis books, lecture notes, dark pages, blueprint paper, old-book ornaments. Add your own `.sty`, `.cls` or `.zip`
to it. **Typewriter mode** gives you old
paper, key sounds and a lamp that follows your words.

| The style library | Typewriter mode |
|---|---|
| ![The style library: each LaTeX style shown by its first pages](docs/screenshots/templates.jpg) | ![Typewriter mode: aged paper, a typewriter face and a lamp under the line being typed](docs/screenshots/typewriter.jpg) |

**And also**

- **[Check sources](#check-are-the-sources-real-and-do-they-say-it)**: every reference looked up and every claim set beside the passage it cites, with no AI.
- **[Write together](#share-write-a-paper-together)**: share a paper with a short code, a synced folder or Git.
- **[Feynman and local models](#think-feynman-the-research-agent)**: a research agent with your desk as its tools, or a free model on your own computer.
- **[Add-ons](#add-ons-more-apps-in-the-desk)**: install more apps into the desk, such as Research Travel for conferences and trips.
- **Yours**: your files stay in folders you choose, on your computer.

<sub>The screenshots show a demo desk with classic papers. The paper in the reader is Burak and Fiete, [Accurate Path
Integration in Continuous Attractor Network Models of Grid Cells](https://doi.org/10.1371/journal.pcbi.1000291), PLoS
Computational Biology 2009, CC BY.</sub>

## Everything it does

| | |
|---|---|
| **[Logbook](#logbook-the-research-log)** | A dated research log in your words (log, idea, decision, result, question, blocker), each day beside what you did on the desk; entries with a project join its timeline |
| **[Inbox](#inbox-and-reading-queue)** | Everything new in one place, each dealt with once (queue, save or dismiss, from the keyboard if you like), and a reading queue in the order you will read |
| **[Home](#home-where-your-research-stands)** | One screen for where your research stands: active projects and their state, papers waiting to be read, manuscripts in progress, this week's important papers and the open questions of all your projects |
| **[Read](#read-a-feed-ranked-for-you)** | New papers from arXiv, bioRxiv, journals (OpenAlex) and people, labs, journals and topics you watch, ranked against your questions and projects, with daily or weekly briefings and trends |
| **[Note](#note-ideas-in-folders)** | Ideas in Markdown and LaTeX with a live preview, equations from your library, pasted images and web pages; export as PDF, Word or Markdown |
| **[Remember](#remember-research-projects-with-a-map-and-a-timeline)** | Each research project's question, hypotheses, claims, results, methods, assumptions and files, linked into a map with a dated timeline |
| **[Read papers](#read-papers-the-pdf-reader)** | A PDF reader for any library paper: its open copy found for you, highlights in four colours with notes, search, and a side panel with its contents, equations (linked to your other papers), references and figures |
| **[Graph](#knowledge-graph-your-desk-as-one-graph)** | Everything on the desk as one graph: papers, projects and their items, notes, equations, talks and manuscripts, linked by what the desk records; focus, find paths, and see what is loose |
| **[Keep](#keep-a-library-that-connects)** | A library with notes, `[[links]]`, a citation graph, "who cites this" on hover, and each paper's equations linked to the same or close forms in your other papers |
| **[Watch](#watch-talks-lectures-and-podcasts)** | Seminars, lectures and podcast episodes on your topics from YouTube and podcasts, checked weekly, played in the app, saved with notes into folders |
| **[Think](#think-feynman-the-research-agent)** | Feynman, a research agent with your desk and scholarly databases as tools, 14 research skills, live token and cost counts, chats sorted into folders; Feynman or chats on local models, with web search and the research databases |
| **[Collect](#collect-your-equations)** | Save equations from anywhere into a searchable library; export as `.tex`, or as PNG / SVG images in any colour with no background |
| **[Check](#check-are-the-sources-real-and-do-they-say-it)** | Every chat answer and every manuscript: each reference looked up, each claim shown next to the passage in the source, with no AI in the loop |
| **[Write](#write-papers-in-latex-or-typst)** | A LaTeX and Typst editor with 63 templates (21 of them styles for papers, theses and notes), five engines, SyncTeX, and references without BibTeX |
| **[Choose](#choose-a-journal)** | Find journals by field, publisher or name, with metrics, age and a summary, and see where papers like yours are published |
| **[Share](#share-write-a-paper-together)** | Co-write a paper with a short code, through a shared folder (Dropbox, OneDrive, Drive, iCloud) or Git; comments on lines; nothing is overwritten |
| **[Find](#find-search-everything-and-a-guide)** | ⌘K / Ctrl+K searches all of it from any page; a built-in guide explains every part |

A sidebar on every page takes you anywhere in one click, with **Back** and **Forward** at its top like a browser
(also ⌘[ and ⌘] in the Mac app, Alt+← and Alt+→ elsewhere), in groups (Discover, Research, Write); it folds to icons with
⌘\\ / Ctrl+\\ and becomes a bar along the bottom on a narrow window. The look is editorial: a warm, paper-like light
theme and a dark theme tuned for long reading, serif titles, hairline dividers rather than boxes. **Settings →
Appearance** picks the theme (light, dark or your computer's), the accent colour for each theme (a curated palette, a
colour picker or a HEX code) and how much accent the interface uses; every shade is derived from your colour and
adjusted until it is readable on that theme. Small motions, inspired by [Animate UI](https://animate-ui.com), join it up:
tabs and the sidebar's mark glide, pages fade into each other, a new theme opens in a circle. They can be turned off, and Home
can have contour lines, stars or dots behind its cards.

## How it works: what runs where

**Research Desk has no AI of its own, and most of it needs none.** Collecting papers, the library, journals and search
are plain programs that talk to public databases. A model is used only where you see one: the feed's ranking and
the chat, and Write's AI helper.

| Part | What does the work | What it contacts | Needs Feynman? | Needs an AI model? |
|---|---|---|---|---|
| Desk feed: new papers | Research Desk itself | arXiv, bioRxiv | No | No |
| Desk feed: ranking, "why it matters" | Feynman | your model provider | Yes | Yes |
| Library, DOIs, "cited by", BibTeX | Research Desk itself | Crossref, OpenAlex | No | No |
| Journals | Research Desk itself | OpenAlex, Wikidata, Wikipedia | No | No |
| Talks | Research Desk itself | YouTube, podcast feeds, Apple Podcasts search | No | No |
| ⌘K search, Notes, Equations | Research Desk itself | nothing: your own files | No | No |
| Check sources (chat answers, manuscripts) | Research Desk itself, no AI | Crossref, OpenAlex, arXiv, Europe PMC, open PDFs | No | No |
| Write: editor, compiling, references | Research Desk itself, a LaTeX engine | CTAN mirrors (for missing packages), Zotero if you connect it | No | No |
| Write: AI helper | Feynman | your model provider | Yes | Yes |
| Chat | Feynman or Ollama, below | depends on the kind of chat | Yes (see below) | Yes |

### The kinds of chat

| | Where the model runs | Web search | Scholarly databases | Your library, notes, papers | Can change things | Cost and privacy |
|---|---|---|---|---|---|---|
| **Feynman** | Your provider's servers (Claude, ChatGPT models, Gemini…), through **your own API key** | Yes | Yes, many | Yes, with the Research Desk tools installed | Writes files in its workspace; adds (never deletes) to your desk | Pay-as-you-go with your provider; your messages go to it |
| **Feynman · local** | This computer (Ollama) | Yes | Yes, many | Yes, with the Research Desk tools installed | Same as Feynman | Free; only its searches and page reads go out |
| **Ollama**, model can use tools | This computer | Yes | Yes: OpenAlex, Semantic Scholar, PubMed, Europe PMC, INSPIRE, Crossref | Yes, read-only | No | Free; only its searches go out |
| **Ollama**, model cannot use tools | This computer | No | The desk searches OpenAlex for each message and attaches what it finds | The desk searches your library and notes too | No | Free; only the desk's search words go out |

**Feynman** is the research agent: it plans, searches, reads PDFs, runs code and checks citations, in long multi-step
workflows (`/lit`, `/deepresearch`, `/review`…). Set it up once with `feynman setup` and an **API key** from a
provider (Gemini keys have a free tier).

> **Use an API key, not a subscription login.** Claude Pro / Max and ChatGPT Plus logins are meant for the companies'
> own apps. Anthropic's terms say Claude subscription sign-ins are not for third-party tools, and "Sign in with
> ChatGPT" is not a supported route for them, so set Feynman up with an API key: a separate, pay-as-you-go account,
> usually a few cents per question. To spend nothing, use a Gemini key's free tier or a local model.

**Feynman · local** runs the same agent on a model from [Ollama](https://ollama.com). It needs a model that can use
tools, and a large one does best: Feynman's workflows are long, and small models can lose track partway. Expect it to
be slower than a cloud model.

**Ollama chats** are for quick questions on a local model. Research Desk looks at what the model can do (Ollama reports
it) and connects it in one of two ways, shown next to the model picker:

- **🔧 web + databases**, for models that can use tools (Qwen 3, Llama 3.1 and later, Mistral, Gemma 4 and others). The
  model gets web search and page reading, and the desk's read-only research tools: scholarly search across OpenAlex,
  Semantic Scholar, PubMed, Europe PMC and INSPIRE, paper details, citations both ways, `verify_citation`, and search
  over your library, notes, equations and LaTeX papers. It decides when to search, and every search shows in the
  chat and the Activity panel. It cannot run commands, edit files or add to your desk.
- **📚 desk searches first**, for models that cannot (Gemma 3, many small models). Before each message, Research Desk
  picks the search words out of it, finds the most relevant papers in OpenAlex and the best matches in your library
  and notes, and attaches them. The model is told to cite only those, as [1], [2] with DOIs, and to say when they do
  not answer the question. The attached sources appear under your message. There is no web search in this mode.

Switch model in the middle of a chat and Research Desk reconnects it the right way, keeping the conversation. Both
are on by default; turn either off in **Chat → Instructions & models → Local models and the internet**. A local model
with both off answers only from what it learned in training, so check anything it cites.

### Behind the scenes

- **The server** is a small Python program (`desk.py`) on `127.0.0.1:8780`, reachable only from this computer. Every
  page talks to it.
- **Every chat runs on Pi**, the agent engine inside Feynman, one process per open chat. That is why even Ollama
  chats need Feynman installed (no account or key needed for those).
  - Feynman chats use Feynman's own settings (`~/.feynman/agent`): your provider sign-ins, its tools and skills.
  - Ollama chats use a separate settings folder, `~/.research-desk/agent-local`. It holds only your local models,
    the tools listed above and no sign-ins, so a local chat cannot reach a cloud model or any tool you were not told
    about.
- **Web search for local models** is [pi-web-access](https://github.com/nicobailon/pi-web-access), which ships with
  Feynman. It needs no key: it uses Exa's free search, with DuckDuckGo as a fallback, and returns plain results (no
  pop-up windows, no extra model calls). Add your own search keys in `~/.research-desk/agent-local/web-search.json` if
  you want another provider.
- **The desk's research tools** are a small server, `deskmcp.py`, that the chat engine starts over the Model Context
  Protocol (MCP). Feynman gets the full set when you install it from Chat → Skills (including adding to your desk);
  local models get the read-only part.
- **The searches attached for models without tools** come from `grounding.py`: the same search the ⌘K palette uses
  for your library and notes, and an OpenAlex query for papers that share the most words with your message.
- **Your files** live in one main folder, `~/Documents/Research Desk` by default (Settings → Your files; `storage.py`),
  with a folder per kind that can each be moved: `Write/` (your LaTeX projects, one folder each), `Library PDFs/`
  (the PDFs the desk saved, as `Author Year - Title.pdf`), `Research projects/`, readable copies in `Equations/`
  (.tex), `Notes/`, `Logbook/`, `Summaries/` and `Chats/` (Markdown, rewritten within a minute of a change; edited
  copies and your own files are left alone), and `Backups/` (a daily copy of the database, 14 kept). If macOS keeps
  the desk out of Documents, it uses `~/Research Desk`. `locations.json` remembers which folder belongs to which project.
- **The desk's own data** lives in `~/.research-desk`: the database (`desk.sqlite3`: papers, notes, equations, journals, talks,
  folders, the records and texts used by checks), `config.json`, the images in your
  notes (`note-files/`), the local chats (`chats/`) and the local models' settings (`agent-local/`). Feynman's chats are in `~/.feynman/sessions`, shared with
  the `feynman` terminal app.

### What you can see

**Nothing happens out of sight.** Every reply shows the tokens it used and what it cost (as the provider reports it);
local models show their tokens at no cost. The top bar shows the chat's running total and how full the model's context
window is. The **Activity** panel lists, live, each call to the model (with its tokens and cost), each tool the model
runs with its input and result, and what Research Desk attached to your message. **Sources** lists every page and paper
the chat opened or found, and **Usage** breaks the totals down (input, output, cached) with the model's price. Before a
long research workflow, the chat tells you the likely token range and cost; the count under "Working" is live and
**Stop** ends it at any time. The first message of a chat says how much context Research Desk added (your profile,
instructions, project files); nothing else is sent unless you ask.

## Quick start

```bash
git clone https://github.com/SanbedDas/research-desk.git
cd research-desk
./install.sh                                            # macOS and Linux
```

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1    # Windows, in the cloned folder
```

The installer sets up the app in `~/.research-desk`, starts its local server and opens the window. A first-run dialog
asks about your field and current questions: **pick one of twelve fields** to fill in the arXiv and bioRxiv
categories, example keywords and that field's lecture channels, then make the keywords your own (or load a fictional
example researcher to look around). Nothing from anyone else's field is preloaded. Your data stays when you update.

**Updating:** *Settings → Updates → Look for updates*, then **Update now**. The new version is tried on your computer before it
replaces the old one, and the old one comes back if anything goes wrong. (Versions before 0.64 update by running the installer
again from a fresh copy of this repository: `git pull && ./install.sh`.)

For the AI features, install [Feynman](https://github.com/companion-inc/feynman), the research agent the chat, reports,
ranking runs on, and sign it in with an API key (see [Requirements](#requirements)). Without it the desk still works:
the feed is ranked by your keywords instead, and Talks, Library, Notes, Write and Journals need no AI. New here? Open the
**Guide** in any page's toolbar, or press ⌘K / Ctrl+K and type what you are looking for.

---

## Inbox and reading queue

**Inbox** (first under Discover in the sidebar, with the number waiting) gathers what is new and not dealt with yet:
papers from the feed, peers, topics and Radar in the last two weeks (closest to your questions first, grouped by day),
new talks and episodes on your topics, and the AI suggestions and discoveries waiting in your Research projects.

- Deal with each once: **Queue** (to read; it joins your library), **Save** (keep it, unqueued) or **Dismiss** (a
  dismissed paper teaches the feed's ranking, as *Not for me* does). **Read** opens it in the reader straight away.
- From the keyboard: **j** and **k** move, **q** queue, **s** save, **x** dismiss, **Enter** read, **o** open the
  paper's page, **u** undo.
- The **reading queue**, beside it, is the papers you mean to read, in your order: drag to reorder, **↑** to the
  top, **Read** opens the reader, **✓** marks it read and takes it out. **Queue** in the reader and on a Library
  paper adds to it too, and Home's *Waiting to be read* lists the queue first.

## Logbook: the research log

**Logbook** (under Write in the sidebar; called Journal before 0.55) is a dated log of your research in your own words. Write what you did and
press **Add to log** (or ⌘Enter); Markdown and $math$ work. If an entry belongs to a Research project, choose it: the
entry then also appears on that project's timeline, and stays in step if you edit or delete it. Each day also shows **On the desk**: what you did that day, read from the desk's own
records with no AI (highlights, notes written, project changes, writing, papers added, talks saved), each a link.
A month calendar marks the days with entries; search covers every entry; export a week, a month or everything as
Markdown.

## Home: where your research stands

Research Desk opens on **Home**, one screen that brings the activities together, each linking to its page:

- **Active research**: each active project's question, its open questions, hypotheses still to test or already
  supported, results, papers, AI suggestions waiting for review, and the last thing that changed.
- **Waiting to be read**: library papers you have not marked read, with *Reading now* first. **Read PDF** opens one in the
  reader; its title shows it in the Library. Mark one read, or as
  the one you are reading, from here.
- **Important this week**: papers from the last seven days ranked close to your questions or with a method you
  could use, with the reason. *To read* puts one in your library.
- **Manuscripts in progress**: your Write projects, when each was last edited and whether its PDF is up to date.
- **Open questions**: the open questions of all your active projects; mark one answered from here.

Home reads only your own desk: nothing is fetched and no AI is used. The feed itself is one click away, under **Desk**.

## Read: a feed ranked for you

New papers from arXiv, bioRxiv and the people you follow are fetched on a schedule and scored against your profile and
current questions, each with a one-line reason, and marked when it uses a method you could borrow. Topics you add are searched for four weeks; peers you follow have their new papers tagged.
The Desk shows one tab at a time, **Feed, Radar, Peers, Topics, My research** (Alt+1 to Alt+5), with counts of
what is waiting. Every paper shows its DOI, with a link and a copy button.

**Peers: the person, not just the name.** Each peer is tied to their OpenAlex record (with ORCID), chosen from the
papers on your desk (those you wrote together count most) or by you (**Choose which …**). Every paper under their name
is checked: OpenAlex links it to them, you are a co-author, or it shares co-authors with their confirmed papers. A paper
by another researcher with the same name (their own ORCID, other fields) is left out and listed under **Not them**;
one nothing settles asks **Is this them? Yes / No**, and your answer is final. **All their papers** lists their whole
record from OpenAlex (journals and preprints, every field), back to the year **Recent means** is set to.

**Radar.** Beyond arXiv and bioRxiv, the feed also reads [OpenAlex](https://openalex.org) (which indexes Crossref):
journal papers for your search terms, and the new works of the **institutions and labs, journals and research topics
you watch** (people stay in Peers). Every candidate is ranked against your profile *and your active Research
projects*; a paper that bears on a project is tagged ◆ with it, and *Add to a Research project* in any paper's menu
puts it there. A **briefing**, daily or weekly (by button, or automatically after a refresh), says what is new and why
it matters: for each highlight, what the paper **reports** (its sentence from the abstract is checked word for word)
apart from **why it matters** (the model's reading, marked AI), plus themes, new methods and connections across fields.
**Trends** count the works per year on each search term and watched topic in OpenAlex, with no AI.

![The Desk: the feed, one tab at a time, every paper with its DOI](docs/screenshots/desk.jpg)

## Note: ideas, in folders

**Notes**, its own page in the sidebar, is for ideas before they slip away (Alt+N on the Desk starts one): Markdown and LaTeX, tags, pins, search across every folder, and autosave.

- **Write with a live preview.** *Edit*, *Split* (text and typeset preview side by side) or *Preview*. The toolbar adds
  bold, italics, headings, lists, quotes, links, tables and code; **x²** wraps an inline equation in `$…$` and **∑**
  starts a display equation in `$$…$$` (⌘E and ⌘⇧E). **From library** inserts an equation you saved on the Equations
  page.
- **Typewriter mode** (⌘⌥4, also in Write): old paper, key sounds, and a lamp under the page that follows the type, with
  sliders for volume and brightness, and glow size and warmth under ▾.
- **Images.** Paste a screenshot, drop a file or pick one with **🖼 Image**. Each image is kept with the note on your
  computer (`~/.research-desk/note-files/`) and deleted with it.
- **Paste from anywhere.** Text copied from a web page, Word or Google Docs becomes Markdown: headings, emphasis, links,
  lists, tables and code. Equations come over as LaTeX where the page kept it (Wikipedia, KaTeX, MathJax, MathML), and
  pictures in the pasted text are copied into the note. Hold ⇧ while pasting to keep plain text.
- **Export** a note as **PDF** (typeset by the LaTeX engine Write uses, with real equations; a damaged image is left out
  rather than stopping the PDF), **Word** (with [Pandoc](https://pandoc.org) installed, equations become editable Word
  equations; without it a built-in writer keeps the layout and writes equations as LaTeX) or **Markdown** (a .zip with
  an images folder when the note has pictures). Sort notes into **folders**: drag a note onto a folder or pick one from the menu beside its
title; deleting a folder keeps its notes. *Ask Feynman* turns a note into a research chat, and *Save to notes* in a
chat keeps the conversation here. Alt+N starts a new note from anywhere on the Desk.

![Notes in folders, with a typeset preview](docs/screenshots/notes.jpg)

## Me: your research profile

**Desk → My research** is your own profile, like Google Scholar's: your papers with
their citations, your total citations, h-index and i10-index (all time and for the last five years), citations per
year, your topics, ORCID and co-authors. Search for your name once and tick your record on
[OpenAlex](https://openalex.org); Google Scholar cannot be read by other apps, so the counts are OpenAlex's.

OpenAlex sometimes leaves a paper unlinked to its author or splits one person into several records, so the page
lists **works that carry your name** but are not on your record, for you to confirm with *Mine* or *Not mine*. Add
anything else by DOI or arXiv id, hide what is not yours, and add your papers to your library in one click. A preprint
and its published version count as one paper, with their citations added. **BibTeX** and **Publication list** export
your papers for a CV.

## Remember: research projects, with a map and a timeline

**Research** in the sidebar keeps each line of research in one place, so that in a month (or a year) you can see what
you asked, what you found, why you believed it and what you already tried. You write everything in it yourself:
nothing is generated, so nothing is invented.

- **The question and the hypothesis** head the project.
- **Items**, each of a kind: open question, hypothesis, claim, result, method, assumption, concept or equation, with
  details in Markdown and LaTeX. **From the desk…** brings in a paper, note, equation, talk, chat or Write project you
  already have.
- **Links** between items: *supports*, *contradicts*, *uses*, *is derived from*, *tests*, *assumes*, *states*,
  *answers*, *is related to*. The **Map** draws the project as a graph, with support in green and contradiction in red.
  Hypotheses and claims carry a status (open, supported, refuted, unsure); questions are open or answered.
- **Timeline**: every addition, link and change of status is recorded with its date, and you log what you tried,
  decided or found, with an earlier date if it happened before. Milestones stand out.
- **Files**: each project has a folder for its code, parameters, outputs and figures: a folder you already work in,
  or one Research Desk makes. Drop files in to copy them there. The desk lists and opens them, and never changes or
  deletes them; add the ones that matter to the project and link them (this script *tests* that hypothesis).
- **Discuss in Chat** opens a chat that is given the project first; chats with tools can also read your projects
  themselves (`research_projects`, `research_project`). **Export .md** saves the whole project as Markdown.

**Suggestions from a paper** (optional, uses AI). **Suggest from a paper…** on the Items tab, or **Suggest items** on a
paper, has a model read the paper's open text (arXiv, an open-access PDF or Europe PMC; else the abstract) with the
project's question in mind. It proposes claims, results, methods, assumptions, concepts, equations and open
questions, each with a quote. Research Desk then looks for every quote in the paper itself, without AI, and the
**Suggestions** tab shows you the passage it found there, with the quoted words highlighted:

| Verdict | What it means |
|---|---|
| Quote found word for word | The quoted words are in the paper (letters and digits compared, so line breaks and ligatures do not matter) |
| Close passage found | The quote is not word for word, but a passage has most of its terms; read it to judge |
| Quote not in the paper | Nothing comes close: the model probably invented it. These are set apart, folded away |

Nothing joins the project until you **Accept** it (after editing its wording or kind if you like). An accepted item
keeps the paper's passage and is linked to the paper (*the paper states this*). A word-for-word quote proves the paper
says those words; whether the item's one-line summary is fair is still yours to judge. It uses the model set for the
app's AI helpers, through Feynman, and the paper's text goes to that model.

**Weak points** (a project tab) shows where a project is weak, from what it records, without AI:

- **From your links** (no AI, always there): recorded contradictions not yet settled; hypotheses with evidence both
  ways, or with none linked; a status (supported, refuted) with no evidence linked to back it; assumptions that other
  items rest on but nothing supports; refuted items that others still use; open questions nothing answers; results
  tied to no hypothesis; items linked to nothing. These are facts about what you recorded.

## Keep: a library that connects

Papers you read, mark useful or save land in your library, with tags, Markdown notes and `[[links]]` between papers.
The graph shows how they connect: citations (from OpenAlex), shared authors, note links and tags. Rest the pointer on
any paper title, anywhere in the app, to see who cites it, and add any of those papers in one click. Export everything
as BibTeX, DOIs included. arXiv papers carry the journal DOI when arXiv knows it, else arXiv's own
`10.48550/arXiv.<id>`.

**How a paper is cited.** **How it's cited** on a Library paper (or **Cited by…** in the reader) shows the
sentences in which other papers cite it. OpenAlex gives the papers that cite it; the 40 most-cited open-access ones
are read, and in each, without AI, the paper is found in the reference list (by DOI, title words, or first author with
year and a co-author or article number, as physics journals cite without titles), every in-text citation of it is
located ([12], [10–14], (61), Smith et al. 2014…), and the sentence is kept with its page. Each sentence is labelled
**supporting**, **contrasting**, **uses its method** or **mentions** by its cue words, shown under the label so you
can judge it. Filter by label, search the sentences, and add a citing paper to your library in one click. Each citing
paper is read once and kept.

**Equations across papers.** Reading a paper and meeting an equation, you can see where else it appears in your
library. Open a paper on arXiv and its panel lists its equations, read from the paper's own LaTeX source. Each is
compared with the equations of your other library papers, and the matches are shown with the paper, its date, the
equation and the sentence before it:

- **Same form**, **Close form** (the same equation with terms added or changed: *it also has* $\zeta$, *it lacks*
  $\lambda$) or **Shares terms**, with the similarity;
- **Earlier** or **later**, and whether one paper cites the other, from OpenAlex;
- **Earliest in your library**: the oldest paper in your library with that form, for example the paper that
  introduced Active Model B, when you are reading Active Model B+ (which modified it).

No AI: the LaTeX is normalised (labels, spacing, fonts and each paper's own macros removed) and compared piece by
piece, rarer pieces counting more. A match is a lead to read, not proof that one paper built on another, and "earliest
in your library" is not necessarily the first paper ever. **Read the other papers** in a paper's panel reads the
equations of your whole library, one paper every few seconds as arXiv asks. Only papers on arXiv can be read, since
arXiv is where the LaTeX source is open. On the Equations page, any saved equation shows the same matches.

| | |
|---|---|
| ![Library graph on a timeline: arrows from each paper to the papers it cites](docs/screenshots/library-graph.jpg) | ![A library paper open beside the list, with its notes and connections](docs/screenshots/library.jpg) |

## Read papers: the PDF reader

**Read** on any Library paper (or on Home, under *Waiting to be read*) opens it in the reader. Research Desk finds
the paper's open PDF itself, arXiv first, then the open-access copies OpenAlex lists, and keeps it in your desk
folder; paywalled pages are never fetched. For a paper with no open copy, add the PDF from your computer.

**PDFs you downloaded.** **Library → PDFs** lists the newest PDFs in your Downloads folder (add other folders
there), and **Read** opens any of them. **Open a PDF…**, or dropping a PDF on the Library or the reader, does the same
for any file. On a Mac, **Open With → Research Desk** in Finder (or dropping a PDF on the Dock icon) opens it straight
in the reader; Research Desk is offered as a PDF viewer without replacing Preview as the default. Each PDF goes
into your library as its paper: the arXiv id or DOI on its first pages is looked up, and accepted only when that
record's title is on those pages; otherwise the PDF keeps its own title. Opening the same file again returns to the
same paper and its highlights, and a paper that already has its PDF keeps it, so highlights never shift.

- **Reading**: the pages large in the middle, page number and zoom (Fit, − and +), ← and → to turn pages, ⌘F to
  search the whole paper. In the dark theme, **Dark pages** inverts the pages for reading at night. The reader
  remembers where you were in each paper.
- **Highlights and notes**: select text to highlight it in yellow, green, blue or pink, add a note, copy it with its
  page, or search for it. Click a highlight to write or change its note. **Notes** in the side panel lists them all
  by page; copy them as Markdown or download a `.md` file.
- **Highlights into your notes and projects**: **Send to → Note…** puts the passage into a new note or one you have,
  and **Send to → Research project…** makes it an item of a project (a claim, result, method, assumption, open
  question, hypothesis, concept, equation or note). Either way the passage carries a link, *Author et al., year,
  p. N*, that opens the reader at that exact highlight; the highlight shows where it went. **Save all as a note**
  makes one note of every highlight in the paper.
- **Contents**: the PDF's own table of contents, or its pages.
- **Equations**: the paper's equations from its LaTeX source (on arXiv), each with the page it is on and the same
  or close forms in your other library papers (see *Equations across papers*); open those papers from here.
- **References**: what the paper cites, from OpenAlex, oldest first, with those in your library marked. Read one, or
  add it to your library in one click.
- **Figures**: the figures and tables, found by their captions; click one to go to its page.

No AI is used in the reader. The side panel can be widened by dragging its edge, and hidden with ⌘. / Ctrl+.

## Knowledge graph: your desk as one graph

**Graph** (under Research) draws everything you keep as one graph: library papers, research projects and their
questions, hypotheses, claims and results, notes, saved equations and talks, manuscripts in Write, review collections,
topics and the people you follow. The links come only from what the desk records, never from AI: citations between
papers, `[[links]]`, project items and their typed links (supports, contradicts, tests…), highlights you sent to a
note or a project, notes that quote a paper, equations saved from a paper or shared by two papers, the papers a
manuscript's `.bib` cites, the papers in a review, tags and topics.

**Main findings at a glance.** Select a paper and press **Summarise with Feynman**: Feynman reads its open full text
(else the abstract, else the PDF in your folder, which goes only to a local model unless you allow otherwise in
Settings → Private files) and lists the paper's main findings in a few points. Every point comes with a quote that is
looked up in the paper without AI (✓ word for word, ≈ close; click for the passage and page); a point whose quote is
not in the paper is set aside. The points are kept for next time, and show when you hover the paper. Right-click a
node for Summarise with Feynman, Connected papers, Open, Read and Path; right-click empty space to deselect.

- Click a node for its links, grouped by kind ("cites", "cited by", "part of"…); double-click opens it.
- **Neighbours** and **Two steps** show only what is around the selected node; tick kinds on and off.
- **Path…** finds the shortest chain between two things: a project, the claim from a paper, the review that cites it…
- The panel lists what the graph shows: the **most connected** things, **open questions with nothing linked**,
  **bridges** (papers two projects share) and **papers not yet in your work** (in no project, note, review or
  manuscript).

## Watch: talks, lectures and podcasts

**Talks** brings seminars, lectures and podcast episodes from many places into one list. Every install starts with
general science channels and podcasts (Simons Foundation, Santa Fe Institute, the Royal Institution, MIT
OpenCourseWare, TED, the Alda Center; Quanta, The Joy of Why, Nature, Science, COMPLEXITY). **Choose your field** at
set-up (or in Talks › Sources) and it adds that field's lecture channels and podcasts: twelve fields are ready, from
condensed matter, astronomy and chemistry to cell biology, neuroscience, ecology, AI, mathematics and medicine (all in
`fields.json`; add your own). Once a week the scheduled refresh reads their feeds and keeps what is on your topics,
and a notification says how many are new.

- **Your topics, with no AI**: an item is kept when its title (counted double) and description name your topics.
  They start from your set-up: one topic per search term, plus the chosen field's topics and a general "giving talks"
  topic. Edit them under **Talks › Sources › Your topics** (or **Fill from my research profile**).
- **Watch and listen on the page**: YouTube talks play in the detail panel, podcast episodes from their feed.
- **Saved**: ☆ anything, or paste any link; a status (to watch, watched, favourite), tags and notes. Saved talks
  appear in ⌘K search, and **Ask Feynman** starts a chat about one. Export them as Markdown.
- **Folders** for saved talks (a course, a journal club, a project): **Folders → +** in the Saved view, then drag talks
  onto a folder or pick one in a talk's panel. A link saved while a folder is open goes into it. **Export** then saves
  just that folder; with no folder open it saves everything, under a heading per folder. Deleting a folder keeps its
  talks saved.
- **Sources**: add a YouTube channel (or any of its videos), a podcast feed, an Apple Podcasts link or just a
  podcast's name, or **a field's channels** in one go. Untick **Only my topics** to keep everything a source posts.
- 19 starter picks: Golestanian, Marchetti, Ramaswamy, the Boulder School 2024, Kardar's statistical mechanics
  courses, Patrick Winston's *How to Speak*, Uri Alon on giving a good talk, and more.

Topics, their terms and the sources it starts with are in `talks.json`. To change the topics, put
`"talks": {"topics": {…}}` in `~/.research-desk/config.json` and run `desk.py talks-rescore`; `desk.py talks` checks the
sources now.

## Think: Feynman, the research agent

A Claude-style chat with projects (instructions plus knowledge files, PDFs included), reusable `/skills` and custom
instructions. **Feynman** searches papers and the web, reads PDFs, runs code and writes files; switch its model from
the picker in the middle of a conversation, for example when one reaches its limit. **Feynman · local** runs the same
agent on a model on your computer. **Ollama** chats use a local model with web search and the research databases
when it can use tools, or with the desk searching for it when it cannot (see
[the kinds of chat](#the-kinds-of-chat)). Equations are typeset; rest the pointer on one to copy its LaTeX or save it.

**Edit** or **Resend** any message of yours (hover over it): the chat goes on from there, and the original stays as its
own chat. **Skills → Everything Feynman can run**, and the **/** menu, list every skill and workflow Feynman has: its
own (16 skills, 11 workflows such as `/lit`, `/deepresearch`, `/review`), its add-ons, Context Mode, the Academic
Research Skills and the Research Desk skills, read from Feynman's files.

**Research Desk skills and tools** (Chat → Skills → *Install into Feynman*):

- **Tools** that let Feynman work with *your* desk: search and add to your Library, Notes and Equations, list your
  LaTeX papers, add text or a reference to one (it returns the `\cite`), all only ever adding, never deleting. Plus
  scholarly sources: **OpenAlex, Semantic Scholar, PubMed, Europe PMC and INSPIRE** search, paper details (Crossref,
  OpenAlex, open-access links), who cites a paper and what it cites, and **`verify_citation`**, which checks a
  reference against its real record and reports *verified*, *mismatch* (and what differs) or *not found*.
- **14 skills**, careful procedures Feynman follows when the task fits (or with `/skill:rd-…`): cite-check, literature
  map, referee report, response to referees, cover letter, grant aims, replication plan, statistics check, figure
  critique, derivation check with SymPy, journal club, explain at three levels, weakest assumption, save to desk.

**In every answer**, DOIs and arXiv ids become links with **+ library** (or *in library*). **Export** saves a chat to
Notes, downloads it as Markdown or LaTeX, or opens it as a LaTeX project in Write.

**Rename, delete, folders.** **⋯** on any chat in the list (or a right-click) renames it in place, moves it to a folder
or deletes it. Under *Folders* in the chat list, **+** makes a folder; drag a chat onto it or use **⋯ → Move to folder**
to move it, and a chat started while a folder is open goes into it. Folders can be renamed or deleted
(their chats are kept). Search looks through every folder. A folder only sorts chats; a *project* also gives its chats
instructions and knowledge files, and a chat can be in both.

**Full-screen chat.** Hide the chat list with the sidebar button or ⌘\ / Ctrl+\. Focus mode (⌘⇧F / Ctrl+Shift+F,
Esc to leave) shows only the conversation.

**Feynman reports** (literature reviews, deep research, paper summaries) run in the background and land in your
library.

![Chat with a typeset answer and the LaTeX of an equation (an earlier look of the app)](docs/screenshots/chat.jpg)

## Check: are the sources real, and do they say it?

A model can cite a paper that does not exist, cite a real paper for something it never says, or state a fact with no
source at all. Research Desk checks for all three, **without using AI**, so the check itself cannot invent support.

**✓ Check sources** under any chat reply (Feynman or a local model) opens the **Check** panel:

1. **Every citation is looked up.** DOIs at Crossref and OpenAlex, arXiv ids at arXiv, numbered references [n] through
   the answer's reference list (or the sources Research Desk attached to the question), and "Author et al., 2018"
   through OpenAlex. A reference that does not exist is flagged; one whose record disagrees with what the answer says
   (year, first author, title) is flagged with the difference; retractions and corrections are flagged.
2. **The source's own words are fetched**: the open full text from arXiv, the publisher's open PDF or Europe PMC, and
   otherwise the abstract. The panel says which it used.
3. **The matching passage is shown** next to the claim, with the shared terms marked and how much of the claim they
   cover, plus any numbers in the claim that the passage does not contain.

Each claim gets one honest label: **Passage found** (read it to judge), **Abstract only**, **Partial match**,
**Not found in the source**, **No open text**, **Reference not found** or **Could not check** (a service was busy).
Sentences that state facts but cite nothing are listed separately as unsupported. A passage with the same terms is
not proof that the source says what the claim says; the check shows you exactly where to look, and says plainly when
there is nothing to look at.

**In Write**, *References → Check* does the same for a manuscript: every entry in the project's .bib files against its
real record (missing, mismatched, retracted, or without a DOI, with **Add DOI** when one is found), every `\cite`
key that has no entry, and every sentence that cites, set against the passage in the cited source. After a check,
each reference in the list carries its result.

Looked-up records and texts are kept on your computer (`check_sources` in the database): full texts for a month, the
rest for two days, so a second check is quick. Each finished check is saved (`checks`), as a record of what was
verified and when.

## Collect: your equations

Every equation you save, from chats or papers, goes into an Equations library with a name, tags and notes, and in a
folder if you like (drag equations onto one, or pick it when you edit one). Type new ones with a live preview, insert
them into a paper from Write, or export them all, or one folder, as a compilable `.tex` file.

**Equations as images.** *Make images* (or 🖼 on any equation) draws an equation as a **PNG** or an **SVG** with a
**transparent background**, in **any colour**: pick one of the swatches or any colour you like, or several at once for
a `.zip` with one image per colour (white for dark slides, black for print, your colour scheme for figures). Choose the
text size, the PNG resolution (150 to 1200 dpi), the space around it and display or inline style; copy the image
straight into a slide or chat, or export your whole library in one go. SVGs stay vector and open in Inkscape,
PowerPoint, Keynote and Word. Chemistry (`\ce{…}`), `physics` and `cancel` work too.

![The equations library: typeset equations with their tags](docs/screenshots/equations.jpg)

## Write: papers in LaTeX or Typst

An editor for whole projects: file tree, syntax highlighting, completion for commands, environments, `\ref` labels and
`\cite` keys, and the PDF beside the source, or **Source** or **PDF** alone (⌘⌥1 / ⌘⌥2 / ⌘⌥3), or the PDF in a
separate window that refreshes on every compile. Laid out like Overleaf: a **☰ Menu** with downloads and editor
settings (compiler, main document, auto compile, spell check, auto-complete, fonts, line height, Vim or Emacs keys),
a file panel that hides (⌘⌥B) with folding Files and Outline, search across every file (⌘⇧F), a symbol palette, a typewriter mode (⌘⌥4) with key sounds and a lamp that follows the type, and
→ / ← arrows between the source and the PDF. Double-click the PDF to jump to the source line; **→ PDF** goes the other
way (SyncTeX). Errors link to their lines.

**References without BibTeX.** *References* lists the paper's references in plain words and adds new ones from
**Zotero** (the Zotero 7 app on this computer, or your zotero.org library with a read-only key kept in the keychain),
**Mendeley** (export to BibTeX or RIS and drop the file in; the steps are shown), a **DOI or arXiv id**, your
**Library**, any `.bib` / `.ris` / CSL JSON file or pasted text, or a form you fill in. Cite with one click, edit
or remove entries, and pick the reference-list style; if the paper does not print a reference list yet, one button
adds it. Duplicates (same DOI or title) are skipped. Everything is written as ordinary BibTeX in the project, so the
paper still compiles in any other LaTeX editor.

![The References panel: the paper's references in plain words, one-click Cite](docs/screenshots/references.jpg)

- **63 templates** (58 LaTeX, 5 Typst), 21 of them in the **Style library**, chosen by picture. Physical Review Letters, E, B, X, Research and Fluids; J. Chem. Phys., Applied Physics Letters,
  Physics of Fluids; Quantum; JACS, J. Phys. Chem. B, Langmuir, ACS Nano, Nano Letters, Macromolecules (or any ACS
  journal by its code); Soft Matter (RSC references); Nature; Elsevier; IEEE journal and conference; ACM; Springer LNCS;
  AAS (ApJ, AJ…) and MNRAS; AMS; a thesis and a report; Beamer, Metropolis and an A0 poster; a conference abstract (several authors with
  numbered affiliations and addresses); a cover letter, a response to referees and an academic CV. They use each publisher's own class from CTAN. 
- **Your own styles.** *Style library* → **Add your own style…** takes your `.sty`, `.cls` and `.tex` files, a folder or a
  `.zip`, compiles them once to make a picture, and keeps them under *Your styles*. With only a `.sty`, a `.cls` or a
  Beamer theme, the desk writes a sample page that uses it. **Save as your style…** in the Menu keeps an open project's look.
- **Typst as well as LaTeX.** [Typst](https://typst.app) is a newer typesetting language with readable markup and
  compiles in a fraction of a second. Start from a Typst template (article, two-column paper, thesis or report,
  slides, conference abstract) or import a project whose main file is a `.typ`: it compiles with Typst instead of LaTeX. The editor
  highlights Typst, lists its `=` headings in the outline, and completes `@` with citation keys and labels.
  **References** works the same: `.bib` files, Cite inserts `@key`, and the reference-list style is one of Typst's
  own (IEEE, Physical Review, Nature, ACS, APA…). The AI panel writes Typst, word count reads it, and *Check sources*
  checks its citations. Install Typst under **Engines** (a 15 to 22 MB download); packages a document imports from
  Typst Universe download themselves. Typst has no SyncTeX, so jumping between the PDF and the source is LaTeX only.
- **Your choice of engine.** pdfLaTeX, XeLaTeX, LuaLaTeX or Tectonic, per project. **Compiler settings** cover the TeX
  installation, BibTeX or Biber, passes, shell escape, SyncTeX, makeindex, latexmk, extra options, time limit and the
  PDF's name, with defaults for new projects. Missing packages install themselves.
- **Citations and equations from your libraries.** **Cite** lists your references and your library; **Σ** inserts
  saved equations.
- **Help when you want it.** An **AI** panel polishes, shortens or expands a paragraph, or fixes a compile error, and
  leaves your citations, labels and maths alone. ⋯ › *Academic Research Skills* sends the paper to a simulated review
  panel, a citation check, an abstract writer and more ([below](#academic-research-skills)). **History** keeps a version of each file every compile.
- **Saving where you want.** **Save to…** puts the PDF, the sources or everything in a folder you choose (or one
  `.zip`), asks before replacing files, and can keep that folder updated after every compile. Projects import and
  export as `.zip`, so they move to and from other LaTeX editors.

| | |
|---|---|
| ![Write in light mode](docs/screenshots/write-light.jpg) | ![The Style library](docs/screenshots/templates.jpg) |

## Choose: a journal

**Journals** searches about a quarter of a million journals from [OpenAlex](https://openalex.org). Search by name,
subject or ISSN; narrow by field, publisher, open access or DOAJ; sort by citations per paper, h-index, size or total
citations, or by name (A–Z, Z–A), newest or oldest; **↻ Refresh** fetches the list afresh. **By publisher** groups the matches by publishing house, biggest first, with how many journals each has; open
one to see its journals. Each result shows its publisher, country, h-index, articles a year, citations, article charge and first year.

Click a journal for a short summary (from Wikipedia when it has an article, with attribution), when it was founded and
how old it is (Wikidata), its metrics, articles and citations over the years, main topics, ISSNs and where it is
indexed. **Visit the journal** opens its own website; **Write for it** starts a LaTeX paper from its template when Write
has one; **☆ Save** keeps a shortlist, which ⌘K also searches.

**For my paper**: paste a title and abstract, and Research Desk ranks the journals where the 200 closest recent papers
appeared, with each one's metrics; preprint servers are marked. The side panel also lists the journals your own library
papers come from.

*Citations per paper* is OpenAlex's 2-year mean citedness: close in spirit to an impact factor, but not Clarivate's
Journal Impact Factor or Scopus's CiteScore, so check the journal's site for those. Journals with fewer than 20 articles a
year are left out of that ranking, since an average over a handful of papers is noise. OpenAlex gives each network a
small free number of searches a day; results are cached for a day, and a free key (Journals → Settings) raises the limit.

## Share: write a paper together

**Share** in Write gives a project to collaborators without any server of ours:

- **With a code** (collaborators who use Research Desk). You make a code like `RD-82K9-PQ4M`, they type it, you
  approve them as viewer or editor, and the project comes to their computer and stays in sync both ways, end-to-end
  encrypted. You stay the owner: change roles, remove people, stop sharing. It needs a small signalling service of
  your own (free on Cloudflare); see [COLLABORATION.md](COLLABORATION.md).
- **A shared folder.** Pick your Dropbox, OneDrive, Google Drive or iCloud folder; Research Desk puts the project in it
  and keeps it in step while the paper is open. Collaborators choose *Open a shared project → From a shared folder*.
- **Git.** Paste an empty repository's URL (GitHub, GitLab, Overleaf's Git access, your own server) and Research Desk
  commits, merges and pushes for you. Sign-in is Git's own (`gh auth login` for GitHub), so the desk never handles a
  password or token. Collaborators choose *Open a shared project → From Git*.
- **A project file.** One `.zip` with the sources and the comments, to send to anyone.

Edits are merged **line by line**: two people changing different parts of a file both keep their changes, and what
arrives is applied around your cursor while you type. When both changed the same lines, nothing is overwritten:
each keeps their own version (the paper still compiles), and Write shows both side by side with a merged text to
finish. **Comments** sit on lines (💬, or ⌘⌥M / Ctrl+Alt+M), follow their text when lines move, and have replies
and *Resolve*; each message is its own small file, so comments never conflict. Every change that arrives is also in
**History**.

## Add-ons: more apps in the desk

Separate apps, such as **Research Travel** (conferences, trips, the weekly conference watch), join the desk as
add-ons: a page in the sidebar, a card on Home, and their scheduled jobs run by the desk. Install, update, turn off
and remove them in **Settings → Add-ons**; their data stays in the Add-ons folder of Your files. To build or release
one, see [ADDONS.md](ADDONS.md).

## Find: search everything, and a guide

Press **⌘K** (Mac) or **Ctrl+K** (Windows, Linux) on any page, or the **Search** button, to search your papers
(titles, authors, DOIs, notes), notes, equations, chats, LaTeX projects, chat projects and skills at
once, along with pages, quick actions and the guide. If nothing fits, *Ask Feynman* starts a chat with the question.
The **Guide** (`/help`) explains every part of the app in short, searchable topics.

![Search everything: papers, projects and hypotheses for one word](docs/screenshots/search.jpg)

---

## Requirements

- **Python 3.9 or newer.**
  - macOS: `xcode-select --install` provides Python and the Swift compiler for the app window.
  - Windows 10/11: Python from [python.org](https://www.python.org/downloads/).
  - Linux: Python 3 with `venv` (Debian/Ubuntu: `sudo apt install python3-venv`).
- **[Feynman](https://github.com/companion-inc/feynman)** for chat, reports and ranking:

  ```bash
  curl -fsSL https://feynman.is/install | bash          # macOS and Linux
  irm https://feynman.is/install.ps1 | iex              # Windows (PowerShell)
  ```

  ```bash
  feynman setup                                         # choose a provider and paste its API key
  ```

  See [What powers the AI](#how-it-works-what-runs-where).
- **Optional:**
  - [Ollama](https://ollama.com) for free local models (Feynman must be installed too: chats run on its engine, but
    local chats need no account). Pull a model that can use tools, e.g. `ollama pull qwen3:8b`, to give it web search
    and the research databases; Feynman · local wants a larger one, e.g. `qwen3:32b`.
  - **A LaTeX engine for Write.** Write → **LaTeX engines** installs either or both, each checked against its published
    SHA-256: [TinyTeX](https://yihui.org/tinytex/) (pdfLaTeX, XeLaTeX, LuaLaTeX; about 65 MB to download, 250 MB
    installed) and [Tectonic](https://tectonic-typesetting.github.io) 0.17 (XeTeX in one 20 MB file). An existing
    TeX Live, MacTeX or MiKTeX is found too.

> **Use API keys, not subscription sign-ins**, as explained in [What powers the AI](#how-it-works-what-runs-where).
> If you signed Feynman in with a Claude or ChatGPT subscription before, run `feynman model login <provider>` again and
> choose the API-key option. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## How it runs

| System | Background jobs | The app window |
|---|---|---|
| macOS | launchd | **Research Desk.app** in `~/Applications` (Swift + WebKit). ⌘1–⌘6 switch pages, ⌘? opens the Guide. |
| Windows | Task Scheduler (server at log-on; refreshes at your times, caught up after sleep) | Start-menu and desktop shortcuts; opens in an Edge app window. |
| Linux | systemd user units (cron if systemd is unavailable) | Applications-menu entry and a `research-desk` command; opens in a Chrome / Chromium / Edge app window or your browser. |

The server listens only on `127.0.0.1`. Every page works in a normal browser too: `http://127.0.0.1:8780`.

### Academic Research Skills

[Academic Research Skills](https://github.com/Imbad0202/academic-research-skills) (ARS) by Cheng-I Wu adds
human-in-the-loop research, writing and peer-review workflows to Feynman chats: `/ars-plan`, `/ars-lit-review`,
`/ars-reviewer` (a simulated review panel), `/ars-citation-check`, `/ars-abstract`, `/ars-revision-coach`, `/ars-full`
and more. Install, update or remove it from **Chat → Skills** on any system (it needs Git), or with
`extras/install-academic-research-skills.sh`. Research Desk pins the release it was tested with (v3.23.0).

- In **Write**, ⋯ › *Academic Research Skills* hands the open paper to an ARS mode: it starts a Feynman chat that
  names the project's main file, bibliography and PDF, ready for you to send.
- `/ars-pi-doctor` reports what ARS can use on your computer (subagents, web search, Python, Pandoc, Tectonic)
  without calling a model.

ARS is licensed **CC BY-NC 4.0: non-commercial use only**.

### Optional extras

```bash
extras/install-context-mode.sh                 # context-mode: keeps large tool outputs out of Feynman's context
```

It installs into Feynman, pinned to a tested version (macOS and Linux; on Windows use Git Bash or WSL).
[context-mode](https://github.com/mksglu/context-mode) is Elastic License 2.0.

## Models: set up and change

Research Desk uses the models you set up: through Feynman (`feynman setup`, `feynman model login <provider>`,
`feynman model list`) or on your computer with Ollama (`ollama pull <model>`). **Settings → AI models** chooses which
does what (your AI model, quick jobs, longer writing, fallbacks); a chat's model picker chooses for
that chat. The full guide, with every command and what to do when a model fails:
[docs/models-guide.md](docs/models-guide.md).

## Privacy

Your library, notes, research projects, papers, profile, references and chats are files on your computer (your Research
Desk folder, `~/.research-desk`, `~/.feynman`). The server refuses requests from other sites. Data leaves your computer only to:

- **The model provider you set Feynman up with** (Anthropic, OpenAI, Google or another), for ranking, chats
  and Write's AI panel: your
  profile, the abstracts being ranked and what you send. Local Ollama models send nothing.
- **arXiv, bioRxiv, Crossref and OpenAlex**, for papers and citations: paper IDs and titles. With the Research Desk
  tools installed, Feynman also queries Semantic Scholar, PubMed, Europe PMC, INSPIRE and Unpaywall: your search terms.
- **OpenAlex**, as you type a peer's name or something to watch on the Radar: the typed text (from the third character).
- **OpenAlex, Wikidata and Wikipedia**, when you use Journals: your search words, or for *For my paper* the words of
  the text you paste.
- **GitHub**, once a day, for the list of Research Desk's releases (Settings → Updates turns this off), and for a new version when
  you install one. Nothing about you or your desk is sent.
- **Your shared folder or Git remote**, only for projects you share: the project's files and comments.
- **Zotero**, only if you connect it: the Zotero app on this computer, or zotero.org with your own key.
- **GitHub and CTAN mirrors**, when you install a LaTeX engine or Typst, or a document needs a package: the package
  names. **Typst Universe** (packages.typst.org), when a Typst document imports a package: its name and version.
- **The website a pasted picture came from**, when you paste text with images into a note: the picture is downloaded
  so the note keeps it.
- **The model that identifies PDFs in a folder import**, when the PDF's own DOI or arXiv id and Crossref are not enough:
  the start of the PDF's text. This text is private, so it goes only to a local model unless you allow online models
  in Settings → Private files.
- **The model set for the AI helpers**, when you ask for suggestions from a paper: the project's title, question,
  hypothesis and item titles, and the paper's open text; for a paper's main findings: its open text, abstract or
  your PDF (your PDF only to a local model unless you allow online ones); for a briefing: your profile, your active
  projects and the titles and abstracts the feed kept.
- **OpenAlex**, for the Radar: the institutions, journals and topics you watch (their ids) and your search terms, on
  every refresh, and the same terms for Trends.
- **Crossref, OpenAlex, arXiv, Europe PMC and publishers' open-access PDFs**, when you run a check: the DOIs, arXiv
  ids and titles being checked, and downloads of the papers' open texts.
- **Exa (or DuckDuckGo), OpenAlex, Semantic Scholar, PubMed, Europe PMC, INSPIRE and Crossref**, when a local model
  that can use tools searches: its search words and the pages it reads. For local models that cannot, OpenAlex gets the
  search words Research Desk picks from your message. The model itself runs on your computer.
- **Feynman's tools** when Feynman researches (web search, alphaXiv, the pages it reads), and its anonymous usage
  telemetry (`FEYNMAN_TELEMETRY=off` turns it off).
- **YouTube, the podcasts' feed hosts and Apple Podcasts search**, for Talks: the channel and feed addresses once a
  week, the links you save, and the names you search for when you add a source. Playing a talk loads YouTube's
  privacy-enhanced player (youtube-nocookie.com) or the episode's audio file.
- **cdnjs**, which serves the pages' libraries (KaTeX, d3, CodeMirror, PDF.js, MathJax).

## Settings

Most settings live in the app: feed categories and keywords, peers and topics, chat instructions and skills, compiler
settings and the appearance (Settings → Appearance, kept as `appearance` in `config.json`). `~/.research-desk/config.json` overrides any key in `config.default.json`, for example:

```json
{ "refresh_times": ["09:00", "18:00"], "max_papers_per_refresh": 10, "ai_model": "anthropic/claude-sonnet-5-5" }
```

`ai_model` and `ai_fallbacks` choose the models behind Write's AI panel. Run the installer again after changing
`refresh_times`. A few more you may want:

| Key | What it does |
|---|---|
| `ollama_tools`, `ollama_ground` | Local models: web search and the research databases for models that can use tools, and the desk's searches for those that cannot (both `true`; also in Chat → Instructions & models) |
| `ollama_model`, `feynman_local_model` | The local model a new Ollama chat, or a Feynman · local chat, starts on |
| `openalex_api_key` | A free OpenAlex key for more Journals searches a day (also in Journals → Settings) |
| `share_email` | Your contact address for the polite pools of OpenAlex, Crossref and Unpaywall, and the name on shared projects |
| `talks` | Talks: `topics`, `min_score`, `max_items_per_source`, `refresh_days` |

## Uninstall

```bash
./uninstall.sh            # macOS / Linux: removes the app and schedules, keeps your data
./uninstall.sh --purge    # also deletes ~/.research-desk and any stored API key
```

```powershell
powershell -ExecutionPolicy Bypass -File uninstall.ps1          # Windows
powershell -ExecutionPolicy Bypass -File uninstall.ps1 -Purge   # also deletes your data and stored key
```

## Troubleshooting

- **Logs:** `~/.research-desk/desk.log` and `~/.research-desk/server.err`.
- **What was found:** `python desk.py doctor` in `~/.research-desk/app` (or `research-desk doctor` on Linux) shows where
  Feynman and the app window were found.
- **A LaTeX package is missing:** it normally installs itself on the next compile. Otherwise use Write → LaTeX engines →
  Install LaTeX packages, or switch the project to pdfLaTeX if Tectonic's bundle lacks a class.
- **TinyTeX will not download** ("the secure connection to GitHub's download server was refused"): some campus and
  office networks block GitHub's file server. Try another network or a phone hotspot, or install MacTeX, TeX Live or
  MiKTeX yourself; Write finds it.
- **A check says "Could not check"**: Crossref or OpenAlex was busy or unreachable. Run it again in a minute; only a
  service's own "no such record" ever makes a reference "not found".
- **Notifications show the wrong icon (macOS):** they come from *Research Desk Notifier* in `~/.research-desk`, which
  the installer builds with the app's icon. Run the installer again to rebuild it; allow it in System Settings →
  Notifications if macOS asks.
- **The app is slow to start after a feed refresh**: the server waits for a refresh that is still writing to the
  database, then starts by itself.
- **A local chat says it cannot use tools**: the model has no tool support. Pick one that does (Qwen 3, Llama 3.1+,
  Mistral, Gemma 4), or let Research Desk search for it (Chat → Instructions & models).

## For developers

| Path | What it is |
|---|---|
| `desk.py` | Server, feed refresh, ranking, Feynman jobs, first-run setup, routes |
| `fychat.py` | Chat bridge: runs Feynman / Pi in RPC mode and streams to the page |
| `library.py` | Library, BibTeX, OpenAlex citations, graph |
| `equations.py` | Saved LaTeX equations and their `.tex` export |
| `eqlinks.py` | Equations across papers: library papers' equations from their arXiv LaTeX source, compared without AI with the same or close forms in other library papers |
| `reader.py`, `static/reader.html` | The PDF reader: a paper's open PDF (or yours), highlights and notes, references from OpenAlex; PDF.js draws the pages and their text |
| `kgraph.py`, `static/graph.html` | The Knowledge graph: every part of the desk as nodes, linked by its records; insights; the page draws it with D3 on a canvas |
| `citectx.py`, `static/citations.html` | The Citation Context Explorer: citing papers from OpenAlex, the sentences that cite a paper, labelled by cue words |
| `journal.py`, `static/journal.html` | The Logbook (research log): entries, their project timeline lines, each day's desk activity, Markdown export |
| `inbox.py`, `static/inbox.html` | The Inbox (new papers, talks and project suggestions to deal with) and the ordered reading queue |
| `home.py`, `static/home.html` | Home: active projects, papers waiting to be read, manuscripts, this week's important papers, open questions |
| `writer.py` | LaTeX projects: files, compiling, log parsing, SyncTeX, history, saving, templates, `.zip` import/export |
| `texengines.py` | Finding TeX installations, installing TinyTeX, missing-package installs, the pdfLaTeX / XeLaTeX / LuaLaTeX runner |
| `templates/` | One folder per template (`template.json` + starter files); your own go in `~/.research-desk/templates` |
| `workspace.py` | Chat projects, skills, custom instructions, chat folders |
| `ars.py` | Installing Academic Research Skills into Feynman; handing Write projects to ARS modes |
| `notes.py` | Notes and note folders |
| `research.py` | Research projects: items, typed links (the map), the timeline, the project folder, Markdown export |
| `radar.py` | The Radar: watched institutions, journals and topics, OpenAlex journal search, project-aware ranking, briefings, trends |
| `discover.py` | A research project's weak points, from its own links, without AI |
| `extract.py` | Suggestions for a research project from a paper: the model's prompt, and every quote looked up in the paper's own text |
| `myresearch.py` | My research: the user's papers and metrics from OpenAlex, unlinked works to confirm, BibTeX and CV exports |
| `peerid.py` | Peers: who a followed peer is (OpenAlex record, ORCID), whether each paper under their name is theirs, their whole record, published versions |
| `pdfimport.py` | Importing a folder of PDFs and all its subfolders: papers identified with checks, supplementary files attached to their paper, duplicates merged, the rest listed for review; imported folders are watched and new PDFs imported every 15 minutes |
| `router.py` | Which models may read text from your own PDFs: local ones, unless you allowed online models (Settings → Private files) |
| `findings.py` | A paper's main findings in points, on request: Feynman reads its open text (or abstract, or your PDF), each point's quote looked up in the paper |
| `scholar.py` | Search papers: the literature searched the way Google Scholar does (OpenAlex, else Crossref), with Cited by, Related, Cite and Save; a citation typed as written (*Maître et al., Nat Cell Biol 2015*) finds its paper |
| `noteexport.py` | A note as PDF (through Write's LaTeX engine), Word (Pandoc or a built-in writer) or Markdown; note images |
| `journals.py` | The Journals page: OpenAlex search and metrics, Wikidata and Wikipedia, "for my paper", saved journals |
| `talks.py`, `talks.json` | Talks: YouTube channels and podcast feeds, the topic filter, saved talks and their folders; the starter sources and picks |
| `checks.py` | Check sources, with no AI: resolving citations, fetching open texts, finding passages, checking `.bib` entries |
| `grounding.py` | The searches attached to messages for local models that cannot use tools |
| `refs.py` | References for Write: BibTeX / RIS / CSL JSON, Zotero, Mendeley exports, the bibliography setup |
| `search.py` | Search everything (the ⌘K palette) |
| `sharing.py` | Shared projects: folder sync with a three-way merge, Git, comments, project files |
| `deskmcp.py` | Research Desk tools for Feynman (an MCP server): the desk, scholarly databases, citation checks |
| `deskskills.py`, `skills/` | Installing the 14 research skills and the tools into Feynman |
| `exports.py` | Files made in a page (a chat or a note as Markdown, LaTeX, PDF or Word) handed back for the save dialog |
| `aimodels.py` | Model calls with fallbacks for the AI helpers |
| `platforms.py` | Everything that differs between macOS, Windows and Linux |
| `static/` | The pages (`index` = Desk and Notes, `library`, `feynman` = Chat, `equations`, `write`, `journals`, `talks`, `help` = Guide), `guide.js` (the Guide's topics), `theme.css` (the design tokens: light and dark themes, type, radii, the sidebar), `motion.js` (the animations and Home's backgrounds), `appearance.js` (theme and accent colours, applied before a page paints, contrast-checked), `settings.html` (Settings → Appearance), `common.js` (shared: the sidebar, Markdown, search, toolbars, the check view) |
| `mac/` | The native Mac app (Swift / WebKit) and `notifier.applescript` (notifications in Research Desk's name and icon) |
| `install.sh`, `install.ps1` | Installers (macOS and Linux; Windows), with matching uninstallers |
| `tests/`, `.github/workflows/` | End-to-end smoke test (`smoke_test.py`), offline checks (`check_offline.py`), the AI pipelines with a stand-in model and no network (`check_pipelines.py`: invented and altered quotes, quotes from the reference list, one-paper contradictions, invented ids, uncited review sentences, model fallbacks, failed and interrupted jobs) and a syntax check of every page's JavaScript (`check_pages.py`, needs Node), run on Linux and Windows by GitHub Actions |
| `examples/` | The example profile (a fictional cell-mechanics researcher) |
| `assets/`, `docs/` | The logo (`logo-source.png`) and the icons made from it (`make_icons.py`: `python3 assets/make_icons.py`, needs Pillow); README screenshots |
| `extras/` | Optional add-ons for Feynman |

The server is the Python standard library plus `anthropic`, `pypdf` and `keyring`; the pages are plain HTML, CSS and
JavaScript with no build step. `tests/smoke_test.py` drives a server started by the installer through its API. It
writes a profile, an example, notes and projects, so it refuses to run against a desk that is not a fresh install: to
run it locally, point `RESEARCH_DESK_HOME` at an empty folder, install there and start that server. It also checks
that both installers copy every module. On
every push, GitHub Actions installs the app on fresh Linux and Windows machines, has it install TinyTeX and Tectonic,
and compiles papers with every engine and several journal templates.

## About

Research Desk is a research workspace that runs on your own computer: a small Python server (`desk.py`, standard
library only) on `127.0.0.1:8780` and plain HTML pages, with a native Mac app and installers for Windows and Linux.
It has no AI of its own; it asks the model you set up in Feynman, or a local one through Ollama. Your data stays in
`~/.research-desk`, and updating or reinstalling never deletes it.

- **Version:** in [VERSION](VERSION), at the top of the Guide, and in the Mac app under **Research Desk → About
  Research Desk**. What changed in each version is in [CHANGELOG.md](CHANGELOG.md).

## Licences and credits

Research Desk is released under the [MIT License](LICENSE). It bundles one third-party work, the kaobook LaTeX class (LPPL). The tools it runs on, the
libraries its pages load, the LaTeX classes its templates use, the optional extras, the data sources and the AI
providers are listed with their licences and terms in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Journal and
product names identify where things are meant to be used; Research Desk is independent and not affiliated with or
endorsed by any of them. Screenshots show the fictional example profile.
