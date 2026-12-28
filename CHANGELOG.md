# Changelog

## 0.64.0 (2026-12-25)

**Added**
- **Updates.** *Settings → Updates → Look for updates* finds the newest version, shows what is new in it, and **Update now** installs
  it. The new version is checked and tried first, on a copy of your database; the old one is kept, and comes back by itself if the
  new one does not start. *Go back* returns to it by hand. Your papers, notes and files are not touched.
- The desk looks once a day and tells you when there is a new version (Settings → Updates turns this off). It never installs one
  by itself. A line in the sidebar shows when an update is waiting.
- `desk.py update` does the same from a terminal; `--check` only looks.
- **Library search.** A magnifier at the top of the Library (or the / key) finds papers by title, author, year, journal, notes or tags.
  Every word must match, in any order: `hodgkin 1952`. Years can be a range (`2010-2015`, `>2015`), and a menu limits the search to one
  field. The best matches come first and what matched is marked.

**Fixed**
- The Knowledge graph page was blank since 0.63.0: the sidebar's moving highlight shared a class name with the graph's right panel, and
  its styling pushed the graph off the screen.
- The Library's Graph view could open blank: it was fitted to the window while still hidden behind the list, which set its zoom to 0.
- An add-on that stopped answering is now shown as such; the desk no longer keeps starting second copies of it.
- The installers now copy the version number, so Settings → About shows it on every installation.

## 0.63.0 (2026-12-24)

**Added**
- **Motion**, inspired by [Animate UI](https://animate-ui.com) and written for this app (no library): the sidebar's mark and the
  selected tab glide to where you go, pages fade into each other while the sidebar stays put, a new theme opens in a circle from
  the button, dialogs, menus and messages spring in, main buttons ripple, and Home's counts roll to their new values.
  *Settings → Appearance → Motion* turns it off; so does the computer's "reduce motion" setting.
- **Home background** (*Settings → Appearance*): contour lines of a slowly changing landscape, stars, or dots that swell near the
  pointer. Plain paper stays the default.

**Changed**
- The preview in Settings uses a biology example, like the rest of the help.

## 0.62.0 (2026-12-24)

**Added**
- Write: **your own LaTeX styles**. *Style library* (or *New project*) → **Add your own style…** takes `.sty`, `.cls` and `.tex`
  files, fonts and images, a folder or a `.zip`, and keeps them under **Your styles**. With only a `.sty`, a `.cls`, a
  preamble or a Beamer theme, the desk writes a short sample page that uses it. The style is compiled once, without shell escape,
  to make its picture; if it does not compile, the first errors are shown and the style is kept.
- **Save as your style…** (Menu, was *Save as template*) keeps an open project's look, with its picture.

**Changed**
- *Your templates* is now *Your styles*. Deleting one puts it in the Trash on a Mac.

**Fixed**
- Escape closes only the dialog in front, not the one behind it.

## 0.61.0 (2026-12-24)

**Added**
- Write and Notes: **Typewriter mode** (the typewriter button in the editor's toolbar, or ⌘⌥4 / Ctrl+Alt+4). Old paper and a
  two-colour ribbon, key, space, backspace and carriage-return sounds, a bell near the right margin, and a lamp on a rail
  under the page that follows the type. The line you type on stays at one height. Click the lamp to switch it off. Beside
  the button: the sound switch and volume, the lamp's brightness, and its glow size and warmth (candle to daylight). The sounds are generated in the page, so it works offline.
- Home, Waiting to be read: a **Read PDF** button on every paper opens it in the reader.

**Changed**
- The examples come from classic biology papers (the nerve impulse, pattern formation, a gene clock, epidemics, bacterial
  mutations) instead of active matter: the sample text, figures and references of all styles and journal templates, the
  guide, the search examples and the hints in empty fields.
- Faster: the main state request takes about 9 ms instead of 35 (author names are matched once and remembered), and Notes, Library
  and Chat ask only for the parts they show, so Notes no longer loads every paper. In a long note the typewriter's lamp
  finds the caret in about 1.5 ms instead of 27.

**Fixed**
- Clicking a paper on Home (or any link to a Library paper) now shows it in the Library's list: scrolled into view and
  highlighted, even when the Library was last left on the graph or the PDFs.
- Write: projects with chapters in a subfolder (`\include{chapters/…}`), the Thesis template among them, compile with
  Tectonic again. New projects from a style no longer contain its preview picture.
- Midnight & gold thesis: the words of a longer cover title no longer run together. Blueprint notes: the grid on the first
  page is as faint as on the others.

## 0.60.0 (2026-12-20)

**Added**
- **Add-ons** (see ADDONS.md): separate apps that join the desk, each with a page in the sidebar (Add-ons group), an
  optional Home card, and scheduled jobs. **Settings → Add-ons** installs them from a `.zip`, a folder or an add-on
  list (https, each download checked against its SHA-256), and turns them on and off, restarts them, shows their log,
  updates and removes them. The desk starts each add-on's server and restarts it if it stops (at most 3 times in 10
  minutes). An add-on's data lives in the new **Add-ons** folder of Your files, so updates and removal never touch it.
- **Research Travel is the first add-on.** The Travel page, its sidebar entry and its Home card now come from it.
  A copy of Travel already running on its own is used as it is.
- `tools/package_addon.py` packages an add-on for release: the `.zip`, its SHA-256 and the add-on list entry.
- Write: a **Style library** (21 styles with previews: papers, theses and books, notes, and a showcase with a LaTeX
  tricks gallery of about 30 packages).

**Changed**
- The Travel links written into every page are gone; pages show the add-ons that are installed.
- The Biber smoke test reads the project from its real folder (it failed on Linux and Windows since 0.58.0).

## 0.59.0 (2026-12-06)

**Added**
- **Share a project with a code**, like Overleaf without accounts (see COLLABORATION.md). In Write, **Share → Share
  with a code** makes a code like `RD-82K9-PQ4M` (once, 24 hours, cancellable); the collaborator types it under
  **Open a shared project → With a code**; you compare key fingerprints and approve them as **viewer** or **editor**.
  Each keeps a real copy on their own computer, and changes sync both ways while both desks run, including figures
  and data, and changes made offline.
  - The sharing panel is the owner's dashboard: people and roles, requests, codes, conflicts, activity, stop sharing.
    Collaborators see the people, their role and the activity, and can leave.
  - Text files are merged line by line; when two people change the same lines, the later version stays and the
    other is saved beside it as *name (conflict, Person, date)*, the same on every desk. A collaborator's change to the
    file you have open appears in the editor around your cursor, and a save never overwrites a change that arrived
    meanwhile. The editor is read-only for viewers.
  - **The bell** (Activity, in the sidebar): what happened in shared projects, with an unread count; desktop
    notifications when collaborators change files.
  - Security: device keys in the Keychain, SPAKE2 on the code, an owner-signed member list, a new project key whenever
    membership changes, signed changes checked against each member's role on every desk, WebRTC (DTLS) with signed
    offers, and AES-GCM on top. The signalling service (yours, free on Cloudflare: `relay/`) forwards encrypted
    messages only and stores nothing.
- Installers add the sharing packages (aiortc, websockets, spake2, cryptography); without them everything else works.

**Not yet**
- Typing together letter by letter (changes arrive a saved file at a time), an admin role, moving ownership, one person
  on several computers. Tested with several desks on one computer, not yet across real networks or through TURN.

## 0.58.0 (2026-12-06)

**Added**
- **Your files, in a folder you choose.** One main folder, `Documents/Research Desk` by default, with a folder for
  each kind; **Settings → Your files** shows them and moves any of them, files and all.
  - **Write** projects are real folders there, named after the project; renaming a project renames its folder.
  - **Library PDFs**: the PDFs the desk saves, named *Author Year - Title.pdf*.
  - **Research projects**: each project's folder, unless you chose one for it.
  - **Readable copies**, rewritten within a minute of a change: **Equations** as .tex (plus *All equations.tex*, which
    compiles), **Notes** as Markdown with their images, the **Logbook** as a Markdown file a day, **Summaries** (paper
    findings, Radar briefings, research project overviews, Feynman reports) and **Chats** as Markdown. Edits made to
    a copy are not read back; a copy you edited, and any file of your own, is left alone.
  - **Backups**: a copy of the database every day; the newest 14 are kept. **Copy and back up now** does both at once.
- The first start moves your existing Write projects and saved PDFs from `~/.research-desk` into the folder. Nothing
  is deleted; the database stays in `~/.research-desk`. If macOS keeps the desk out of Documents, it uses
  `~/Research Desk` and says so in Settings.

**Changed**
- Deleting a Write project puts its folder in the Trash instead of deleting it.

## 0.57.0 (2026-12-06)

**Added**
- **Folders in Write, as in Overleaf.** Clear buttons for a new file, a new folder, uploading files and uploading a
  whole folder (its folders come with it). Click a folder to choose it, and new files, folders and uploads go there.
  Each folder has its own new file, new folder, upload, rename and delete buttons. Drag files and folders onto a folder
  to move them, and drop files or whole folders from your computer onto any folder.

## 0.56.3 (2026-12-06)

**Changed**
- **About** (the Guide topic and Settings → About) keeps only the essentials: what the app is, the version, where your
  data lives, the AI and the licence, and who made it.

**Removed**
- **Settings → Model calls**, the list of every model call. The calls are still recorded on your desk.

## 0.56.2 (2026-12-06)

**Added**
- **Settings → About**: the app, its version and who made it. Made by a researcher, for researchers; made with love by
  Sanbed.

## 0.56.1 (2026-12-06)

**Removed (code only: no data is deleted)**
- **The iPhone version**: the mobile layer (`static/mobile.css`, `static/mobile.js`). The pages never loaded it
  themselves; only the iPhone app did. The phone bridge and the automatic iPhone refresh no longer run on this Mac.

## 0.56.0 (2026-12-05)

**Changed**
- **Projects has a new icon**, a lab flask, so it no longer looks like a folder.
- **About Research Desk**: a new Guide topic (what it is, where your data lives, the licence, what was removed); the
  Guide shows the version at the top; in the Mac app, **Research Desk → About Research Desk** shows the running
  version and a short description instead of "1.0" (after the installer next rebuilds the app).

**Removed (code only: no data is deleted)**
- **The Agent's code**, whose page went in 0.50: its runtime, tools, workflows (review, critique, manuscript audit,
  Draft a paper), run log, RO-Crate export, memory search and evidence store, its tests and five design documents.
  The one setting still in use, whether online models may read your own PDFs (Settings → Private files), stays.
- **The Literature Review Studio's code**, whose page had become the Agent, and its review nodes in the Knowledge graph.
- **Compare, Gaps and a model's project review** (Research projects): their tabs went in 0.41 and only the Agent used
  them since. **Weak points** (no AI) stays.
- The old built-in tutor chat (`/api/chat`), replaced long ago by Feynman chats, and a handful of unused functions,
  imports and constants.
- Your past Agent runs, drafts, statements, comparisons, discoveries and review collections stay in `desk.sqlite3`,
  untouched; drafts the Agent made stay in Write.

**For developers**
- The installers copy every top-level `.py` file instead of a hand-kept list, and remove the deleted modules from an
  existing install.

## 0.55.1 (2026-12-05)

**Improved**
- **Scanned PDFs are identified from their file name.** A PDF with no text layer that has its DOI written into its
  name (as files from Anna's Archive do: "doi 10_1063-1_447358") is looked up by that DOI and accepted when the
  record's title is in the file name too. Before, such scans went to your local AI, which takes minutes each.
- An import cut off by a restart is marked as such; its remaining files come in at the next folder check.

## 0.55.0 (2026-12-05)

**Changed**
- **Journal is now Logbook**, so it is no longer confused with **Journals** (finding a journal to publish in). The page,
  the sidebar, ⌘K and the Guide say Logbook; its address stays /journal, so links and bookmarks keep working. Entries
  sent to a project's timeline now read "Logbook: …", and the Logbook's day view no longer counts them as project
  changes.
- **Projects has its own icon** in the sidebar (a folder); the node symbol is the Knowledge graph's alone.

## 0.54.0 (2026-12-05)

**Added**
- **The folders you import are watched.** Every 15 minutes (and a minute after the desk starts) each folder you
  imported, with the folders inside it, is checked for PDFs added since. New ones are imported the same way as the
  first time: identified with checks, supplementary files attached to their paper, duplicates merged, unclear files
  listed for you. You get a notification. A PDF changed in the last two minutes waits, in case it is still being
  copied. Library → PDFs shows the watched folders, when they were last checked, **Check now**, and ✕ to stop watching
  one.

## 0.53.0 (2026-12-05)

**Improved**
- **Knowledge graph: right-click a node** for a menu: **Summarise with Feynman** (or **Main findings** once it has
  them), **Connected papers**, **Open**, **Read**, **Path from here…**. **Right-click empty space** to deselect.
- **One title at a time.** With a node selected, only its title shows on the graph: in full (up to three lines) and
  on top of everything else. Neighbours' titles no longer crowd it; hover one to see it.
- **Two tabs for a selected paper:** **Main findings** and **Connected papers** (in Whole desk, **Links**). The tab you
  chose stays as you move from paper to paper.
- **Hover a summarised paper** to see its main findings in the card that follows the pointer.

**Fixed**
- **The paper feed missed new papers.** Each refresh marked every new paper as seen but ranked only its batch (10), so
  the rest were never shown. A paper is now marked seen only once it has been ranked; those that do not fit come in
  with the next refreshes, and a failed ranking call no longer loses its papers.
- **No bioRxiv papers since 29 November.** bioRxiv now sends 30 papers a page, not 100, and the desk stopped after the
  first page: it read only the 30 oldest papers of each three-day window. It now reads the whole window (about 100 papers
  in your categories in three days).

## 0.52.0 (2026-12-05)

**Improved**
- **Search papers finds a paper from its citation**, as Google Scholar does. Type it the way it is cited:
  *Maître et al., Nat Cell Biol 2015*, *Toner and Tu, Phys. Rev. Lett. 75, 4326 (1995)*, *Toner Tu 1998 PRL*. The
  search reads the author, year and journal (abbreviations and short names such as PRL, PNAS or Rev. Mod. Phys.
  included), asks Crossref, which is built for matching references, with each in its own field and with the whole line,
  adds the ordinary results, and ranks every paper by how well its authors, year, journal and title fit: the paper
  cited comes first, the same author's nearby papers next. A note above the results says how the query was read.
  Before, the words were matched against titles and abstracts only, so a citation found nothing.

## 0.51.0 (2026-12-05)

**Added**
- **Main findings in the knowledge graph.** Select a paper and press **Summarise with Feynman**: Feynman reads the
  paper (its open full text, else the abstract, else the PDF in your folder) and lists its main findings in a few
  points, the most important first. Each point carries a quote that is looked up in the paper without AI: ✓ word for
  word, ≈ a close passage; click a point for the passage and its page. Points whose quote is not in the paper are set
  aside. The points are kept, so they show at once whenever you select the paper again; **Redo** asks anew. Text from
  your own PDFs follows Settings → Private files.

## 0.50.0 (2026-12-05)

**Removed**
- **The Agent page**, and with it Review papers, Project critique, Manuscript audit and Draft a paper. It is gone from
  the sidebar, ⌘K search, the Guide and Settings, and the **Review its papers** and **Critique** buttons are gone from
  Projects; its old address opens Home. Its code and your past runs and drafts are kept on disk, and drafts it already
  made stay in Write.

**Changed**
- **Settings → Private files** keeps the one Agent setting the folder import still uses: whether online models may read
  text from your own PDFs (off unless you turned it on).

## 0.49.0 (2026-12-01)

**Added**
- **Folders in Equations.** Make one with **+** next to *Folders*, then drag equations onto it, or pick it under
  **Folder** when you edit one (or make a new one from there). Click a folder to see its equations, with *Not in a
  folder* for the rest; rename (✎) or delete (✕) a folder from its row, and its equations stay in your library.
  **Export .tex** saves the folder you are looking at. Tags still work inside a folder.

## 0.48.2 (2026-11-24)

**Fixed**
- **Double-clicking the bar at the top of a page did nothing in the Mac app.** That bar is the window's title bar in
  the app, so a double-click on it (not on a button, link or field) now does what macOS does for title bars: zoom the
  window to fill the screen and back, or minimise it, or nothing, as set in System Settings → Desktop & Dock.
  Reinstall (`./install.sh`) or rebuild the app to get it.

## 0.48.1 (2026-11-24)

**Fixed**
- **Open in new window did nothing in the Mac app**: the page opened in the same window instead. "Open in new window",
  ⌘-click and middle-click on a desk page now open it in a second desk window, a little offset from the first, with the
  same session; menus, shortcuts (⌘1–⌘7, ⌘R, zoom, back and forward) and dialogs act on the window you are in.
  Reinstall (`./install.sh`) or rebuild the app to get it.

## 0.48.0 (2026-11-21)

**Added**
- **Search papers**, like Google Scholar (sidebar → Discover). Words, "exact phrases", -excluded words, author:,
  intitle:, OR; a year range; sorted by relevance, date or citations (date and citations keep to the relevant papers:
  all your words in the title or abstract); free PDFs only. Each result has its authors, venue, year, a snippet with
  your words in bold, [PDF] when there is a free copy, **Cited by N**, **Related articles**, **All versions**, **Cite**
  (a citation and BibTeX) and **Save** to your library, and is marked when you have it. From OpenAlex; from Crossref
  when OpenAlex's free daily allowance is used up. Searches are kept for a day.

## 0.47.1 (2026-11-18)

**Fixed**
- **Draft a paper wrote about the paper instead of writing it** when the materials were thin: after the referee's
  round, sections said "The referee's central objection is…" and "TODO: the authors must…". Sections are now written
  as the paper itself; what the materials do not give is left as a blue *[To add: …]* mark in its place.

## 0.47.0 (2026-11-18)

**Added**
- **Agent → Draft a paper.** Your materials (a folder of notes, an experiment log, data and figures; a few lines on the
  idea and results; a Research project) become a manuscript in a journal template in Write. References come only from
  your library (your project's papers, the papers closest to your materials, and the foundations they cite in the
  citation graph), each a verified record; the closest are read and their statements checked word for word. A model
  outlines, writes each section, a referee reads it and the faulted sections are revised; then checks: a sentence
  citing anything not in the run is removed, a number in neither your materials nor the cited papers is marked, and
  every sentence about your own work is read against your materials, what they do not say marked in red. The report
  says what rests on what. Your materials go to a model on this computer unless you allow your AI for the run.
- **Research project** "From a cylinder to droplets: motility and adhesion in cell self-assembly", built on your
  first-author paper (on your desk, not in the code).

## 0.46.0 (2026-11-18)

**Added**
- **A paper connects the moment it is added.** However a paper joins the library (Add, Read, the PDF reader, a folder
  import, the Inbox, Feynman), its reference list and its other ids are looked up at once: Crossref (the list its
  publisher deposited) for a journal or bioRxiv DOI, Semantic Scholar for an arXiv paper (which also gives the journal
  DOI it was published under) and whenever a publisher deposited no list. Every library paper now has such a list
  keyed by DOI and arXiv id, so the papers already in your library that cite a new one connect to it at once, without
  waiting for OpenAlex. A watcher in the background catches any paper not yet looked up within seconds.
- **The knowledge graph follows the library live.** A paper added anywhere appears within seconds, ringed, with its
  new lines lit and a note: what it cites and what cites it. **Add a paper** (DOI or arXiv id) sits in the graph's
  header: the paper appears in about a second and is fully connected in two or three. A paper that is another version
  of one already in the graph joins that node, and the note says so.

**Changed**
- Knowledge graph labels: only the selected paper, its neighbours and new papers are labelled until you zoom far in.

## 0.45.2 (2026-11-17)

**Changed**
- **Guide: "The pages: what each is for, and why it matters"** replaces the old overview: every page in the sidebar,
  grouped the way research moves (discover, research, write, ask), each with what it does and why it matters, and a
  link to it.
- **Guide: "Knowledge graph: why it matters, how to read it"**: what a line means (a printed citation, from the citing
  paper's reference list), why the graph is worth reading (the structure of your field, its foundations, what is
  isolated, your own paper's footing, a reading order), and how to use it. The Library's graph has its own topic; two
  topics no longer share one link.

## 0.45.1 (2026-11-17)

**Fixed**
- **A folder added to Library → PDFs showed only the PDFs at its top level.** The list now includes every folder
  inside it, with each file's subfolder; adding a folder offers to import its papers into the library too.
- **Folder import, more careful** (checked on a real folder of 105 PDFs):
  - main papers that point to their supplementary material ("see Supplemental Material for…", "SI Appendix, Fig.
    S2") are no longer taken for supplementary files: what counts is a supplementary title at the very top of the
    first page, or supplementary captions at the start of lines in a file named so ("Movie Captions" included);
  - a Crossref title match is accepted only for papers and books, never a dataset that shares the title;
  - titles whose spaces were lost in the PDF's text ("Collectivemotion") are matched.

**Changed**
- **Knowledge graph:** buttons to hide the left panel and the right panel (remembered); the right panel opens only
  when you click a paper, with ✕ to close it. On the **Timeline**, each year that has a paper gets its own column, in
  order, so an 1882 classic no longer squashes the rest, and every paper stays in its year's column: every arrow
  points back in time.

## 0.45.0 (2026-11-17)

**Added**
- **Library → PDFs → Import a folder…** Every PDF in a folder and all the folders inside it goes into the library,
  carefully, with each decision and how it was made kept for review:
  - **Papers** are identified by evidence: arXiv's own stamp on the page, a DOI in the PDF or its metadata (the record
    is accepted only when its title is on the PDF's pages), else a Crossref title search (accepted only when the title
    and the first author's surname are both on the pages).
  - **Supplementary files** (named SI, ESM, MOESM, mmc, supp…, or reading "Supplementary Information for…", Fig. S1)
    are attached to their paper, never added as papers: the paper their DOI or title names, else the paper beside them
    with the closest file name. A paper's page in the Library lists its supplementary files.
  - **Duplicates and versions** (the same file twice, an accepted manuscript beside the journal PDF) become one paper.
  - **The rest**: your AI reads the first page and says what it is and its title; that is looked up in Crossref and
    accepted only on the same checks. It never supplies a DOI. Text from your own PDFs goes only to the models your
    Agent settings allow for private data (a local model unless you allow online ones). Notes and slides are skipped;
    what is still unknown is kept, named from the PDF, under **Needs your check**, where you can give its DOI, attach
    it as supplementary material of a paper, keep it or ignore it.
  - PDFs stay where they are: the reader opens them from your folder. Ligatures in PDF text ("ﬂuids") no longer stop
    titles and names from matching.

## 0.44.4 (2026-11-17)

**Fixed**
- **Knowledge graph: bioRxiv papers' reference lists were not read from Crossref**, so a bioRxiv preprint linked only
  to the papers OpenAlex had matched. bioRxiv deposits its reference lists in Crossref (arXiv does not), and they are
  now used.

## 0.44.3 (2026-11-17)

**Added**
- **Knowledge graph: the publisher's reference lists too.** Besides OpenAlex, each paper with a journal DOI now gets the
  reference list its publisher deposited in Crossref (APS, Elsevier, IOP, EPL and most others share them); an arrow is
  drawn when either list cites the other paper. More citations are found, and the graph keeps working when OpenAlex's
  free daily allowance is used up.

**Fixed**
- **The citation lookup could wait for hours** when OpenAlex asked it to retry later; it now never waits more than 30
  seconds and stops at once when the daily allowance is used up, to go on another day.

## 0.44.2 (2026-11-17)

**Fixed**
- **Knowledge graph: an arrow seemed to point from an older paper to a newer one.** Toner and Tu's 1998 paper pointed to
  Vicsek's "Novel type of phase transition", which the library dated 2006 (its arXiv posting) though it was published in
  1995. Each paper now shows the year it was published (the journal version's, from Crossref), with the library's date
  noted when they differ. The convention is fixed and stated: **an arrow goes from the citing paper to the paper it
  cites**, and a reference that would point to a paper published years later is a wrong match and is left out (and
  counted).
- **A failed citation lookup no longer erases references found before**, and lookups stop at once when OpenAlex's free
  daily allowance is used up, instead of retrying for minutes.

**Added**
- **Timeline** (the graph's default for papers): older papers on the left, newer on the right, with a year axis, so every
  arrow points back in time. **Free** is the previous layout.
- **Open a page in a new window.** ⌘-click (Ctrl-click) or middle-click a page in the rail or a Desk tab (Feed, Radar,
  Peers…); or right-click it for **Open in new window**, **Open here** and **Copy link**. Desk tabs now have their own
  address (`/desk?tab=peers`).

## 0.44.1 (2026-11-17)

**Fixed**
- **Peers: a researcher with a common name could not be found.** Typing "Lena Vogel" listed only the eight people of that name
  with the most papers (a hospital, a hotel group…), not the physicist at ETH Zurich. Suggestions now come from
  OpenAlex's full author search, ranked by how close each person's fields are to yours (marked **your field**), with
  their institution and topics.

**Added**
- **A place in the name.** "Lena Vogel ETHZ", "Lena Vogel Zurich" or "Lena Vogel, ETH Zurich" lists only the
  researchers who worked there (the place is found by OpenAlex's institution search, abbreviations included). A name
  that is also a place ("Roland G Halden", "Anna Berlin") stays a name. Following the text as typed follows the
  name, with the place as the note.
- **Ask AI which one you mean.** When several researchers share the name, your AI (through Feynman) reads what you
  typed (places, abbreviations, a field), your research profile and the candidates' OpenAlex records, and picks the
  likeliest, with a reason. It can only choose among the researchers OpenAlex lists; following one ties the peer to
  that person, so only their papers come in.

## 0.44.0 (2026-11-17)

**Changed**
- **Knowledge graph: Papers · citations.** The graph now opens on your library as a citation network: every node is a
  library paper, and an arrow goes from a paper to each library paper in its reference list (OpenAlex; Crossref too since 0.44.3). Nothing else
  draws a line: no shared authors, tags or topics. Bigger nodes are cited by more of your papers; the panel lists what a
  paper cites and what cites it, how many of its references are in your library, the papers that connect to nothing,
  and those OpenAlex has no record of. **Whole desk** keeps the previous map of projects, notes, equations and the rest.
- **More accurate citations.** A paper's arXiv and journal versions, when both are in the library, are one node (the
  journal one), and a citation of either reaches it. Records are found by exact identifiers first (the paper's DOI,
  its arXiv DOI, the journal DOI arXiv lists) and by title only when the year and an author also agree, so a different
  paper with the same title is no longer taken. Papers not yet looked up are looked up when the graph opens; lookups
  made by the older rule, failed ones and empty ones are done again.

**Fixed**
- **Dragging a paper in the graph** (Knowledge graph and Library): it sprang back when released, and small nodes were
  hard to grab, so a drag often moved the whole graph. A paper you move now stays where you put it (**Release moved**
  lets them go), nodes are easier to grab, and the view no longer jumps to fit while you are working in it.

## 0.43.1 (2026-11-17)

**Fixed**
- **Peers showed the arXiv version of papers that are long published.** "Self-organized intracellular twisters" showed as
  arXiv 2304.02112 (2023), though it is in Nature Physics 20, 666–674 (2024). Each peer paper is now looked up in
  OpenAlex, which merges a paper's versions: once published, it shows the journal, volume, pages, year and journal DOI
  (the arXiv link stays, for the free PDF). A paper whose title changed on publication is matched in the peer's own
  record. A refresh does the same for each new paper. Papers that already had the journal DOI but still read "arXiv …"
  now show the journal too.
- **0.43.0 could not be installed**: the installers did not copy the new `peerid.py`.

## 0.43.0 (2026-11-17)

**Fixed**
- **Peers: a paper by someone else with the same name was listed as your peer's.** Lucien Moreau's list showed a 2024
  image-denoising paper by a different Lucien Moreau (General Electric India). Peers were matched by name only.

**Added**
- **Peers are tied to a person.** Each peer is linked to their OpenAlex record and ORCID, chosen automatically when the
  papers on your desk point clearly to one person (papers you wrote together weigh most), or by you: **Choose which …**
  lists every researcher with the name, with institution, topics and how many of your papers are theirs. The card shows
  who it is (institution, ORCID).
- **Every paper under a peer's name is checked**, each with its reason: OpenAlex links it to them; you are a
  co-author; or it shares co-authors with their confirmed papers (for preprints OpenAlex has not indexed yet). OpenAlex
  often splits one person into several records: a record with no ORCID in the same fields still counts as them; a
  record with its own ORCID and no co-author in common is someone else. Those papers leave the peer's list (nothing is
  deleted) and are listed under **Not them**, with **It is them** to undo. Papers nothing settles ask **Is this them?
  Yes / No**; your answer is final. A refresh checks each new paper before it is tagged.
- **All their papers.** The peer's card lists their whole publication record from OpenAlex (journals and preprints,
  every field; datasets and code left out), marking the ones on your desk, with **+ Library**. It follows **Recent
  means**: *any time* shows everything. Until now, Peers showed only the arXiv papers a refresh had fetched (40 at most,
  in your fields).

## 0.42.3 (2026-11-17)

**Added**
- **Journals: the official Impact Factor.** Clarivate's Journal Impact Factor is licensed data with no open source,
  so the desk cannot fetch it: add it once on a journal's page (**Impact Factor → Add it**: the value, its JCR year and,
  if you like, a link to where you found it). It shows as **JIF** on that journal's card everywhere, in the detail
  panel and in Saved, which can now be sorted by it. **Look it up ↗** searches the web for the figure.
- The open metric is now labelled **citations per paper (2-yr, OpenAlex)**, with a note on why it differs from the
  official figure.

**Fixed**
- **Journals: 0.42.2 cut the end off `journals.py`**, so a journal's page, By publisher, Saved and For my paper
  stopped working. They are back.

## 0.42.2 (2026-11-17)

**Fixed**
- **Journals: a search in the By publisher view listed publishers, not journals.** A name typed in the search now
  always shows journals; **By publisher** remains for browsing.
- **Journals: a name typed in the singular found nothing.** "communication physics" found no journal, because the
  search matches whole words. When a search finds fewer than three journals, it also tries one word at a time in the
  other number. "communication physics" now finds Communications Physics, "nature communication" Nature
  Communications and "physical review letter" Physical Review Letters.

## 0.42.1 (2026-11-17)

**New**
- **Models: set up and change**, a guide in the app (Guide) and in `docs/models-guide.md`. It covers:
  - Feynman's setup and its model commands (`setup`, `status`, `doctor`, `model list`, `login`, `logout`, `set`);
  - local models with Ollama;
  - which model does what in Research Desk;
  - changing the model in a chat;
  - what to do when a model fails.
- **Settings → AI models** shows the models Feynman can use now (from `feynman model list`), grouped by provider.
  - Choose which one does each job: **Your AI model** (Write's AI panel, briefings, Research suggestions, the Agent's
    default), **Quick jobs** (feed ranking) and **Longer writing**.
  - Set the **Fallbacks**. A fallback you are not signed in to is pointed out.
  - Before, these were only in `config.json`.

## 0.42.0 (2026-11-17)

**New**
- **Chat: Edit and Resend your messages.** Hover over a message of yours:
  - **Edit** lets you change it, and **Send edited** continues the chat from there with the new text;
  - **Resend** sends it again from the same point;
  - **Copy** copies it.

  The chat branches just before that message (Feynman's fork). The original conversation stays as it was, as its own
  chat in the list. This works in every chat: Feynman, Claude, ChatGPT and local models.
- **Chat: every skill and workflow Feynman has, listed.** The desk reads them from Feynman's own files: its 16 skills
  and 11 workflows, its add-ons, Context Mode, the Academic Research Skills, and the 14 Research Desk skills.
  - **The / menu** lists all of them, grouped, before a chat starts and in any chat. It also searches the
    descriptions.
  - **Skills → Everything Feynman can run** lists them by group, with a filter and a **Use** button.
  - A Feynman skill or workflow typed in a chat with another model offers to start a Feynman chat, since it needs
    Feynman's tools.

**Fixed**
- **The Agent re-used a paper's earlier reading only if the newest reading came from the chosen model.** A reading by
  that model from an earlier run was missed, and the paper was read again. This showed up only on Windows.
- **A pipeline test read a background job's result before Windows had saved it.** It now waits for the job.

## 0.41.1 (2026-11-17)

**New**
- **Choose the Agent's model for each run.** The **Model** menu above **Start** offers:
  - **Your AI through Feynman** (the AI you set up, for example Claude). This is the default. If it fails, the run
    falls back to your other models, then to local ones;
  - any model **on this computer** (Ollama). A local run uses only local models and never falls back to an online one.
  - The choice is remembered, and the run's header names it. Settings → Agent sets the default the same way.
  - Private text still goes only to local models unless you allowed otherwise.
  - A reading made by another model is not reused when you choose a different one.
- **The Agent guide is rewritten for the new workflows** (`docs/agent-guide.md`): choosing the model, Review papers
  with gaps and a review, Project critique, Weak points, and where Compare, Gaps and the Review Studio went.

## 0.41.0 (2026-11-17)

**Changed**
- **Compare, Gaps and the Review Studio are now part of the Agent.** They did the same work in three places, without
  the Agent's checks, record, approvals, resume or memory.
  - **Review papers** (the Agent's workflow, before *Evidence from papers*) takes up to 12 papers, or **Add a
    project's papers**. Its steps:
    - each paper is read, and every quote is checked against it;
    - **how the papers relate**, without AI: the Review Studio's years, venues, themes, citations and foundations;
    - a comparison;
    - optionally **Find gaps**: each gap must cite verified statements, with an OpenAlex count;
    - optionally **Write a literature review**: a sentence that cites no paper, or a paper not in the run, is removed;
    - a report;
    - with your approval, adding statements and gaps to a project. A gap becomes an open question.
  - **Send to Write** makes the review a LaTeX or Typst project with a `.bib`.
  - **Project critique** (a new workflow) is the project's model review: tensions, gaps and testable hypotheses that
    must name existing items. It runs on a local model unless you allowed others. You choose what is added.
- **Projects:** **Review its papers** and **Critique** buttons open the Agent with the project filled in. The Compare
  and Gaps tabs are gone. A new **Weak points** tab keeps the no-AI list of what the project's links leave weak.
- **Removed:** the sidebar's Compare, Gaps and Review studio entries and the Review Studio page. `/studio` opens Review
  papers; old Compare and Gaps links open the project.

**Fixed**
- **The Agent's memory of what you left out now follows your latest decision.** A statement you left out once and
  kept later is no longer flagged.

## 0.40.3 (2026-11-17)

**Changed**
- **The remaining list pages use the shared layout** (head, then bar, then content):
  - **Write:** the project list has a head with a count, and a filter by name once there are more than four projects.
  - **Notes:** the list's heading and search row are the shared head and bar.
  - **Equations:** a head naming the tag you are on, with a count; the search moved from the page header into the
    bar.
  - **Journal:** a head over the log; the box where you write is the bar.
  - **Inbox:** **New for you** and **Reading queue** heads; Papers, Talks and **Waiting in your projects** are section
    titles.
  - **Review Studio:** each tab (Papers, Overview, Evidence matrix, Review) has a head; **Add papers** is the bar.
  - **Agent:** a run's head row has the shared divider.
  - **How it is cited:** the paper is the head; the filters, search and sort are the bar.
- Pages that are tools rather than lists keep their own layout: the Write editor, the PDF reader, Chat, the Graph,
  Settings and the Guide.

## 0.40.2 (2026-11-17)

**New**
- **Peers: you decide what "recent" means.** **Recent means** in the Peers bar offers the last 1, 2, 3, 5 or 10
  years, or any time; it was a fixed 3 years.
  - Only recent papers are shown and counted: in the list, in the sorts and in each person's panel. **Show older**
    brings back the rest.
  - The next refresh fetches each peer's arXiv papers back to that year.
  - The choice is kept with your desk settings.

**Changed**
- **Talks and Journals use the shared layout:** a head, then a bar, then the content.
  - **Talks:** the head names the view and the shelf, topic, source or folder you are on, with a count. Search and
    **Save a link** moved into the bar. Sources has the same head style.
  - **Journals:** the head names the tab (Find journals, For my paper, Saved). The search is in the bar, shown on
    Find journals.

## 0.40.1 (2026-11-17)

**Changed**
- **The Library and Research pages use the Desk's layout:** a head (title, one line on what it is, a count or actions
  on the right), then a bar, then the content.
  - **Library:** the list's head names the shelf or tag you are on, with a line on what it holds and how many papers
    match. Search and **Add** moved from the page header into the bar under it. In the Graph view the bar floats over
    the graph, so search still works there.
  - **The PDFs view's head** uses the same style.
  - **Projects, Compare and Gaps:** each project tab (Map, Items, Suggestions, Compare, Gaps, Timeline, Files) has a
    head, with counts where they help. The Items and Timeline input rows use the bar's style. A new project's form
    has the same head.
  - The head, bar and section styles now live in the shared theme.

**New**
- **Peers: Newest paper first.** Peers are sorted by their most recent paper, and the list shows its month.
  - arXiv ids give the month (2609.30520 is September 2026) and bioRxiv DOIs the day; other papers give the year.
  - Each peer's papers are ordered the same way.
  - "Most new papers" is renamed **Most unread papers**.

## 0.40.0 (2026-11-17)

**Changed**
- **The Desk's tabs share one layout.** Feed, Radar, Peers, Topics and My research each have:
  - **a head:** the title, one line on what the tab is, and its main actions on the right. These are Radar's
    briefing buttons, Peers' **Suggest from my library**, and My research's Refresh, BibTeX, Publication list and
    Change records;
  - **a bar:** one row for the tab's input or filters. These are the Feed's filters, Radar's automatic briefing,
    **Follow someone** (now one row, not a card), **New topic** (also one row; Enter adds it) and **Add a paper of
    yours**;
  - **the content**, at one width, with section titles in one style (Trends, Watching, Papers, Co-authors).

  My research has a head like the others.

## 0.39.4 (2026-11-17)

**New**
- **Peers shows the papers you wrote together.**
  - A **Written with you** block lists each peer's papers with you, from My research (OpenAlex), each linked to the
    desk copy when there is one.
  - Peers you have written with are marked **with you** in the list.
  - A new sort, **Written with you first**, puts them at the top.

**Fixed**
- **A paper of yours with no authors on the desk is filled in from your record.** A PDF that could not be identified
  had no authors, so it never showed under your co-authors. Only empty fields are filled: authors, year, DOI and
  venue.
- **Names written surname first, such as "Moreau, Lucien", are read correctly.**

## 0.39.3 (2026-11-17)

**New**
- **Pitch black.** The dark theme can be pure black, for OLED screens and dark rooms.
  - Choose it in Settings → Appearance → **Dark background**, or with **Pitch black when dark** in the theme menu.
  - Panels are a shade above black and lines are dimmed, so the layout still reads. Accent colours are checked for
    contrast against black.
  - It applies whenever the dark theme is in use, including System at night.

**Fixed**
- **Settings saved at the same moment could corrupt `config.json`.** The desk then failed to read its settings.
  - Saves now go one at a time, and the file is replaced in one step, so it is never half-written.
  - A `config.json` that cannot be read is kept as a backup instead of being overwritten with an empty one.

## 0.39.2 (2026-11-17)

**Fixed**
- **The sidebar could not be opened in a narrow window.** Below 1180 px it folds to icons, and the fold button did
  nothing there. It now opens the sidebar over the page; the page keeps its width and your saved choice is unchanged.
  Click outside it, press Esc or press the button again to fold it. The button says **Open sidebar** or **Fold
  sidebar**, whichever it will do.

**New**
- **Peers can be sorted:** by surname (the default), by first name, by most papers, or by most new papers. The choice
  is remembered.

## 0.39.1 (2026-11-17)

**Changed**
- **The Journal is a plain log.** Write what you did and press **Add to log**.
  - Removed: the entry kinds (Idea, Decision, Result, Question, Blocker) and the templates.
  - Kept: the date, an optional project, the calendar, search and export.
  - Entries written with a kind keep their text; the kind is no longer shown, in project timelines or in exports.

## 0.39.0 (2026-11-17)

**Changed**
- **One design pattern on every page.** `theme.css` now sets a single type scale that every page uses:

  | Element | Size |
  |---|---|
  | Page title | 22 px |
  | Section title | 18 px |
  | Card title | 16 px |
  | Title of the item a detail pane shows | 19 px |
  | Empty-state title | 20 px |
  | Small uppercase label | 11 px, one letter-spacing |

  Each page used its own sizes before (section titles from 15 to 22 px; labels at three sizes). Every page header now
  has the same height, padding and note style.
- **The sidebar is regrouped:**
  - **Discover:** Inbox, Desk, Talks, Journals.
  - **Research:** Library, Projects, Compare, Gaps, Review studio, Agent, Graph, in the order of the work.
  - **Write:** Write, Notes, Equations, Journal, Chat.

  Notes, Equations and the Journal moved to Write.
- **Projects, Compare and Gaps name themselves.** The header and the window title said "Research" on all three. The
  project tab "Discover" is now "Gaps", like the sidebar. Home's button says Projects.

**Fixed**
- **The headers of Inbox, Journal and Agent were squeezed to 19 px** by a long page below them, clipping the title.
  Headers no longer shrink.

## 0.38.4 (2026-11-17)

**Changed**
- **Peers has two layers.**
  - On the left: everyone you follow, sorted by surname, with each person's number of papers and how many are new. A
    filter box appears once you follow more than eight.
  - On the right: the chosen person's papers, newest first, grouped by year, 15 at a time. The person's note, spelling
    hint, Feynman and Unfollow are with them.
  - A person's list includes papers they co-wrote with another peer; before, those showed under one peer only.
  - The choice is remembered.
- **Briefings say which model wrote them:** "Written by …" in the header, and in the briefing's own AI line. The
  Radar's line below covers only the search results (trends and watched works).

## 0.38.3 (2026-11-17)

**New**
- **Disclosure lines under AI-written and search-found results**, so everyone reading knows what they are looking at.
  - **AI-generated:** written by a language model. It can be incomplete or wrong, is not professional advice, and should
    be checked against the sources before anyone relies on it or cites it.
  - **Search results:** found and ranked automatically, with where they came from. They are not complete, and being
    listed is not an endorsement.
  - The lines are on:
    - the Desk feed, Radar, Peers, Topics and My research;
    - Home's important papers and the Inbox;
    - Research suggestions, Compare and Gaps;
    - the Review Studio and the Agent;
    - Write's AI panel and Chat;
    - Citation contexts, Journals and Talks.
  - Each line stays at the bottom of its result as the result changes, and is left out while there is nothing to show.

## 0.38.2 (2026-11-17)

**New**
- **Follow or unfollow from an author's name.** Click any author on a paper, in the Desk feed, the Library, the Inbox or
  the PDF reader. A small menu shows:
  - whether you follow this person: any spelling counts, so "R. G. Halden" is the "Roland G. Halden" you follow;
  - how many of their papers are on your desk;
  - **Follow** or **Unfollow**, with links to Peers and to their papers in your library.
- The Library opens on a search when its address has `?q=`.

## 0.38.1 (2026-11-17)

**New**
- **Suggestions as you type a peer's name.**
  - **On your desk** lists authors of your papers, with how many papers each has. Other spellings are merged, so
    "R. G. Halden" and "Roland G. Halden" show once.
  - **Researchers (OpenAlex)** lists others, with their institution and number of works.
  - Use ↑ ↓ and Enter, or click.
- **Suggestions as you type in Radar → Watching:** institutions, journals or topics from OpenAlex. Choosing one starts
  watching it. Autocomplete finds names that start like the text ("syracuse"); search finds words anywhere ("max planck
  dynamics").

**Fixed**
- **A peer followed under another spelling found none of their papers.** Names are matched as the same person when:
  - the given names are in a different order ("Christina M Bellandi" and "M. Cristina Bellandi");
  - a given name is spelt a little differently (Christina, Cristina);
  - an initial stands for a full name.

  "J. Smith" is still not "Anne J. Smith", and Weilan Lu is still not Wei Lu. Peers you already follow are matched again
  when Research Desk starts.
- **When most of a peer's papers write their name differently**, the peer's card says so. **Use that spelling** makes
  the arXiv searches use it too.
- **A person followed twice under two spellings** is pointed out on the second card, which offers to unfollow it.
  Spellings that differ only by accents are not flagged.

## 0.38.0 (2026-11-17)

**New**
- **The Agent has a memory.** It is search, not training: the model does not change.
  - **Papers read before are not read again.** The same text, asked the same way, re-uses the earlier reading: no
    model call. Every quote is still checked again. Tick **Read again** to ask the model anew.
  - **Find what your desk already knows:** a new step in both workflows lists verified statements from other papers
    that say something close. They appear in the report, under each statement, and next to manuscript claims.
  - **What you left out is remembered.** When a later run proposes the same words from the same paper, it comes back
    unticked and marked.
  - **Memory search** on the Agent page: every statement, by words, with its status, paper and page. Identical
    statements found by several runs show once.
  - **By meaning** with a local embedding model. Settings → Agent → Memory can download one through Ollama
    (nomic-embed-text or all-minilm), only when you click. Vectors are made on your computer; nothing is sent.
- **Home greets you by name:** *Welcome, …. Let's research!* **Edit name** changes it. It starts from the first name in
  Me if you set one.
- **A simple guide to the Agent** with examples and contents: `docs/agent-guide.md`, and the Guide's Agent topic.

**Changed**
- Both workflows are at version 2, with a new recall step. A paused run made by version 1 cannot be resumed into the
  new steps; it says so, and you start it again.

## 0.37.0 (2026-11-14)

**New**
- **Agent** (under Research): workflows that read, check and propose. They run in the background, and every step is
  on record.
  - **Evidence from papers.**
    - Each paper's text is kept as a hashed version.
    - Every quote a model gives is looked up in that version: a quote that is found is kept in the paper's own words,
      with its page and offsets; one that is not is set aside.
    - A comparison cites only verified statements and is labelled as the model's interpretation.
    - With your approval, the statements go into a Research project. You choose which.
  - **Manuscript audit.** References and cited sentences are checked against their sources. Each claim is kept with
    its passage. Optionally, a local model reads whether each passage supports its claim.
  - **Epistemic status** on every statement: the paper says, model interpretation, yours, established. Only your
    approval and a verified passage make a statement established.
  - **Approvals:** a step that would change your desk stops and shows exactly what it will add.
  - **Record:** every model call (full prompt and reply, failed and invalid attempts included), every tool call and
    every approval.
  - **Resume and cancel:** a run stopped by an error, or by Research Desk closing, resumes without doing any step's
    writes twice.
  - **Export and replay:** the run as an RO-Crate, and a replay of its checks without a model.
- **Settings → Agent:**
  - the agent's model;
  - whether external models may read private text (off by default: private text goes only to local models);
  - network access;
  - a budget of model calls per run.

**Fixed**
- **A quote that negates its passage is no longer a close match.** "The radius never saturates" matched "the radius
  saturates", since the two share most of their terms. The check affects Research suggestions, Compare, the Review
  Studio, Gaps and the Agent.
  - On 15 arXiv papers, 335 of 375 quotes with an inserted "not" are now rejected, against 245 before.
  - 3 of 835 light paraphrases are lost.

**Tests**
- `tests/check_agent.py` runs the agent with a stand-in model, offline, on Linux and Windows. It checks:
  - set-aside quotes;
  - the promotion rule;
  - approvals;
  - the data policy;
  - resume after a failure and after a stop, without duplicate writes;
  - invalid replies;
  - the budget;
  - replay, including a changed text being caught;
  - the export.

## 0.36.2 (2026-11-14)

**Fixed**
- **Research suggestions kept no page numbers.** The text cleaning removed the page breaks, so every suggestion's
  passage had no page. Pages are kept now.
- **Quotes are checked against the text the model was shown,** without the reference list. Before, a quote copied from
  a reference entry could pass as the paper's own words.
- **Background job results stay valid JSON.** Oversized results are noted by size rather than cut off. Failed jobs are
  recorded with their error, and a job running when Research Desk stopped reads as interrupted. Job results can be read
  back after a restart.

**New**
- **Settings → Model calls:** every call Research Desk made to a model, with its purpose, model, backend, outcome and
  duration, including failed attempts and fallbacks. The prompt's size and hash are kept, not the prompt.
- **The comparison keeps the model that wrote its synthesis.**
- **The database has a schema version,** with a list of numbered migrations for future changes to stored data.

**Tests**
- `tests/check_pipelines.py` runs the AI pipelines with a stand-in model, offline, on Linux and Windows. It covers
  invented and altered quotes, quotes from the reference list, wrong pages, one-paper contradictions, invented ids,
  uncited review sentences, gaps that cite nothing, model fallbacks, and failed, oversized and interrupted jobs.

## 0.36.1 (2026-11-14)

**Fixed**
- **Quotes with a wrong number no longer pass as a paper's words.**
  - The quote check ignored decimal points, signs and comparisons, so "39.2" matched "3.92" and "p>0.05" matched
    "p<0.05" as word for word.
  - Numbers are now compared as they read (decimals, thousands, signs, comparisons, ranges, percentages).
  - A passage that shares a quote's words but not its numbers is now "not found", with the numbers named.
  - This affects every check built on it: Research suggestions, Compare, Gaps, the Review Studio and Radar briefings.
  - On 1,720 faithful quotes from real papers the results are unchanged. Of 612 quotes with one number changed, none
    now pass as word for word (34 did) and 542 are rejected (71 were).

**Docs**
- `docs/`: an audit of how Research Desk uses AI today, a design for a first-party research agent with a roadmap, a
  novelty assessment and an evaluation plan.

## 0.36.0 (2026-11-14)

**New**
- **Knowledge graph**: the whole desk as one graph: papers, projects and their items, notes, equations, talks,
  manuscripts, reviews, topics and people, linked only by what the desk records (citations, project links,
  highlights sent to notes and projects, notes quoting papers, equations two papers share, papers a manuscript cites,
  papers in a review…). Focus on a node and its neighbours, find the path between two things, and see the most
  connected things, open questions with nothing linked, bridges between projects and papers not yet in your work.

## 0.35.0 (2026-11-14)

**New**
- **Citation Context Explorer**: **How it's cited** on a Library paper (and **Cited by…** in the reader) shows the
  sentences in which other papers cite it, with the page, the citation marked, and a label from cue words
  (supporting, contrasting, uses its method, mentions). The 40 most-cited open-access citing papers are read, each
  once; the paper is found in their reference lists, numbered or author-year, with or without titles. No AI.

## 0.34.0 (2026-11-14)

**New**
- **Review Studio**: a literature review of a collection of library papers (by search, tag, project, reading queue
  or one by one, up to 40). Without AI: papers by year and venue, themes that group them, the lineage (who cites whom
  among them) and the foundations they share. With your model: an evidence matrix (each paper read once and kept,
  from the PDF on your desk when there is one; every quote checked against the paper, with its page) and a review
  from it, organised around the themes, every sentence citing its papers, sent to Write as LaTeX or Typst with a .bib.
- Compare and the Studio share one export to Write.

## 0.33.0 (2026-11-14)

**New**
- **Research Journal**: a dated log in your words, each entry a log, idea, decision, result, question or blocker,
  optionally tied to a Research project (it then appears on the project's timeline and follows edits and deletions).
  Templates, Markdown and math. Each day shows what you did on the desk that day, from the desk's own records
  (highlights, notes, project changes, writing, papers added, talks saved). Month calendar, search, project filter,
  export of a week, a month or everything as Markdown.

**Fixed**
- A desk from before 0.9 still has the old Mentor's `journal` table: the Research Journal keeps its entries in
  `research_journal` beside it, so the desk starts (the first 0.33.0 did not), and that old table is left as it was.

## 0.32.0 (2026-11-14)

**New**
- **Inbox**: everything new and not dealt with yet, in one place: papers from the feed, peers, topics and Radar in
  the last two weeks (closest first, by day), new talks, and AI suggestions waiting in your projects. **Queue**,
  **Save** or **Dismiss** each (dismissing teaches the ranking), with undo; keyboard triage (j, k, q, s, x, Enter, o,
  u). The sidebar shows how many wait.
- **Reading queue**: the papers you mean to read, in your order (drag, or ↑ to the top), with **Read** and **✓**
  (marked read, out of the queue). **Queue** in the reader and on Library papers; Home lists the queue first.

## 0.31.0 (2026-11-14)

**New**
- **Highlights go into Notes and Research projects.** From a highlight, **Send to → Note…** (a new note or an existing
  one) or **Research project…** (as a claim, result, method, assumption, open question, hypothesis, concept,
  equation or note). The passage is quoted with a source link, *Author et al., year, p. N*, that opens the reader at
  that exact highlight, and each highlight shows the notes and project items made from it. **Save all as a note**
  turns a paper's highlights into one linked note.
- **Back and Forward** at the top of the sidebar on every page, like a browser, greyed out when there is nowhere to
  go. The reader's own back link is gone.
- Notes and Research render Markdown links to the desk's own pages (`[text](/reader?…)`) as links.

## 0.30.1 (2026-11-14)

**New**
- **Open PDFs from your computer.** **Library → PDFs** lists the newest PDFs in Downloads (and any folders you add),
  each with **Read**; **Open a PDF…** or a PDF dropped on the Library or the reader opens any file.
- **Open With → Research Desk** on the Mac: the app is registered as a PDF viewer (as an alternative, so Preview stays
  the default), and a PDF opened from Finder or dropped on the Dock icon opens in the reader. Run the installer again
  to update the app.
- A PDF becomes its library paper: the arXiv id or DOI on its first pages is looked up and accepted only when the
  record's title is on those pages; otherwise it keeps its own title. The same file opens the same paper again, and a
  paper that already has its PDF keeps it, so highlights stay in place.

**Changed**
- The Mac app's window background matches the new themes while a page loads.

## 0.30.0 (2026-11-14)

**New**
- **The PDF reader.** **Read** on a Library paper (and on Home) opens it: its open PDF found and kept for you (arXiv,
  then the open-access copies OpenAlex lists), or a PDF you add for a paper with none. Large pages, page and zoom
  controls, keyboard paging, search across the paper, your place remembered, dark pages for the dark theme.
- **Highlights and notes** in four colours, placed by page fractions so they stay put at any zoom; notes on any
  highlight; all of them listed by page, and exported as Markdown.
- **A side panel** with the paper's **contents**, **equations** (from its LaTeX source, with their pages and the same
  or close forms in your other papers), **references** (OpenAlex, with those in your library marked, one click to
  add or read) and **figures and tables** (by their captions). It resizes and hides (⌘. / Ctrl+.).
- No AI in the reader. PDF.js (Apache 2.0, already used by Write) draws the pages.

## 0.29.1 (2026-11-14)

**Changed**
- **Home** is laid out on purpose instead of in whatever columns fit: the work in progress on the left (active
  projects, papers waiting to be read, this week's important papers), the short lists on the right (open questions,
  manuscripts), each column stacking on its own so no card leaves a gap under it. A line at the top counts each at a
  glance. Projects are rows: the project and its question, then where it stands. In a narrow window it is one column,
  with the open questions right after the projects.

## 0.29.0 (2026-11-14)

**Redesign**
- A new look throughout: an editorial, paper-like **light theme** (warm paper, white pages, sage accents) and a
  **dark theme** designed for long reading, built on one set of design tokens in `theme.css`. Serif titles, hairline
  dividers instead of boxes, restrained corners, no blur, glow, gradients or drifting background.
- The **feed**, the **Library**, **Talks** and **Journals** read as lists divided by hairlines, the titles leading; the
  Desk's tabs are words over a line, the open one underlined.
- **Sidebar**: flush with the window edge, labelled, in groups (Discover, Research, Write), with **Compare** and
  **Gaps** leading straight to those views of a Research project, and **Settings** at its foot. It folds to icons
  (⌘\\ / Ctrl+\\) and does so by itself in a narrow window.
- Side panels (a Library paper, a talk, a journal, an equation) can be resized by dragging their left edge.

**New**
- **Settings → Appearance**: theme (Light, Dark, System), an **accent colour for each theme** from a curated palette
  (Sage, Forest, Ocean, Slate blue, Burgundy, Terracotta, Amber, Violet, Graphite), a colour picker or a HEX code,
  with live previews of both themes; subtle or prominent accent; sidebar open or folded; restore the defaults. The
  ◐ menu in every header has the theme and the palette too.
- Every shade the interface uses is derived from the chosen colour and adjusted until it meets WCAG contrast on that
  theme (4.5:1 for text, 3:1 for controls), so no choice makes the app unreadable. Settings shows the contrast.
- Preferences apply at once to every open page and are kept on the desk (`appearance` in `config.json`), so they hold
  after a restart and are the same in the Mac app and every browser.

## 0.28.1 (2026-11-14)

**Changed**
- **Notes** is its own page (`/notes`), no longer a Desk tab, and the header names the page you are on: **Desk** or
  **Notes**, not "Research Desk". Old `/?tab=notes` links open Notes. On the Desk, Alt+1 to Alt+5 switch tabs; Alt+N
  still starts a note.

## 0.28.0 (2026-11-14)

**New**
- **Home**, where Research Desk now opens: active research projects and where each stands (open questions,
  hypotheses, results, suggestions to review, the last change), papers waiting to be read, manuscripts in progress,
  important papers found this week, and the open questions of all projects. It reads only your own desk. The feed
  moved to **Desk** (`/desk`); old `/?tab=` links still work.
- **Equations across papers.** A library paper on arXiv shows its equations, read from its LaTeX source, each linked
  to the same or close forms in your other library papers: earlier or later, whether one cites the other, what
  differs, and the earliest paper in your library with that form. No AI: the LaTeX is normalised and compared piece
  by piece. **Read the other papers** reads the whole library's equations. Any saved equation on the Equations page
  shows the same matches, and any matched equation can be saved to Equations.

**README**
- What makes Research Desk different: discovery, evidence-grounded analysis and manuscript writing in one workspace.

## 0.27.3 (2026-11-13)

**Fixed**
- Talks: the page was blank since 0.26.0 (an apostrophe in the topics text ended a JavaScript string early). Your
  talks, topics and channels were never lost; they show again.

**Tests**
- `tests/check_pages.py` checks every page's JavaScript with `node --check`, on Linux and Windows in CI, so a syntax
  error that blanks a page fails the build.

## 0.27.2 (2026-11-13)

**New**
- Chat: **⋯** on every chat in the list, or a right-click, offers **Rename**, **Move to folder** and **Delete**. Rename
  edits the name in place (Enter saves, Esc cancels, an empty name shows the first message again), and works for any
  chat, not only the open one; double-clicking a chat's name also renames it.

## 0.27.1 (2026-11-13)

**Guide**
- "Check an answer's sources: how it works": each step of the check, what it looks up where, the order it tries
  for full text, how passages are matched and what each label's thresholds are.
- "Where the data comes from": the service behind every page, how papers are ranked, how anything a model writes is
  checked against the papers, and what leaves your computer.

## 0.27.0 (2026-11-13)

**New**
- Write, laid out like Overleaf (everything except its sharing features).
  - **☰ Menu**: downloads (source .zip, PDF, a folder) and actions (word count, copy project, save as template,
    search). Settings: compiler, main document, auto compile, spell check, auto-complete, auto-close brackets, font
    size, font family, line height, Vim or Emacs key bindings, layout and file panel. Help: keyboard shortcuts and
    the guide.
  - **The file panel hides** (▤ in the editor toolbar, « in the panel, or ⌘⌥B), and its Files and Outline sections
    fold.
  - **Search all files** of the project (⌘⇧F): every match with its file and line; clicking one jumps there.
  - **Symbol palette** (Ω): Greek letters, operators, relations, arrows, logic and sets, and structures. It inserts
    LaTeX, or Typst in a .typ file.
  - **→ / ← on the divider** between the source and the PDF jump either way.
  - **PDF in a separate window** (⧉). It refreshes on every compile, and double-clicking it opens the source in the
    editor window. The Mac app opens it as a second window; after updating, quit and reopen the app.

## 0.26.2 (2026-11-13)

**New**
- Write: **Source · Split · PDF** in the toolbar shows the source alone, both side by side, or the PDF alone
  (⌘⌥1 / ⌘⌥2 / ⌘⌥3, or Ctrl+Alt on Windows and Linux). The choice is remembered. Logs, History and AI still open
  in Source view, and jumping between the PDF and the source switches to Split.

## 0.26.1 (2026-11-13)

**Fixed**
- **The feed no longer comes up empty when the AI fails.** If Feynman is installed but every ranking call fails
  (signed out, out of quota, offline), the refresh now adds the papers that name your search terms instead of
  nothing. The Desk says the AI model could not be reached and how to sign in again.
- The Library's "Find citation links" message named Semantic Scholar; the links come from OpenAlex.

**Changed**
- New README screenshots of the current app (all eleven), with a fictional computational neuroscientist.
- When the AI cannot be reached, keyword-ranked papers say so ("sign in to Feynman again") instead of asking you to set Feynman up.

## 0.26.0 (2026-11-13)

**New**
- **Start from a field.** Set-up offers twelve field starter packs. Choosing one fills in the arXiv and bioRxiv
  categories and example keywords, and adds that field's lecture channels and podcasts to Talks, with its topics.
  The fields: biophysics & soft matter; condensed matter & statistical physics; quantum, particle & gravitational
  physics; astronomy; chemistry & materials; molecular & cell biology; neuroscience; ecology & evolution; earth &
  climate; computer science & AI; mathematics; medicine. Every channel was checked when it was added.
  Talks › Sources adds any field's channels later. The packs are in `fields.json`.

**Changed**
- **Nothing from one researcher's field is preloaded.** New installs start Talks with general science channels and
  podcasts, the general "giving talks" topic and four starter picks on giving talks. The active-matter and biophysics
  channels, topics and picks moved into the *Biophysics & soft matter* pack. Existing installs keep their channels
  and picks; to keep the old topics, set them under Talks › Sources › Your topics.
- The server's default port is now **8780**.
- Examples use a well-known scientist (Marie Curie) instead of a real user's name.

## 0.25.1 (2026-11-10)

**Fixed**
- **The feed works without AI.** With no model set up (Feynman or an API key), a refresh used to add nothing. It now
  adds the papers that name your search terms, ranked by them, with a plain reason, and the Desk says why and how to
  get AI ranking.
- **Talks follow your own field.** Talks kept videos on the topics Research Desk ships with (active matter,
  biophysics, statistical mechanics) on every computer.
  - **Your topics** in Talks › Sources: edit the keywords, or **Fill from my research profile**.
  - A new install takes its topics from its first set-up and checks for talks on them at once.
  - Starter picks that do not fit are hidden, and the shipped channels stop keeping everything.

## 0.25.0 (2026-11-10)

**New**
- Research: **Compare** 2 to 6 papers of a project side by side, with page-cited evidence.
  - Each paper is read for its objective, hypotheses, system, key equations, assumptions, methods, conditions,
    findings, limitations and future work. Every statement's quote is looked up in the paper and shown with the
    paper's own words and page (✓ word for word, ≈ close); statements whose quote is not found are set aside.
  - The comparison (agreements, similarities, differences, apparent contradictions with why the papers may differ) is
    labelled as the model's reading and cites only checked statements; a contradiction must cite two papers.
  - **Lineage** from OpenAlex, without AI: who cites whom, and the references they share.
  - **Record a contradiction in the map**: both sides become linked items, each stated by its paper.
  - **Literature review** from the checked statements, a citation after every sentence (uncited ones removed), opened
    in **Write** as a LaTeX or Typst project with a `.bib` of the papers.
- Research: **Gaps** in compared papers (Discover › Find gaps).
  - Built from the limitations and future work the papers state, a table of conditions by paper (no AI) marking those
    only one paper studied, and conflicts.
  - Each gap has a type, evidence with pages, a research question, a testable hypothesis, an OpenAlex count, a
    **confidence worked out by rules**, and the **search's limits**. Gaps without checked evidence are dropped.
  - Accepting one adds the question, derived from its papers, and the hypothesis that answers it.

## 0.24.0 (2026-11-10)

**New**
- **Radar** on the Desk: what is new for you, and why it matters.
  - **Watching**: institutions and labs, journals, and research topics, found through OpenAlex. Their new works join
    every refresh and are ranked like the rest of the feed, tagged ◉ with what brought them. People stay in Peers.
  - **Journals beyond arXiv**: OpenAlex is also searched for your search terms, so journal-only papers reach the feed
    (switch it off on the Radar).
  - **Your projects in the ranking**: the active Research projects' questions and hypotheses are part of what each
    paper is ranked against. A paper that bears on one is tagged ◆ with the project, and **Add to a Research
    project** in any paper's menu puts it there.
  - **Briefings**, daily or weekly, by button or automatically after a refresh. Each briefing has a headline, the
    papers worth your time with what each **reports** (with its sentence from the abstract, checked word for word),
    why it matters to you and which project it bears on (marked **AI**), plus themes, new methods and connections
    across fields. Highlights naming papers outside the period are dropped.
  - **Trends**, with no AI: OpenAlex works per year for each search term and watched topic, and the change on three
    years before.
- Passages found in papers now carry their **PDF page** (Suggestions show "p. N").

## 0.23.1 (2026-11-10)

**New**
- Write: a **Conference abstract** template in LaTeX (*Talks & posters*) and in Typst. It fits one page: several
  authors with numbered affiliations and full addresses, a corresponding author with their email, keywords, an
  optional figure and two or three references. In LaTeX, authors and affiliations use `authblk`; in Typst you list
  them once and the numbering is worked out for you.

## 0.23.0 (2026-10-27)

**New**
- Write: **Typst** as well as LaTeX. A project whose main file is a `.typ` compiles with Typst 0.15.1, which
  Research Desk installs under **Engines** (pinned, checksum-checked). It comes with four Typst templates (article,
  two-column paper, thesis or report, slides).
  - The editor supports Typst: highlighting, an outline of `=` headings, `@` completion for citation keys and labels,
    Typst inserts (heading, lists, equation, figure, table, bold, italic) and `//` comments.
  - References are `.bib` files with Typst's own styles; Cite inserts `@key`; the reference list is added with one
    button.
  - Errors link to their file and line. The AI panel writes Typst, word count reads it, and Check sources checks its
    citations.
  - Typst has no SyncTeX, so the PDF ↔ source jump stays LaTeX only.
- "LaTeX engines" is now **Engines**, and covers Typst too.

## 0.22.3 (2026-10-27)

**Fixed**
- The Mac and Linux installer did not copy the new logo into the app, so pages showed no logo after installing.

## 0.22.2 (2026-10-27)

**Changed**
- A new logo: a magnifying glass with an orbit of linked nodes. It is in the page headers and sidebar, the chat's
  welcome screen, the browser tab icon, the Mac app and Dock icon, notifications, the Windows shortcut, the Linux menu
  entry and the README. `assets/make_icons.py` makes every icon from `assets/logo-source.png`.

## 0.22.1 (2026-10-27)

**Removed**
- Methods is no longer on the Desk. The feed refresh no longer writes method lessons, which saves model calls, and ⌘K
  no longer lists them. Lessons already written stay in the database. Papers still show when they use a method you
  could borrow.

**Fixed**
- Chat: the model and thinking menus and the send button under the message box were squeezed out of sight. The
  context-window meter's style also matched the box's toolbar.
- Chat: on windows narrower than 1180 px, the assistants not in use showed as bare dots. They now keep a short name
  (Local, Ollama).

## 0.22.0 (2026-10-24)

**New**
- Research: **Discover**, where a project is weak and what to do next.
  - **From your links**, with no AI: unsettled contradictions, hypotheses with evidence both ways or none,
    statuses with no evidence linked, assumptions that other items rest on but nothing supports, refuted items still
    in use, open questions nothing answers, results tied to no hypothesis, unlinked items.
  - **Review the project**, with AI: tensions between two of your items, testable hypotheses (prediction, test,
    falsified if) and gaps. Every item named is checked to exist; each gap and hypothesis comes with an OpenAlex count
    of the matching literature (all time and the last five years) and its most cited works. Accept a tension as a
    *contradicts* link, a gap as an open question, a hypothesis as a new hypothesis linked to what it builds on.

## 0.21.0 (2026-10-24)

**New**
- Research: **suggestions from a paper**. A model reads the paper's open text with the project's question in mind and
  proposes claims, results, methods, assumptions, concepts, equations and open questions, each with a quote. Research
  Desk looks up every quote in the paper itself, without AI. The new **Suggestions** tab shows the passage found in
  the paper, with the quoted words highlighted, marked *found word for word*, *close passage* or *not in the paper*;
  the last are set apart as likely invented. Edit, accept or reject each; an accepted item keeps the passage and is
  linked to its paper (*states*). Start it from the Items tab (**Suggest from a paper…**, any DOI or arXiv id) or
  from a paper in the project (**Suggest items**).

## 0.20.0 (2026-10-24)

**New**
- **Research**, a page in the sidebar for your research projects: their memory, kept by you.
  - Each project has a question and a hypothesis.
  - Items of nine kinds: open question, hypothesis, claim, result, method, assumption, concept, equation and file. You can also add papers, notes, equations, talks, chats and Write projects from the desk.
  - Typed links between items (*supports*, *contradicts*, *uses*, *is derived from*, *tests*, *assumes*, *states*, *answers*, *is related to*), drawn as a map.
  - Status on hypotheses, claims and questions.
  - A dated timeline that records every change and takes your own log entries and milestones, including past dates.
  - A project folder for code, parameters, outputs and figures. Research Desk never changes or deletes them.
  - **Discuss in Chat** and **Export .md**.
- Chats with tools can read your research projects (`research_projects`, `research_project`).
- ⌘K search finds research projects and their items.

## 0.19.3 (2026-10-24)

**Changed**
- My research lives on the Desk only (its tab next to Notes); it is no longer in the sidebar.

## 0.19.2 (2026-10-24)

**Fixed**
- Mac app: saving any file (BibTeX and the publication list, note and chat exports, equation images, Talks) could
  fail. A link that turns into a download ends its page load as "interrupted", which the app took for a stopped
  server: it restarted the server and replaced the page with "Starting Research Desk…". It now ignores that.

## 0.19.1 (2026-10-24)

**New**
- My research: your own research areas (like Google Scholar's interests), shown instead of the topics OpenAlex
  assigns; **Edit** to change them.

**Fixed**
- My research stayed on "Loading" when the Desk opened straight onto it.

## 0.19.0 (2026-10-24)

**New**
- **My research**, your profile on the Desk and in the sidebar, like Google Scholar's: papers with citations,
  h-index and i10-index (all time and the last five years), citations per year, topics, ORCID and co-authors, from
  OpenAlex. Find your record by name; confirm works that carry your name but sit on no record; add papers by DOI or
  arXiv id; hide what is not yours; add your papers to your library; export BibTeX or a publication list for a CV.

## 0.18.3 (2026-10-22)

**Fixed**
- An open window kept running the code it had loaded, so fixes did not show until a reload. Every page now checks for
  an update (on focus and every two minutes) and offers **Reload**.

## 0.18.2 (2026-10-22)

**Fixed**
- On the Desk, the sidebar's Library, Talks, Chat, Equations, Write, Journals and Guide links switched to the Notes tab
  instead of opening their page.
- Marking a paper read (or not for me) took it out of "Unread new" with no sign of where it went: a message now says,
  with Undo.
- The ⋯ menu on a paper did not open reliably in the Mac app (Safari's engine); it is a plain button and menu now.

## 0.18.1 (2026-10-22)

**Changed**
- Talks, Journals and Equations use the same cards as the feed and the library: more room, larger titles, readable
  details, and a clear outline on the one you have open.

## 0.18.0 (2026-10-22)

**Changed**
- **One sidebar on every page**: Desk, Notes, Library, Talks, Chat, Equations, Write, Journals, Guide and Search, with
  the current page marked; a bar along the bottom on narrow windows. The page links scattered across each header are gone.
- **Calmer paper cards** in the feed: Save as the one main button, Read, Useful and Not for me as small toggles, the rest
  (Reading now, Feynman summary, Ask Feynman) in a ⋯ menu; the "why it matters" line stands out. Library items are cards too.
- **More readable text**: secondary and faint text has more contrast in both themes.

## 0.17.1 (2026-10-21)

**Fixed**
- macOS notifications show Research Desk's name and orb icon instead of Script Editor's: they come from a small
  notifier applet the installer builds next to your data, with osascript only as a fallback.

## 0.17.0 (2026-10-19)

**New**
- **Folders for saved talks**: sort saved talks into folders (a course, a journal club, a project) by dragging them or
  from a talk's panel; links saved while a folder is open go into it. Export one folder, or everything grouped by
  folder, as Markdown. Deleting a folder keeps its talks saved.
- **Chat folders**: make folders in the chat list, drag chats onto them or move them with ▸, and new chats go into the
  open folder. Rename and delete folders (chats are kept); search looks through all of them.

## 0.16.0 (2026-10-19)

**New**
- **Talks**: seminars, lectures and podcast episodes on your topics in one place, from YouTube channels and podcasts
  (ICTS, Isaac Newton Institute, MPIPKS, BPPB Seminar, Flatiron, Simons, SFI, APS, MIT OpenCourseWare, TED, the Alda
  Center; COMPLEXITY, Mind & Matter, Physics World Weekly, Quanta, The Joy of Why, Nature).
  - Checked once a week by the scheduled refresh (and at start-up when a week was missed), with a notification of
    how many are new. Only items on your topics are kept, with no AI: active matter, collective behaviour,
    cytoskeleton and motors, tissues and morphogenesis, cell mechanics, biophysics, statistical mechanics and giving
    talks.
  - Watch YouTube talks and play episodes on the page. ☆ saves one, with a status, tags and notes; paste any link to
    save it; Ask Feynman about it; export your saved talks as Markdown.
  - Sources: add a YouTube channel, a podcast feed, an Apple Podcasts link or a podcast's name.
  - 19 starter picks, among them Kardar's statistical mechanics courses, Patrick Winston's *How to Speak* and Uri
    Alon on giving a good talk.
  - In every page header, in ⌘K search (saved talks and the rest), in the guide and in the Mac app's Go menu (⌘7).
  - `desk.py talks` checks now; `desk.py talks-rescore` applies changed topics.

## 0.15.0 (2026-10-17)

**New**
- **Notes: equations, images, pasting and export.**
  - *Split* view with a live typeset preview, and a toolbar for formatting, inline and display equations (⌘E, ⌘⇧E) and
    equations from your Equations library.
  - Images by paste, drop or file picker, kept with the note.
  - Pasting from web pages, Word and Google Docs turns into Markdown, with equations as LaTeX (Wikipedia, KaTeX,
    MathJax, MathML) and the pictures copied in.
  - Export as PDF (typeset with LaTeX), Word (editable equations through Pandoc when installed) or Markdown (zipped
    with its images).



**New**
- **✓ Check sources** under every chat reply, with no AI in the check: each citation (DOI, arXiv id, [n], author and
  year) is looked up and flagged if it does not exist or its record differs; the cited paper's open full text (arXiv,
  open PDF, Europe PMC) or abstract is fetched, and the passage that best matches the claim is shown with the shared
  terms marked. Every claim gets an honest label, and statements with no citation are listed as unsupported.
- **Write → References → Check**: every .bib entry against its real record (with Add DOI when one is found), cited keys
  with no entry, and every sentence that cites against the passage in the source.

**Fixed**
- A failed TinyTeX download says what went wrong and what to do (a network that refuses GitHub's download server, no
  connection, a release that is gone) instead of a bare SSL error.



**New**
- **Local models can reach the internet and the research databases.**
  - Ollama models that can use tools (Qwen 3, Llama 3.1+, Mistral, Gemma 4…) get web search and page reading
    (pi-web-access, keyless: Exa, then DuckDuckGo), plus the desk's read-only research tools: OpenAlex, Semantic
    Scholar, PubMed, Europe PMC and INSPIRE search, paper details, citations, `verify_citation`, and your library,
    notes, equations and papers.
  - Models that cannot use tools get **sources attached** instead: Research Desk searches OpenAlex and your library
    for each message, the model cites them as [1], [2], and they appear under your message.
  - A chip next to the model picker shows which mode a chat is in; switching model reconnects it, keeping the
    conversation. Both can be turned off in Chat → Instructions & models.
- **Feynman · local**: the research agent on a local Ollama model, with all its tools.
- README: a full account of what runs where, which services each part contacts, and what leaves your computer.

**Fixed**
- The feed refresh no longer holds the database while it fetches from arXiv or writes lessons, which could stop the
  server from starting (and pages from saving) for minutes; the server also waits for a busy database at start-up
  instead of exiting.



**New**
- Journals: sort by **name A–Z or Z–A**, **newest** or **oldest** (by first article), as well as impact, h-index, size
  and citations. The Sort menu sits above the results, so it is there at any window width, and it also sorts
  *For my paper* and *Saved*; in *By publisher*, A–Z orders the publishing houses.
- Journals: **↻ Refresh** asks OpenAlex again for the list, the publishers and the open journal instead of using the
  copy saved today.

**Fixed**
- Top bars on every page stay on one line at any width: items that do not fit move into the » menu (search boxes,
  Add, List/Graph, Refresh now, the chat title and assistant switch, and on a phone-width window the theme button) and
  come back as the window widens. Bars also refit when their contents change, not only their width.

## 0.12.1 (2026-10-17)

**New**
- Journals: **By publisher** groups the matching journals by publishing house, with how many each has; open one to
  see its journals, or keep only that publisher.

**Fixed**
- Journals: **Show more** failed with "HTTP 401" because OpenAlex now asks for a key to page with cursors; it pages by
  number instead (the first 10,000 results), and OpenAlex's own explanation is shown if it refuses a request.

## 0.12.0 (2026-10-17)

**New**
- **Journals**: find a journal among about 250,000 in OpenAlex by name, subject, ISSN, field or publisher, with open
  access and DOAJ filters. Each shows citations per paper (2-year mean), h-index, articles a year, citations, article
  charge and country; open one for a summary (Wikipedia), its founding year and age (Wikidata), metrics over the years,
  main topics, ISSNs, and a link to its own website. **Write for it** starts a paper from its template when there is one.
- **For my paper**: paste a title and abstract to see which journals publish the closest papers.
- **Saved journals**, a shortlist that ⌘K searches; the journals your library papers come from; an optional free
  OpenAlex key for more searches a day. Mac menu: ⌘6.

**Fixed**
- The smoke test stops before writing anything if it finds a desk that is not a fresh install.

## 0.11.0 (2026-10-17)

**New**
- **See what happens behind the scenes.** Every reply shows its tokens (in, out, cached) and cost as the provider
  reports them; the top bar shows the chat's total and how full the context window is; the **Activity** panel lists
  each model call and tool call live; **Sources** lists every page and paper Feynman opened or found; **Usage** breaks
  it all down with the model's price. Long workflows get a token and cost estimate first, and a live count while they
  run. The first message says how much context Research Desk added.
- **Research Desk tools for Feynman** (an MCP server): your Library, Notes, Equations and LaTeX papers (search, and add
  only), scholarly search across OpenAlex, Semantic Scholar, PubMed, Europe PMC and INSPIRE, paper details with
  open-access links, citations both ways, and `verify_citation` against the real record.
- **14 research skills** for Feynman: cite-check, literature map, referee report, response to referees, cover letter,
  grant aims, replication plan, statistics check, figure critique, derivation check (SymPy), journal club, explain at
  three levels, weakest assumption, save to desk. One click installs skills and tools from Chat → Skills.
- DOIs and arXiv ids in answers become links with **+ library**; **Export** saves a chat to Notes, as Markdown or as
  LaTeX, or opens it as a LaTeX project in Write.

**Changed**
- Chat now offers **Feynman** (on the model you set up in Feynman, with your own API key) and **local Ollama** chats.
  The separate Claude, ChatGPT, Gemini and "More" chats and the in-app key screens are removed; older chats still open.

## 0.10.0 (2026-10-17)

**New**
- **Your AI accounts** in Chat → Instructions & models: connect Claude (Anthropic), ChatGPT models (OpenAI) and Gemini
  (Google) inside the app, with the steps shown and the key kept in the system keychain; no terminal. The "not
  connected" screen has a Connect button.
- **Clear about the AI everywhere**: every chat names the model and company answering and that it is your account;
  the Desk's first-run set-up, Write's AI helper, the installers, the README and the Guide say that Research Desk has
  no AI of its own and who bills you.
- Subscription sign-ins (Claude Pro/Max, "Sign in with ChatGPT") are flagged with a switch-to-a-key button, since
  the providers do not allow them in third-party apps; Gemini's free tier and Ollama are shown as the free options.

## 0.9.0 (2026-10-17)

**New**
- **Equations as images**: PNG (150–1200 dpi) or SVG, in any colour (or several at once, as a .zip), always with a
  transparent background; text size, spacing, display or inline style; copy to the clipboard or export the whole
  library. Drawn by MathJax as vector paths, with chemistry (`\ce`), `physics` and `cancel`.

**Removed**
- The poster canvas (Posters). Its saved data stays in your database; the installers delete its program files. The
  A0 poster template in Write is unchanged.

## 0.8.0 (2026-10-17)

**New**
- **Shared projects in Write**: share a paper through a synced folder (Dropbox, OneDrive, Google Drive, iCloud) or Git
  (GitHub, GitLab, Overleaf's Git access), or as a project file. Edits are merged line by line; changes that arrive
  are applied around your cursor; same-line edits are kept on both sides and resolved side by side; everything that
  arrives is in History. Git sign-in stays with Git's own credential helpers.
- **Comments** on lines, with replies and resolve; they follow their text, travel with the project and never conflict.
- **Open a shared project** on the Write page: from a shared folder, a Git URL or a project file.

**Fixed**
- Windows and Mac copies merge cleanly: line endings (CRLF / LF) no longer count as edits, and shared Git repositories keep LF.

## 0.7.0 (2026-10-17)

**New**
- **Posters**: a canvas for conference posters and short slide decks. Layouts (three columns, four columns, big
  result, slides, blank), sizes from A4 to A0 and 48 × 36 in, colour themes; text with bold, italic and bullets,
  shapes, lines and arrows, images (PDF figures and LaTeX-project figures too), LaTeX equations, QR codes and
  reference lists; snapping guides, layers, locking, alignment, distribution, undo, pages and Present.
- Export a vector PDF at print size with embedded fonts, a PNG (up to 300 dpi), an SVG for Inkscape, or a poster file
  to send to a colleague; posters are found by ⌘K search and explained in the Guide.

## 0.6.0 (2026-10-17): for the researchers

**Changed**
- **Mentor is removed** (Teacher and Guide). Your old courses, goals and journal stay in the database, untouched;
  the installers delete the old Mentor files. Write's AI panel keeps working: its models are now `ai_model` and
  `ai_fallbacks` (the old `teach_*` settings are still read).
- Chat's **Save to journal** is now **Save to notes**: it saves the conversation as a note, with no model call.
- The Mac app's Go menu: ⌘1–⌘5 for the pages, ⌘? for the Guide.

**Fixed**
- Windows: keys for the extra chat providers are read with `python.exe`, not `pythonw.exe` (which can print nothing).
- Buttons moved into a toolbar's » menu on narrow windows stay in the page, which fixes errors in Chat and Write.
- The search palette highlights the best match once results arrive.
- The smoke test prints UTF-8 on Windows, and slow network checks warn instead of stopping the run.

## 0.5.0 (2026-10-17)

**New**
- **References in Write, no BibTeX needed:** add from Zotero (desktop app or zotero.org), Mendeley exports, a DOI or
  arXiv id, your Library, .bib/.ris/CSL JSON files or pasted text, or a form; cite with one click; edit and remove
  entries; choose the reference-list style or add the list to the paper in one click.

**Fixed**
- Citing from the References panel never lands above `\begin{document}`.

## 0.4.0 (2026-10-17)

**New**
- **Note folders:** create, rename and delete folders; drag notes onto them or pick one from the note's menu;
  new notes go into the open folder, and deleting a folder keeps its notes.
- **Search everything (⌘K / Ctrl+K):** papers, notes, equations, chats, LaTeX projects, lessons, courses, goals,
  journal entries, pages, actions and the guide, from any page.
- **Guide:** a searchable how-to for every part of the app at `/help`.

## 0.3.0 (2026-10-16)

**New**
- **More AI providers in Chat:** Hugging Face, Kimi (Moonshot, Kimi For Coding), DeepSeek, Mistral, Grok, OpenRouter,
  Groq, Cerebras, Together AI, Fireworks, Z.ai, MiniMax, Qwen and NVIDIA NIM, with your own API key kept in the
  system keychain.
- **Full-screen chat:** hide the chat list at any width (⌘\ / Ctrl+\); focus mode shows only the conversation.
- **DOIs everywhere:** feed, library, paper details, cited-by cards, the Write cite dialog and BibTeX.
- **Notes** on the Desk for ideas, in Markdown and LaTeX, with tags, pins, search and *Ask Feynman*.
- **Desk tabs:** one section at a time, in the order Feed, Peers, Methods, Topics, Notes, with counts.

## 0.2.0 (2026-10-15)

**New**
- **Write**, a LaTeX editor for whole projects: file tree, completion for commands, labels and citations, live PDF,
  SyncTeX in both directions, logs linked to lines, an AI panel, per-file history, `.zip` import and export.
- **Engines:** pdfLaTeX, XeLaTeX, LuaLaTeX (via TinyTeX or an existing TeX Live / MacTeX / MiKTeX) and Tectonic, chosen
  per project, with full compiler settings and app-wide defaults. Missing packages and bibliography styles install
  themselves.
- **36 templates:** Physical Review, AIP, Quantum, ACS, RSC references, Nature, Elsevier, IEEE, ACM, Springer LNCS,
  AAS, MNRAS, AMS, thesis, report, slides, poster, cover letter, response to referees and CV. Save any project as
  your own template.
- **Saving where you want:** save the PDF, sources or everything to a chosen folder or `.zip`, optionally kept up to
  date after every compile; every download asks where to save.
- **Equations:** hover any equation for its LaTeX; save equations into a searchable library; export as `.tex`.
- **Light and dark themes** that follow the computer, or a choice per browser and in the Mac app.
- **Windows and Linux** support alongside macOS, with installers, background jobs and an app window on each.

**Fixed**
- Feed ranking accepts replies that wrap the list in an object.
- Duplicate or misattributed LaTeX warnings; empty class error messages.
- Package installs on Windows (where `tlmgr` can exit 0 after refusing), and dropped downloads, which now retry.

## 0.1.0 (2026-10-15)

First release for macOS: Desk (ranked feed, methods, topics, peers), Library and graph, multi-model Chat with
projects and skills, Mentor (teacher and guide), Feynman reports.
