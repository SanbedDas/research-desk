/* The Research Desk guide: short how-to topics shown on /help and searched by the ⌘K / Ctrl+K palette.
   Each topic: id, area, title, keywords (extra words people might search for), link (where it happens), body (Markdown). */
const GUIDE=[
{id:'start',area:'Getting started',title:'The pages: what each is for, and why it matters',keywords:'overview intro tour first pages why purpose what is each page for map workflow',link:'/',
body:`Research Desk follows the way research moves: you **find** what is new, **keep** what matters, **understand** how it fits together, and **write**. Each page does one of these, and they share one library, so nothing you read, think or write gets lost between apps.

#### Start
- **[Home](/)**: where your research stands today: active projects and their open questions, papers waiting to be read, manuscripts in progress, this week's important papers. **Why:** one look tells you what to read, what to finish and which question is still open.

#### Discover: what is new
- **[Inbox](/inbox)**: everything new in one list (feed, peers, Radar, talks) to triage, and your reading queue. **Why:** reading starts from a decision, not from a pile of tabs.
- **[Desk](/desk)**: **Feed** (new arXiv and bioRxiv papers ranked against your questions, each with the reason), **Radar** (the labs, journals and topics you watch, with briefings), **Peers** (the people you follow, each tied to their verified identity, with all their papers), **Topics** and **My research**. **Why:** the few papers a week that bear on your work find you, and you see what the people around you are doing.
- **[Talks](/talks)**: seminars, lectures and podcasts on your topics. **Why:** much of a field moves in talks before it reaches papers.
- **[Journals](/journals)**: journals by field or publisher, with their metrics, age and a summary, and where papers like yours are published. **Why:** you choose where to submit from evidence, not habit.

#### Research: what it means
- **[Library](/library)**: the papers you keep, with their PDFs and supplementary files, tags, notes and who cites them; import a whole folder of PDFs at once. **Why:** your reading becomes one searchable, citable collection instead of scattered downloads.
- **[Projects](/research)**: each project's question, hypotheses, claims, methods, assumptions and results, how they link (a map), and a dated timeline. **Why:** the reasoning behind your work is written down as you go, so you can defend it and pick it up again months later.
- **[Graph](/graph)**: your library as a citation network. **Why:** it shows how the papers you keep build on each other, which are the foundations, and what is missing (see *Knowledge graph: why it matters*).

#### Write: what you make of it
- **[Write](/write)**: a LaTeX and Typst editor with journal templates, references from your library, a reference checker, AI help and collaborators. **Why:** the paper is written where its evidence is, and its references are checked before a reviewer checks them.
- **[Notes](/notes)**: notes and ideas with equations and images, in folders. **Why:** an idea is caught when it comes, and can point to the papers behind it.
- **[Equations](/equations)**: the equations you save, and where the same or a close equation appears across papers. **Why:** you can trace a formula to its origin and its variants.
- **[Logbook](/journal)**: your research log, by day. **Why:** a dated record of what you did and decided, for your thesis, your supervisor and yourself.

#### Ask
- **[Chat](/feynman)**: Feynman (your AI, with research tools, the scholarly databases and your desk) or a local model. **Why:** ask anything with your library at hand, and check every source it gives.

**[Guide](/help)** (this page) and **[Settings](/settings)**: models, appearance, and where your data lives. Press **⌘K** (Mac) or **Ctrl+K** anywhere to search all of it.`},
{id:'models',area:'Getting started',title:'Models: set up and change',keywords:'model models feynman setup login logout api key claude anthropic openai chatgpt gemini google ollama local default switch quota limit fallback thinking',link:'/settings#models',
body:`Research Desk has no AI of its own: it asks models **you** set up, through **Feynman** (Claude, ChatGPT, Gemini…, with your own sign-in or API key) or **on this computer** with **Ollama** (free, private, offline).

**First time.** In Terminal: \`feynman setup\` (a wizard), then \`feynman model list\` to see every model you can use. \`feynman doctor\` says what to fix if something is wrong.

**Add a provider.** \`feynman model login anthropic\` (or \`openai\`, \`google\`; without a name it lists them): a browser sign-in or an API key from that company's site. \`feynman model logout <provider>\` signs out. \`feynman model set <provider/model>\` sets the model new Feynman chats start on.

**Local models.** Install Ollama (ollama.com/download), then \`ollama pull gemma3\` (any model that fits your memory). They appear as **On this computer** in every model menu.

**Which model does what.**
- **A chat**: its **model picker**, changeable mid-conversation.
- **Write's AI panel, briefings, Research suggestions**: **Your AI model** in **Settings → AI models**; **Quick jobs** (feed ranking) and **Longer writing** there too, with **Fallbacks** for when one is out of quota.

**When a model fails**: a limit or quota → switch model, or let the fallbacks take over; *not signed in* → \`feynman model login <provider>\`.

The full guide with examples: \`docs/models-guide.md\`.`},
{id:'setup',area:'Getting started',title:'Set up your profile and feed',keywords:'profile categories arxiv biorxiv search terms onboarding',link:'/desk',
body:`Open **Profile** on the Desk. Describe your field, your current questions and the methods you use, then pick the
arXiv categories and search terms to watch (bioRxiv is optional). The feed categories are the labels papers are sorted into.

Want to see the app working first? Choose **Load the example profile** in set-up.`},
{id:'shortcuts',area:'Getting started',title:'Keyboard shortcuts',keywords:'keys hotkeys keyboard',link:'/help',
body:`| Where | Keys | What |
|---|---|---|
| Everywhere | ⌘K / Ctrl+K | Search everything, or the guide |
| Desk | Alt+1 … Alt+5 | Feed, Radar, Peers, Topics, My research |
| Desk | Alt+N | New note |
| Chat | ⌘\\ / Ctrl+\\ | Hide or show the chat list |
| Chat | ⌘⇧F / Ctrl+Shift+F | Focus mode (Esc leaves) |
| Chat | Enter / Shift+Enter | Send / new line |
| Chat | / | Workflows and skills |
| Write | ⌘S / Ctrl+S | Save and compile |
| Write | ⌘⌥1 / ⌘⌥2 / ⌘⌥3 (Ctrl+Alt) | Source only, Split, PDF only |
| Write | ⌘⌥B / Ctrl+Alt+B | Show or hide the file panel |
| Write | ⌘⇧F / Ctrl+Shift+F | Search all files of the project |
| Write | ⌘⌥M / Ctrl+Alt+M | Comment on the current line |`},

{id:'feed',area:'Desk',title:'The feed',keywords:'papers ranked new unread refresh score dots',link:'/desk?tab=feed',
body:`New papers are fetched on a schedule (and when you press **Refresh now**) and ranked against your profile.
The first three dots show how close a paper is to your current questions; the second three show a method you could reuse.

Mark papers **Reading**, **Read**, **Useful** or **Not for me**; your votes teach the ranking. **Save** puts a paper in
your Library. **Feynman summary** writes a summary report; **Ask Feynman** opens a chat about the paper.`},
{id:'radar',area:'Desk',title:'Radar: briefings, trends and what you watch',keywords:'radar briefing digest daily weekly trends growth watch institution lab journal topic openalex crossref new papers project ranking',link:'/desk?tab=radar',
body:`**Radar** on the Desk widens and explains the feed.

- **Watch** institutions or labs, journals and research topics (found through OpenAlex). Their new works join every refresh, ranked like the rest and tagged ◉. People stay in Peers.
- **Journals beyond arXiv**: OpenAlex is searched for your search terms too (switch it off on the Radar).
- **Your projects count**: every paper is ranked against your active Research projects as well as your profile; one that bears on a project is tagged ◆, and **Add to a Research project** in a paper's menu puts it there.
- **Briefings**, today's or this week's, by button or automatically after a refresh: a headline, the papers worth your time with what each **reports** (its sentence from the abstract, checked word for word) and **why it matters** (marked AI), themes, new methods and connections across fields.
- **Trends**: works per year on each search term and watched topic, from OpenAlex, with no AI.`},
{id:'tabs',area:'Desk',title:'Desk tabs',keywords:'feed radar peers topics notes my research tab',link:'/desk',
body:`The Desk shows one section at a time: **Feed, Radar, Peers, Topics, My research**. The numbers on the tabs count
what is waiting (unread papers, peers' new papers). The Desk remembers the last tab; Alt+1 to Alt+5 switch. **Notes** has its own page in the sidebar.`},
{id:'peers',area:'Desk',title:'Follow peers',keywords:'people authors follow colleagues',link:'/desk?tab=peers',
body:`In **Peers**, type a full name and choose **Follow**. Every refresh pulls their new arXiv papers (matched by exact
name and limited to your fields) and tags them in your feed. **Suggest from my library** proposes people whose work
you already read.`},
{id:'topics',area:'Desk',title:'Topics',keywords:'search query temporary',link:'/desk?tab=topics',
body:`Add anything you want to follow for a while. Each topic is searched on every refresh for four weeks, then expires.
**Keep** moves a topic paper into your feed for good.`},
{id:'notes',area:'Notes',title:'Notes and ideas',keywords:'note idea write down jot memo',link:'/notes',
body:`**Notes**, its own page in the sidebar, is for ideas before they slip away. Choose **+ New** (or Alt+N on the Desk or Notes), give it a title
and write. Notes save as you type.

- Markdown works (\`**bold**\`, lists, headings) and so does LaTeX: \`$E=mc^2$\`. **Preview** shows it typeset.
- **Pin** keeps a note at the top. Tags go in the field under the note.
- **Ask Feynman** opens a research chat that starts from the note.
- The search box looks through every note, in every folder.`},
{id:'folders',area:'Notes',title:'Sort notes into folders',keywords:'folder organise organize sort move category',link:'/notes',
body:`In **Notes**, choose **+ New folder** under the folder list. Then:

- **Move a note**: drag it onto a folder, or pick a folder from the menu next to the note's title.
- **New notes** go into the folder you are looking at.
- **Rename** or **delete** a folder with ✎ and ✕ (they appear when you rest the pointer on it). Deleting a folder keeps
  its notes; they move to **Unfiled**.
- **All notes** shows everything; **Pinned** shows pinned notes from every folder.`},

{id:'graph',area:'Research',title:'Knowledge graph: why it matters, how to read it',keywords:'graph knowledge map network citation citations arrows timeline foundations path neighbours connected why important',link:'/graph',
body:`**What it is.** Every node is a paper in your library (its arXiv and journal versions are one node). An **arrow goes from a paper to a paper it cites**, taken from the citing paper's own reference list: the one its publisher deposited (Crossref) and OpenAlex's. Nothing else draws a line: no AI, no shared authors or topics. Years are publication years, not arXiv postings. On the **Timeline**, older papers are on the left, so every arrow points back in time.

**Main findings at a glance.** Click a paper (or right-click it): on its **Main findings** tab, **Summarise with Feynman** has Feynman read the paper (its open full text, else the abstract, else your PDF) and list its main findings in a few points. Each point carries a quote, looked up in the paper without AI: ✓ word for word, ≈ a close passage; click a point to read the passage and its page. A point whose quote is not in the paper is set aside. The points are kept, so they show at once next time, also in the card when you hover the paper; **Redo** asks again. The **Connected papers** tab beside it lists what the paper cites and what cites it. With a paper selected only its title shows on the graph; right-click empty space to deselect.

**Why it matters.**
- **It shows the structure of your field as your library holds it.** Lines of work that build on one another become visible, for example Hodgkin and Huxley (1952) → FitzHugh (1961) → Morris and Lecar (1981): the theory of the nerve impulse, step by step.
- **It finds the foundations.** The biggest nodes are the papers your own papers cite most. A reviewer will expect you to know them; one that is cited often but missing from a manuscript of yours is worth a second look.
- **It finds what is isolated.** *Not connected* papers cite none of your others and none cite them: a new direction, another field, or a link you have not made yet.
- **It checks a paper's footing.** Click your own paper: what it cites from your library, and which of your field's foundations it does not.
- **It gives a reading order.** Start at the left (the sources) and follow the arrows to see how an idea developed.
- **It can be trusted.** Every line is a citation printed in a paper; a match that would point forward in time is wrong and left out (and counted). You can quote what it shows.

**How to read it.**
- **Click** a paper: what it cites and what cites it, how many of its references are in your library, and the year it was published. **Double-click** opens it.
- **Neighbours** and **Two steps** show only what is around it. **Path…** finds how two papers are connected through citations.
- **Drag** a paper to move it; it stays there (**Release moved** lets them go). **◧** and **◨** hide the left and right panels.
- **Whole desk** shows the wider map: projects, their questions and results, notes, equations, manuscripts and tags, linked by what the desk records.
- New papers are looked up when the graph opens. OpenAlex has a free daily allowance: when it is used up, the rest are looked up the next day (a free OpenAlex key in Journals → Settings raises it).`},
{id:'journal',area:'Write',title:'Logbook: your research log',keywords:'logbook journal diary log day entry notebook lab calendar export',link:'/journal',
body:`**Logbook** (called Journal before 0.55) is a dated log of your research. Write what you did and press **Add to log** (or ⌘Enter). Change the date to log an earlier day. If you choose a Research project, the entry also goes on that project's timeline and follows your edits and deletions there.
- **On the desk**: each day lists what you did in Research Desk (highlights, notes, project changes, writing, papers added, talks saved), each linked. No AI: it is read from the desk's records.
- **Calendar**: dots mark days with entries; click a day to go to it (the entry box moves to that day, to write about it).
- **Search** every entry, **filter** by project, and **export** a week, a month or everything as Markdown.`},
{id:'inbox',area:'Getting started',title:'Inbox and reading queue',keywords:'inbox triage new unread queue reading list order keyboard dismiss save later',link:'/inbox',
body:`**Inbox** (in the sidebar, with the number waiting) holds what is new and not dealt with: papers from the feed, peers, topics and Radar in the last two weeks, closest to your questions first; new talks; and AI suggestions waiting in your projects.
- **Queue** (to read; it joins the library), **Save** (keep it, not queued) or **Dismiss** (the feed's ranking learns from it). **Read** opens it in the reader.
- Keys: **j**/**k** move, **q** queue, **s** save, **x** dismiss, **Enter** read, **o** open the paper's page, **u** undo.
- The **reading queue** beside it is in your order: drag to reorder, **↑** to the top, **✓** when finished (marked read). **Queue** in the reader or on a Library paper adds to it; Home lists the queue first under *Waiting to be read*.`},
{id:'home',area:'Getting started',title:'Home: where your research stands',keywords:'home start dashboard overview status projects reading queue manuscripts open questions week',link:'/',
body:`Research Desk opens on **Home** (the first entry in the sidebar). Each card links to its page:
- **Active research**: each active project's question, open questions, hypotheses to test or supported, results, papers, AI suggestions waiting for review, and the last change.
- **Waiting to be read**: library papers not marked read, *Reading now* first. **Read PDF** opens the paper in the reader; its title shows it in the Library. **Mark read** or **Reading now** right there.
- **Important this week**: papers from the last 7 days ranked close to your questions (●●●) or with a method you could use, with the reason. **To read** adds one to your library.
- **Manuscripts in progress**: your Write projects, when each was edited and whether the PDF is up to date.
- **Open questions**: those of all your active projects; **Answered** closes one.

Home only reads your own desk: nothing is fetched and no AI is used. The feed is under **Desk**.`},
{id:'citations',area:'Library',title:'How a paper is cited',keywords:'cited by citation context citing sentences supporting contrasting method scite how cited explorer',link:'/library',
body:`**How it's cited** on a Library paper, or **Cited by…** in the reader, shows the sentences in which other papers cite it.
- The papers that cite it come from OpenAlex; the 40 most-cited open-access ones are read (once; the results are kept).
- In each, the paper is found in the reference list, every in-text citation of it is located ([12], [10–14], (61), Smith et al. 2014…), and the sentence is shown with its page and the citation marked.
- Labels: **Supporting**, **Contrasting**, **Uses its method**, **Mentions**, from cue words such as "consistent with", "in contrast to" or "following", shown under the label. No AI: judge the sentence, not the label.
- **Filter** by label, **search** the sentences, sort by most cited or newest, **add** a citing paper to your library. Papers read without a citing sentence found are listed at the end with the reason.`},
{id:'eq-links',area:'Library',title:'Equations across papers',keywords:'equation formula origin introduced modified derived same form close form earlier later latex source arxiv cross paper reading compare',link:'/library',
body:`Open a library paper that is on arXiv: its panel lists its **equations**, read from the paper's own LaTeX source (arXiv makes it open). Each equation shows where the same or a close form appears in your other library papers:
- **Same form**, **Close form** (terms added or changed) or **Shares terms**, with the similarity;
- **Earlier** or **later**, and whether *this paper cites it* or *it cites this paper* (from OpenAlex);
- **Earliest in your library**: the oldest paper you have with that form. Reading a paper that modified an equation, this is where to look for the original formulation.

**Show** lists the matches: the paper, its equation, the sentence before it, and what differs (*it also has* ζ, *it lacks* λ). Click the title to open that paper. **Save** keeps an equation in Equations, with where it came from.

**Read the other papers** reads the equations of your whole library, one paper every few seconds as arXiv asks; until then, matches come only from the papers already read. On the **Equations** page, a saved equation shows the same matches under *In your library's papers*.

**How it compares, without AI.** Labels, spacing, fonts (\\mathbf, \\boldsymbol…) and the paper's own macros are removed, \\dot φ counts as ∂ₜφ, and the equations are compared line by line by the pieces they share (symbols, pairs and triples of them), rarer pieces counting more. Symbols must match, so a paper that renames the field is not found. A match is a lead to read, not proof that one paper built on another; "earliest in your library" is not necessarily the first ever. Papers not on arXiv, or with only a PDF there, cannot be read.`},
{id:'reader',area:'Library',title:'Read a paper: the PDF reader',keywords:'pdf reader read highlight annotate annotation note search page zoom open access arxiv upload figures references contents dark pages',link:'/library',
body:`**Read** on a Library paper, or on Home, opens it in the reader. The paper's open PDF is found for you (arXiv, then the open-access copies OpenAlex lists) and kept on your computer. If there is none, **Add the PDF from your computer**.
- **Turn pages** with ← and →, type a page number, zoom with **−**, **Fit** and **+** (or the − + 0 keys). The reader remembers your place.
- **Search** (⌘F / Ctrl+F) marks every match; Enter goes to the next.
- **Highlight**: select text, then pick a colour, **Note**, **Send…**, **Copy** (with its page) or **Find**. Click a highlight to write its note, change its colour or delete it.
- **Send a highlight to a note or a project**: in a highlight's card, **Send to → Note…** (a new note, or one you pick) or **Research project…** (as a claim, result, method, assumption, open question, hypothesis, concept, equation or note). The passage carries a link, *Author et al., year, p. N*, that opens the reader at that highlight, and the highlight lists where it went. In the Notes tab, **Save all as a note** makes one note of all of them.
- **The side panel** (⌘. / Ctrl+. shows or hides it; drag its edge to resize): **Notes** (all your highlights by page, copy or download as Markdown), **Contents**, **Equations** (from the LaTeX source, with their pages and the same forms in your other papers), **References** (from OpenAlex; read or add them) and **Figures** (by their captions).
- **Dark pages** (in the dark theme) inverts the pages for reading at night.

**A PDF you downloaded:** **Library → PDFs** lists the newest PDFs in Downloads (**Add a folder…** for others); **Read** opens one. **Open a PDF…**, or dropping a PDF on the Library or the reader, opens any file. On a Mac, Finder's **Open With → Research Desk** (or a PDF dropped on the Dock icon) opens it straight in the reader. The PDF goes into your library as its paper, found from the arXiv id or DOI on its first pages when the title matches, otherwise under its own title; opening it again returns to the same paper and highlights.

Nothing in the reader uses AI.`},
{id:'library',area:'Library',title:'Your library',keywords:'saved papers tags notes add arxiv doi import folder watch new pdfs automatically',link:'/library',
body:`Papers you read, mark useful or save land here. Add any paper by pasting an arXiv id or link, or a DOI, into the box
at the top. Each paper has tags and Markdown notes; write \`[[another paper]]\` to link papers together.

**A folder you import is watched.** Under **PDFs**, **Import a folder…** brings in every PDF in it and the folders inside it. After that, every 15 minutes the desk looks there for PDFs added since and imports them the same way (identified with checks, supplementary files attached, unclear files listed for you); you get a notification. A file still being copied waits for the next check. **Check now** looks at once; ✕ on a folder stops watching it (importing it again watches it again).`},
{id:'research',area:'Research',title:'Research projects: memory, map and timeline',keywords:'project memory knowledge graph map weak points contradiction suggest suggestions extract ai quote passage verify claim hypothesis result method assumption concept question timeline log lab notebook files code figures reproducible link supports contradicts',link:'/research',
body:`**Research** keeps one line of research together, so you can come back to it in a month and know where you were.

- **Question and hypothesis** at the top of each project.
- **Items**, each with a kind: open question, hypothesis, claim, result, method, assumption, concept, equation. Details take Markdown and $math$. **From the desk…** adds a paper, note, equation, talk, chat or Write project you already have.
- **Links** between items, from an item's panel: *supports*, *contradicts*, *uses*, *is derived from*, *tests*, *assumes*, *states*, *answers*, *is related to*. The **Map** draws them as a graph: green arrows support, red dashed arrows contradict.
- **Status** on hypotheses and claims (open, supported, refuted, unsure) and on questions (open, answered).
- **Timeline**: every change is recorded with its date, and you can log what you tried, decided or found (a date in the past is fine). Tick **Milestone** for the big steps.
- **Files**: each project has a folder for its code, parameters, outputs and figures. Choose a folder you already work in, or drop files to copy them in. Research Desk lists and opens them and never changes or deletes them. **Add** puts a file in the project so you can link it.

**Suggest from a paper…** (Items tab) or **Suggest items** (on a paper) has a model read the paper and propose items, each with a quote. Research Desk looks up every quote in the paper itself, without AI: the **Suggestions** tab shows the passage it found, with the quoted words highlighted, marked *found word for word*, *close passage* or *not in the paper* (likely invented, set apart). Edit the wording if you like, then **Accept** or **Reject**; accepted items keep the passage and are linked to the paper.

**Weak points** lists where the project is weak, straight from your links and with no AI: unsettled contradictions, hypotheses with no evidence or evidence both ways, assumptions others rest on that nothing supports, refuted items still in use, unanswered questions, loose results.

**Discuss in Chat** starts a chat that is given the project first. Chats with tools can also read your projects themselves (research_projects). **Export .md** saves the whole project as Markdown.

Everything in a project is written or accepted by you: a suggestion only joins it when you accept it.`},
{id:'talks',area:'Talks',title:'Talks, lectures and podcasts',keywords:'video youtube podcast seminar lecture episode watch listen talks',link:'/talks',
body:`**Talks** collects lectures, seminars and podcast episodes from YouTube channels and podcasts: general science ones
for everyone, plus your field's when you choose a field at set-up or in **Sources**. Once a week the desk's scheduled
refresh checks every source and keeps only what is on your topics (from your set-up's search terms and field, and
"giving talks"). A notification says how many new ones it found.

- Click an item to watch the video or play the episode right on the page.
- **☆** saves it to **Saved**, with a status (to watch, watched, favourite), tags and notes. **Not for me** hides it.
- Paste any link (YouTube, a podcast episode, a seminar page) in **Save a link** to keep it.
- **Ask Feynman** starts a chat about it. **Export** saves your saved talks as Markdown.
- **Check for new** checks the sources now.`},
{id:'talks-sources',area:'Talks',title:'Talk sources and topics',keywords:'channel feed rss add source subscribe filter topics keywords my field domain curate videos statistical mechanics speaking',link:'/talks?view=sources',
body:`In **Talks → Sources**, add a YouTube channel (its page, like \`https://www.youtube.com/@ICTStalks\`, or any of its
videos), a podcast feed, an Apple Podcasts link, or just a podcast's name. **Only my topics** keeps only items that
match your topics; untick it for a channel that is all on your subject. **Check weekly** pauses a source.

An item is kept when its title (counted double) and description name your topics, and at least one main topic is
among them. **Your topics**, at the top of Sources, are those keywords: edit them, add a topic, or **Fill from my
research profile** (one topic per search term from the Desk's Feed set-up), then **Save topics**. A new install starts
with topics made from its first set-up. Talks that no longer fit are removed (saved ones stay), starter picks that do
not fit are hidden, and **Back to the starter topics** restores the ones Research Desk ships with.

**Channels for your field** (top of Sources) adds a field's lecture channels and podcasts, and its topics if you tick
that box: twelve fields are ready, and \`fields.json\` lists them. Any other channel can be added by its link.`},
{id:'library-search',area:'Library',title:'Find a paper in your library',keywords:'search find filter author year title journal notes tags range',link:'/library?view=list',
body:`Click the magnifier at the top of the Library, or press **/**. Type anything you remember: words of the title, an author, a year, the journal, your notes or tags. **Every word must match**, in any order, so \`hodgkin 1952\` finds that author in that year. Accents and capitals do not matter.

- **Years:** \`1952\`, a range \`2010-2015\`, \`>2015\`, \`<2000\`, or a decade \`1950s\`.
- **One field only:** pick it in the menu beside the box, or name it: \`author:turing\`, \`year:1952\`, \`journal:nature\`, \`title:clock\`, \`tag:review\`.
- **Exact words:** put them in quotes: \`"theory of epidemics"\`.

The best matches come first, and what matched is marked. Papers where only the abstract matches come last. In **Graph**, the matching papers stay bright and the rest fade.`},
{id:'library-graph',area:'Library',title:'The Library\'s graph',keywords:'graph network citations connections authors tags',link:'/library?view=graph',
body:`The Library's own graph shows your papers with more kinds of link than citations: shared authors, links in your notes, tags and followed peers (tick which). For citations alone, laid out in time, use the **[Knowledge graph](/graph)**. Search highlights matching papers; a paper you drag stays where you put it.`},
{id:'citedby',area:'Library',title:'Who cites a paper',keywords:'cited by citations openalex hover',link:'/library',
body:`Rest the pointer on any paper title, anywhere in the app, to see who cites it: most cited or newest first, with
**+ Library** to add one.`},
{id:'doi',area:'Library',title:'DOIs and BibTeX',keywords:'doi bibtex export reference citation copy',link:'/library',
body:`Every paper shows its DOI; click it to open the paper through doi.org, or ⧉ to copy it. arXiv papers carry their
journal DOI when arXiv knows it, otherwise arXiv's own DOI (\`10.48550/arXiv.<id>\`).

**BibTeX** in the Library toolbar saves every paper as a \`.bib\` file with DOIs. In Write, **Cite** adds library
papers to your project's bibliography.`},

{id:'chat',area:'Chat',title:'Chatting',keywords:'chat assistant feynman ollama message model export latex markdown',link:'/feynman',
body:`Pick **Feynman** (a research agent: it searches papers and the web, reads PDFs, runs code and writes files) or **Ollama** (a local model, no tools) at the top. In a Feynman chat, switch model from the picker at any time; the conversation carries on.

Equations are typeset: rest the pointer on one to copy its LaTeX or save it. DOIs and arXiv ids in answers become links with **+ library**. **Export** saves the chat to Notes, downloads it as Markdown or LaTeX, or opens it as a LaTeX project in Write.`},
{id:'which-ai',area:'Getting started',title:'Which AI does Research Desk use?',keywords:'ai claude chatgpt openai anthropic gemini google who pays cost privacy model provider subscription pro plus feynman ollama',link:'/feynman?view=settings',
body:`**Research Desk has no AI of its own.** It works with **Feynman**, the research agent, and **Ollama**:

- Feynman runs on the model you set up in Feynman: Claude (Anthropic), ChatGPT models (OpenAI), Gemini (Google) or another provider, through **your own account**, or a local Ollama model. The feed's ranking and lessons and Write's AI helper use the same setup. Run \`feynman setup\` once with an **API key**.
- Ollama chats run open models on your computer: free, private, offline.

**Claude Pro, Max or ChatGPT Plus?** Those logins are for the companies' own apps, not tools like Feynman, so use an API key (pay as you go, usually cents per question). To spend nothing: a Gemini key (free tier) or Ollama. A line under every chat says which model and company is answering.`},
{id:'tokens',area:'Chat',title:'Tokens, cost and what happens behind the scenes',keywords:'token tokens cost price usage context window activity backend tools sources counter budget how much',link:'/feynman',
body:`Every reply ends with a small line: tokens **in** (what was sent: the conversation so far and tool results), **out** (what the model wrote), **cached** (re-sent text the provider stores cheaply) and the **cost** the provider reports. Rest the pointer on it for details.

- The **top bar** shows the chat's total tokens, cost and how full the model's context window is. Long chats cost more per question because the whole conversation is sent each time; Feynman summarizes old messages when the window fills.
- **Activity** lists, live, every call to the model and every tool Feynman runs (with its input and how long it took).
- **Sources** lists the pages and papers Feynman opened or saw, with **+ Library** for papers.
- **Usage** breaks the totals down and shows the model's price per million tokens.

Before a long workflow (\`/deepresearch\`, \`/lit\`, \`/review\`, \`/ars-full\`…) the chat estimates the token range and cost; the count under "Working" is live and **Stop** ends it.`},
{id:'desk-tools',area:'Chat',title:'Research Desk skills and tools in Feynman',keywords:'skills tools mcp library notes write openalex semantic scholar pubmed europe pmc inspire crossref unpaywall verify citation referee literature map',link:'/feynman?view=skills',
body:`In **Chat → Skills**, choose **Install into Feynman** under *Research Desk skills and tools*. New Feynman chats then have:

- **Tools**: search and add to your Library, Notes and Equations; list your LaTeX papers and add text or a reference to one; search OpenAlex, Semantic Scholar, PubMed, Europe PMC and INSPIRE; paper details and open-access links; who cites a paper; and **verify_citation**, which checks a reference against its real record.
- **14 skills**: type \`/skill:rd-\` to see them (cite-check, literature map, referee report, response to referees, cover letter, grant aims, replication plan, statistics check, figure critique, derivation check, journal club, explain at three levels, weakest assumption, save to desk), or just ask and Feynman picks one.

The tools only ever add to your desk, never delete, and every call shows in **Activity**. **Remove** takes them out again.`},
{id:'focus',area:'Chat',title:'Full-screen chat and focus mode',keywords:'fullscreen full screen hide sidebar dashboard focus distraction',link:'/feynman',
body:`Hide the chat list with the sidebar button at the top left, or **⌘\\** / **Ctrl+\\**. The app remembers it.

**Focus mode** (the ⤢ button, or **⌘⇧F** / **Ctrl+Shift+F**) shows only the conversation. Press **Esc** to leave.`},
{id:'projects',area:'Chat',title:'Projects, instructions and skills',keywords:'project knowledge files pdf instructions skill slash',link:'/feynman?view=projects',
body:`A **project** has its own instructions and knowledge files (PDFs included); chats started in it know them.
**Instructions & models** holds what every chat should know about you. **Skills** are reusable prompts you run with
\`/name\`.`},
{id:'ars',area:'Chat',title:'Academic Research Skills',keywords:'ars deep research systematic review reviewer citation check',link:'/feynman?view=skills',
body:`Install **Academic Research Skills** from Chat → Skills. It adds \`/ars-*\` commands to Feynman for deep research,
systematic reviews, peer-review panels, citation checks and more. In Write, the ⋯ menu sends your paper to one of them.`},
{id:'reports',area:'Chat',title:'Feynman reports',keywords:'summary report deep research job',link:'/desk',
body:`**Feynman summary** on a paper, and deep research runs, become reports. **Feynman reports** on the Desk lists them,
with the chat each came from.`},

{id:'equations',area:'Equations',title:'Save and find equations',keywords:'latex equation formula copy save export',link:'/equations',
body:`Rest the pointer on any typeset equation (in chats or notes) and choose **Save**; or type your own on the
Equations page. Give equations titles and tags, sort them into folders (+ next to *Folders*, then drag equations onto one, or pick it under *Folder* when you edit one), search them, and export them all, or one folder, as a \`.tex\` file.`},
{id:'equation-images',area:'Equations',title:'Equations as images (PNG or SVG, any colour, transparent)',keywords:'image png svg picture transparent background colour color white slide powerpoint keynote word export render picture',link:'/equations',
body:`On the Equations page choose **Make images**, or 🖼 on an equation (or **Image…** while editing one). Type LaTeX or pick an equation from your library, then:

- **Colour**: click a swatch, pick any colour, or type a hex code. Tick **Several colours at once** to get one image per colour in a .zip.
- **Text size**, **space around**, and **display** or **inline** style.
- **PNG** (150 to 1200 dpi), **SVG** (vector) or **both**.

There is never a background: the preview's squares show where the image is see-through (switch to *On black* to check white).
**Download** saves it, **Copy image** puts the PNG on the clipboard for a slide or chat, and **All equations** exports your whole library with the same settings.`},

{id:'write',area:'Write',title:'Write a paper in LaTeX or Typst',keywords:'latex typst editor overleaf project compile pdf synctex folder folders upload figures images',link:'/write',
body:`Create a project from a template or import a \`.zip\`. The editor completes commands, labels and citations; the PDF
updates as you compile; double-click the PDF to jump to the source (SyncTeX), and back. Errors in the log link to their lines.
Every file keeps a history of versions. **Source · Split · PDF** at the top switches between the source alone, both side by side, and the PDF alone; **⧉** opens the PDF in a separate window that refreshes on every compile (double-click it to jump to the source in the editor). **☰ Menu**, as in Overleaf, holds downloads, actions and settings: compiler, main document, auto compile, spell check, auto-complete, auto-close brackets, font size and family, line height, Vim or Emacs keys. **▤** (or ⌘⌥B) hides the file panel, and its Files and Outline sections fold. **⌕** searches every file of the project; **Ω** opens a symbol palette; the **→ / ←** arrows between the source and the PDF jump either way.

**Folders, as in Overleaf.** The buttons above the file list make a **new file**, a **new folder**, **upload files** and **upload a folder** (its folders come with it). Click a folder to choose it: new files, folders and uploads then go in there (the line under the buttons says where; *top level* goes back). Hover a folder for the same buttons inside it, **✎** to rename or move it and **×** to delete it. Drag files and folders onto a folder to move them, or onto the empty part of the panel for the top level, and drop files or whole folders from your computer straight onto a folder. Refer to a file with its folder, for example \`\\includegraphics{figures/plot.pdf}\`.

**Typst.** Pick a template under *Typst* (article, two-column paper, thesis, slides, conference abstract), or import a project whose main file is a \`.typ\`; it compiles with Typst in a fraction of a second. Highlighting, the outline (\`=\` headings), \`@\` completion for citations and labels, References (Cite inserts \`@key\`, Typst's own styles), the AI panel, word count and Check sources all work with it. Install Typst once under **Engines**. Typst has no SyncTeX, so the PDF ↔ source jump is LaTeX only.`},
{id:'references',area:'Write',title:'References without BibTeX',keywords:'references bibliography citations bib cite zotero mendeley endnote ris doi manager',link:'/write',
body:`Open a paper and choose **References**. **In this paper** lists every reference in plain words: **Cite** puts the citation
where your cursor is (click in your text first), **Edit** changes the details, ✕ removes one.

**Add references** offers:
- **DOI or arXiv**: paste one per line; the details are looked up.
- **Zotero**, **Mendeley**: see their topics.
- **Your Library**: papers you saved on the Desk.
- **File or paste**: a \`.bib\`, \`.ris\` or CSL JSON export from any reference manager or journal, or the BibTeX from Google Scholar's *Cite*.
- **Type it in**: a form, no BibTeX.

If the paper does not print a reference list yet, the panel offers to add it, and lets you choose the style
(numbered, author–year, Physical Review, Nature, ACS, IEEE…). Recompile to see the list.`},
{id:'zotero',area:'Write',title:'Use your Zotero library',keywords:'zotero better bibtex citation key import',link:'/write',
body:`In Write, choose **References → Add references → Zotero**, then either:

- **The Zotero app** (Zotero 7 or newer): in Zotero open *Settings → Advanced* and tick *Allow other applications on this
  computer to communicate with Zotero*. Keep Zotero open while you add references.
- **zotero.org**: at zotero.org/settings/keys copy your user ID and create a private key with read access to your library;
  paste both and choose **Connect**. The key is kept in your system keychain; **Disconnect** removes it.

Pick a collection, search, tick the references and choose **Add selected**. Citation keys from Zotero (or Better BibTeX) are kept.`},
{id:'mendeley',area:'Write',title:'Use your Mendeley library',keywords:'mendeley reference manager export bib ris elsevier',link:'/write',
body:`Mendeley's online library cannot be read directly (Elsevier only opens its API to registered apps), but exporting
takes seconds:

1. In **Mendeley Reference Manager** (or Mendeley Desktop) select the references (⌘A / Ctrl+A for a whole folder).
2. **File → Export…** (or right-click → **Export…**) and choose **BibTeX (*.bib)** or **RIS**.
3. In Write: **References → Add references → Mendeley**, and drop the file in.

Export again and drop the new file whenever you add papers in Mendeley; references already in the paper are skipped.`},
{id:'share',area:'Write',title:'Write a paper with collaborators',keywords:'share sharing collaborate collaborators coauthor co-author together dropbox onedrive google drive icloud git github overleaf sync',link:'/write',
body:`Open the paper and choose **Share**, then one of:

- **A shared folder**: choose your Dropbox, OneDrive, Google Drive or iCloud Drive folder. Research Desk makes a folder for the
  paper in it. Share *that* folder with your co-authors in Dropbox (or Drive…); each of them chooses **Open a shared project →
  From a shared folder** on the Write page.
- **Git**: make an empty repository (private is fine) on GitHub, GitLab or another server, paste its URL and choose
  **Connect**. Co-authors choose **Open a shared project → From Git**. Sign in to Git once (for GitHub: \`gh auth login\`).
- **A project file**: a .zip with the sources and comments to send by email. Changes do not flow back.

While the paper is open it syncs by itself (a dot on **Share** shows how it went); **Sync now** does it at once. Everyone needs their own Research Desk, or any LaTeX editor for the Git and folder routes.`},
{id:'share-code',area:'Write',title:'Share a project with a code',keywords:'share code invite invitation collaborate collaborators coauthor overleaf owner editor viewer approve remove role bell activity notifications sync encrypted rd- join',link:'/write',
body:`For co-authors who use Research Desk too. You stay the **owner**; everyone keeps a copy on their own computer, and
changes sync both ways while both desks run, end-to-end encrypted.

- **Owner**: open the paper → **Share** → **Share with a code** → **Make a code** (it looks like \`RD-82K9-PQ4M\`,
  works once, for 24 hours). Send it any way you like. When they ask to join, compare the **key fingerprint** with the one
  their panel shows, pick **Viewer** or **Editor**, and **Approve**.
- **Collaborator**: **Open a shared project → With a code**, type the code, **Ask to join**; once approved, choose where the
  project lives.
- **Share** on a shared paper opens its panel: people and roles, **Remove**, codes, conflicts (**Keep** one version),
  activity, **Stop sharing** or **Leave**. Viewers see the paper read-only.
- **The bell** (Activity, in the sidebar) lists changes, people joining and conflicts in all shared projects.

The desks meet through a small **signalling service** of your own, free on Cloudflare: see COLLABORATION.md (in the Research Desk
folder, and in ~/.research-desk/app) for the two commands, then paste its \`wss://…\` address in the panel. Changes arrive a saved file at a time (not
letter by letter yet). Two people changing the same lines: the later version stays and the other is saved beside it
as *name (conflict, Person, date)*.`},
{id:'share-conflicts',area:'Write',title:'When two people edit the same lines',keywords:'conflict merge both edited overwrite lost changes resolve',link:'/write',
body:`Edits to different lines are combined automatically, even in the same file. If you and a co-author changed **the same
lines**, nothing is overwritten: each of you keeps your own version on disk, so the paper still compiles, and a yellow
bar says which files need you. **Resolve** shows *Yours* and *Theirs* side by side and a merged text:

- **Keep yours** or **Keep theirs**, or
- edit the merged text: keep what you want between the \`<<<<<<< yours\`, \`=======\` and \`>>>>>>> theirs\` lines, delete those three lines, then **Use the merged text**.

Everything that arrived from co-authors is also in **History**, so an older version can always be brought back.`},
{id:'comments',area:'Write',title:'Comments on a paper',keywords:'comment comments review note annotate reply resolve discussion',link:'/write',
body:`Put the cursor on a line (or select some words) and press 💬 in the editor's toolbar, or **⌘⌥M** / **Ctrl+Alt+M**. A 💬
in the margin marks lines with open comments; **Comments** lists them, with replies, **Resolve** and **Reopen**. A comment
follows its text when lines are added above it. Comments travel with shared projects and project files, and two people
commenting at the same time never clash.`},
{id:'engines',area:'Write',title:'Engines and settings: LaTeX and Typst',keywords:'pdflatex xelatex lualatex tectonic tinytex typst compiler engine settings',link:'/write',
body:`Choose **pdfLaTeX**, **XeLaTeX**, **LuaLaTeX** or **Tectonic** per project in the compiler settings. TinyTeX is installed
by the app when needed, and missing packages install themselves. App-wide defaults live in the Write settings. A project whose main file is a \`.typ\` uses **Typst**, installed from **Engines**.`},
{id:'templates',area:'Write',title:'Templates and styles, and your own',keywords:'template style library own upload sty cls beamer theme prl revtex nature acs elsevier ieee thesis poster',link:'/write',
body:`63 templates, 5 of them Typst (article, two-column paper, thesis, slides, conference abstract), and a LaTeX conference abstract with several authors, affiliations and addresses: Physical Review, AIP, Quantum, ACS, RSC, Nature, Elsevier, IEEE, ACM, Springer, AAS, MNRAS, AMS,
thesis, report, slides, poster, cover letter, response to referees and CV. 

**Style library** shows 21 looks for papers, theses, books and notes by picture. **Add your own style…** there saves yours: drop its \`.sty\`, \`.cls\` or \`.tex\` files, a folder or a \`.zip\`. A document becomes the starting page of new projects; with only a \`.sty\`, a \`.cls\` or a Beamer theme, the desk writes a short sample page. It is compiled once to make its picture, and appears under **Your styles**. **☰ Menu → Save as your style…** does the same with an open project.`},
{id:'save',area:'Write',title:'Save the PDF and sources',keywords:'download export save folder zip pdf tex',link:'/write',
body:`**Save** lets you choose a folder for the PDF, the sources or both, or a \`.zip\`; you can keep that folder up to date
after every compile.`},

{id:'updates',area:'Settings',title:'Update Research Desk',keywords:'update upgrade new version latest features release look check go back downgrade rollback install',link:'/settings#updates',
body:`**[Settings → Updates](/settings#updates)** → **Look for updates**. If there is a newer version you see what is new in it; **Update now** installs it. It takes a minute or two and the page reloads by itself.

- The new version is **tried first** on this computer, with a copy of your database. If it does not start, nothing is changed.
- Your papers, notes, projects and settings stay as they are.
- **Go back** returns to the version you had before.
- The desk looks once a day and shows a line in the sidebar when there is something new. It never installs by itself; the checkbox turns the daily look off.

**Why:** new features and fixes arrive without a terminal, and a bad update cannot leave you without your desk.`},
{id:'theme',area:'Settings',title:'Appearance: theme, accent colour and sidebar',keywords:'theme dark light mode motion animation background contours stars dots appearance colour color accent palette personalise customise sidebar fold collapse contrast settings',link:'/settings',
body:`**Settings → Appearance** (the gear at the foot of the sidebar), or the ◐ menu in any page header:
- **Theme**: **Light** (warm paper), **Dark** (for long reading) or **System**, which follows your computer and changes with it.
- **Accent colour**, one for each theme: a colour from the palette (Sage, Forest, Ocean, Slate blue, Burgundy, Terracotta, Amber, Violet, Graphite) sets both; the colour picker or a HEX code sets one. Two previews show both themes as you choose.
- **Readable whatever you pick.** Research Desk derives the shades it uses (links, buttons, selected rows, focus rings, charts) from your colour and adjusts them until they meet the contrast that text and controls need on that theme's backgrounds. Settings shows the contrast and says when it adjusted your colour.
- **Accent usage**: *Subtle* keeps the accent for actions, links and focus; *Prominent* also tints the selected page, tabs and rows.
- **Motion**: tabs and the sidebar’s mark glide, pages fade into each other, a new theme opens in a circle, dialogs spring in. *Off* keeps everything still, and so does your computer’s “reduce motion” setting.
- **Home background**: plain paper, *Contours* (lines of a slowly changing landscape), *Stars* or *Dots*. They answer to the pointer.
- **Sidebar**: open (icons and names) or folded (icons only). ⌘\\ or Ctrl+\\ folds it on any page; in a narrow window it shows icons only by itself.
- **Restore the Research Desk palette** goes back to Sage, System, Subtle and an open sidebar.

Changes apply at once to every open page and are kept on the desk, so they hold after a restart, in the app and in any browser. Side panels (a paper in the Library, a talk, a journal, an equation) can be widened or narrowed by dragging their left edge; double-click the edge to reset.`},
{id:'about',area:'Getting started',title:'About Research Desk',keywords:'about version licence license credits changelog made by',link:'/help',
body:`**Research Desk** is a research workspace that runs on your own computer: a feed of new papers ranked for you, your library and PDFs, research projects, a knowledge graph, notes, equations, a LaTeX and Typst editor, and chats with Feynman.

- **Version**: shown at the top of this page and in **Settings → About**.
- **Your data** stays on your computer. Your files (Write projects, PDFs, copies of equations, notes and more) are in **Documents → Research Desk**, or wherever **Settings → Your files** says; the database is in \`~/.research-desk\`. Updating or reinstalling never deletes either.
- **AI**: Research Desk has none of its own. It uses the model you set up in **Feynman**, or a local model through **Ollama**.
- **Licence**: MIT.

Made by a researcher, for researchers. Made with love by **Sanbed**.`},
{id:'privacy',area:'Settings',title:'Where your data lives',keywords:'privacy data local files backup location folder documents your files copies equations tex notes markdown',link:'/settings#files',
body:`Everything stays on this computer.

**Your files** are in one main folder, **Documents → Research Desk** unless you choose another in **[Settings → Your files](/settings#files)**. Inside it is a folder for each kind, and each can be moved on its own:

- **Write**: your Write projects, one folder each, named after the project. Renaming a project renames its folder.
- **Library PDFs**: the PDFs the desk saved, named *Author Year - Title.pdf*. PDFs you imported from your own folders stay where you keep them.
- **Research projects**: each research project's own folder (unless you chose a folder for it).
- **Equations** (.tex, plus *All equations.tex*, which compiles), **Notes** (Markdown, with their images), **Logbook** (a Markdown file a day), **Summaries** (paper findings, Radar briefings, project overviews and Feynman reports) and **Chats** (Markdown).
- **Backups**: a copy of the database each day; the newest 14 are kept.

Equations, notes, the Logbook, summaries and chats are **readable copies**: the desk rewrites them within a minute of a change. Edits made to a copy are not read back, and a copy you edited is left as it is. Files of your own in these folders are never touched.

Moving a folder in Settings moves its files with it. A deleted Write project goes to the Trash.

**The database** (\`desk.sqlite3\`, with your library, notes and everything else) stays in the hidden folder \`~/.research-desk\`. Chats with Feynman live in \`~/.feynman\`. Papers and model requests go only to the services you use (arXiv, bioRxiv, OpenAlex, Crossref and the model providers you connect).`},
{id:'trouble',area:'Settings',title:'Something is not working',keywords:'error problem broken fix server not running troubleshooting',link:'/help',
body:`- **"Server not running"**: start the Research Desk app again.
- **Feynman or Ollama "not connected"**: open Chat → Instructions & models; Feynman needs its own setup (\`feynman setup\`), Ollama needs the Ollama app running.
- **A usage limit**: switch model from the picker; the chat carries on.
- **LaTeX errors**: the log links each error to its line; missing packages install on the next compile.`},
{id:'scholar',area:'Library',title:'Search papers, like Google Scholar',keywords:'search scholar google find papers literature cited by related versions pdf cite bibtex author year citation reference et al journal',link:'/scholar',
body:`**Search papers** (in the sidebar, under Discover) searches the literature the way Google Scholar does.

- **Paste a citation** and it finds the paper: *Jinek et al., Science 2012*, *Elowitz and Leibler, Nature 403, 335 (2000)* or *Hopfield 1974 PNAS*. The author, year and journal (short names such as PNAS or PRL included) are each matched where they belong, and the paper that fits best comes first; a note above the results says how the query was read.
- Type words, or use **"an exact phrase"**, **-word** to leave one out, **author:Turing** (or **author:"J J Hopfield"**), **intitle:morphogenesis**, **a OR b**.
- On the left: **Time** (since a year, or a range), **Sort** (by relevance, by date, by citations) and **With a free PDF only**. Sorting by date or citations keeps to the relevant papers: those with all your words in their title or abstract.
- Each result: its authors, journal and year, a piece of the abstract with your words in bold, and **[PDF]** when there is a free copy. **Cited by N** lists the papers that cite it, **Related articles** those like it, **All versions** where it is (publisher, arXiv, repositories), **Cite** gives a citation and BibTeX to copy, **Save** puts it in your library (it then joins the knowledge graph within seconds). *✓ In your library* marks what you have.

Results come from **OpenAlex** (250 million works). When its free daily allowance is used up, from **Crossref** (journal papers only, without preprints or Cited by); a free OpenAlex key in Journals → Settings gives many more searches. Google Scholar itself has no API and does not allow automated searches, so it is not used.`},
{id:'journals',area:'Journals',title:'Find a journal',keywords:'journal publisher impact factor h-index issn open access doaj apc metrics age founded venue',link:'/journals',
body:`The **Journals** page searches about a quarter of a million journals from [OpenAlex](https://openalex.org).
Type a name, subject or ISSN, or narrow by **field**, **publisher**, **open access** or **DOAJ**, and sort by citations per paper, h-index or size.
**Sort** (above the results) orders them by name A–Z or Z–A, newest or oldest, citations per paper, h-index, size or citations; **↻ Refresh** fetches the list again from OpenAlex instead of today's saved copy.
**By publisher** groups the matches by publishing house (Elsevier, Springer, APS…) with how many journals each has; open one to see its journals, or choose *Only these*.

Click a journal to see a short summary (from Wikipedia when it has an article), when it was founded and how old it is,
its metrics over the years, main topics and ISSNs. **Visit the journal** opens its own website; **Write for it** starts
a LaTeX paper from its template when Write has one. **☆ Save** keeps a shortlist under *Saved*.

*Citations per paper* is OpenAlex's 2-year mean citedness: close in spirit to an impact factor, but not the official
Journal Impact Factor (Clarivate) or CiteScore (Scopus). Check the journal's own site for those.`},
{id:'journal-for-paper',area:'Journals',title:'Which journal suits my paper?',keywords:'where submit suggest venue abstract recommend journal finder',link:'/journals?tab=paper',
body:`On **Journals → For my paper**, paste your title and abstract. Research Desk finds the 200 papers from the last eight
years in OpenAlex that share the most words with it and ranks the journals they appeared in, with each one's metrics. Preprint servers are marked.
Your text goes to OpenAlex as a search and nowhere else.`},
{id:'journals-limit',area:'Journals',title:'"Daily limit reached" on Journals',keywords:'openalex key limit budget 429 quota',link:'/journals',
body:`OpenAlex gives every network a small free number of searches a day. Results are cached for a day on your computer,
so repeat searches are free. For more, get a free key at [openalex.org/settings/api](https://openalex.org/settings/api)
and paste it under **Journals → Settings**.`},
{id:'local-models',area:'Chat',title:'Local models, the internet and the databases',keywords:'ollama local offline web search tools grounding sources qwen llama gemma feynman local internet databases',link:'/feynman?a=ollama',
body:`Ollama models run on your computer. Research Desk connects them to the outside world in one of two ways, shown by the chip next to the model picker:

- **🔧 web + databases**: models that can use tools (Qwen 3, Llama 3.1+, Mistral, Gemma 4…) get web search and page reading, scholarly search (OpenAlex, Semantic Scholar, PubMed, Europe PMC, INSPIRE), paper details, citations, citation checks, and read-only search of your library, notes, equations and papers.
- **📚 desk searches first**: for models that cannot, Research Desk searches OpenAlex and your library for each message and attaches the best matches; they appear under your message and the model cites them as [1], [2].

**Feynman · local** runs the full research agent on a local model; use a large model that can use tools.

Turn either off in **Chat → Instructions & models → Local models and the internet**. Only search words and the pages the model reads leave your computer; the model itself does not.`},
{id:'check-sources',area:'Chat',title:'Check an answer\'s sources: how it works',keywords:'verify citation claim passage evidence hallucination fake doi source check trust how works detail crossref openalex arxiv europe pmc full text abstract coverage retracted',link:'/feynman',
body:`Choose **✓ Check sources** under any reply. The check uses **no AI** at any step, so it cannot invent support: it only looks things up and compares words. Here is exactly what it does.

**1. Find the claims.** Every sentence that cites something is a claim. A citation can be a DOI, an arXiv id, a number such as [3] or [2–4], or "Author et al., 2018". Numbers are looked up in the answer's own reference list, or in the sources the desk attached to your question. Sentences that state something (a result, a number, "shows", "increases"…) without citing anything are listed separately as **unsupported**. Up to 25 claims and 4 citations per claim are checked.

**2. Find the real record of each citation.**
- A **DOI** is looked up at **Crossref**, the registry publishers deposit DOIs with; if Crossref does not have it, at **OpenAlex**. If neither knows it, the DOI is reported as possibly wrong or made up.
- An **arXiv id** is looked up at the **arXiv API**.
- A reference given only as **text** is searched at Crossref and accepted only when a record's title matches the text by 80% or more.
- **Author and year** are searched at OpenAlex with words from the sentence; the result is marked as a guess for you to confirm.

**3. Compare the record with what the answer says.** A year more than one year off, or none of the record's first authors appearing in the reference, is reported as **Record differs**. A Crossref correction or retraction notice, or OpenAlex's retracted flag, is reported too.

**4. Fetch the source's own words**, the fullest open text there is, in this order:
1. the **arXiv PDF**, when the paper is on arXiv;
2. the **open-access PDFs OpenAlex lists** for the DOI (the publisher's open copy or a repository copy), up to four;
3. the **Europe PMC** full text, for open papers in the life sciences;
4. otherwise the **abstract** (from Crossref, arXiv or OpenAlex).
Paywalled PDFs are never fetched. The text found is kept on your computer for 30 days; when none was found, the check tries again after two days.

**5. Find the passage that matches the claim.** The source is cut into overlapping windows of three sentences, without its reference list. The claim's distinctive words (common words such as "the", "show" or "model" removed, endings such as -ing and -ed trimmed) are looked for in each window. Rare words count for more than words found all over the paper. The best two windows are shown, with the shared words marked and the share of the claim's words they contain.

**6. Label it.**
- **Passage found**: a passage of the full text has 55% or more of the claim's weighted words.
- **Abstract only**: the same, but only the abstract was available.
- **Partial match**: 30–55%: the source may say it in other words, or may not say it.
- **Not found in the source**: under 30%: treat the claim as unsupported until you find the passage.
- **No open text**: neither full text nor abstract is open; open the paper yourself.
- **Reference not found** / **Could not check**: the citation does not exist, or a service did not answer just now (try again later).
Numbers in the claim that the passage does not contain (such as 0.75 or 300 K) are listed, since a passage can share the words but not the figure.

**What it can and cannot tell you.** It can say for certain when a reference does not exist, when its record differs, and when the source's open text contains nothing like the claim. A matching passage is **evidence to read, not a verdict**: sharing words is not the same as supporting the claim, so read the passage to judge.

Only the identifiers and titles being looked up leave your computer; the answer itself is not sent anywhere.`},
{id:'check-manuscript',area:'Write',title:'Check a manuscript\'s references',keywords:'verify bibliography bib references cite check doi retracted mismatch manuscript',link:'/write',
body:`**References → Check** looks up every entry in the project's .bib files and flags those that do not exist, differ from their record (title, year, first author), were retracted or corrected, or lack a DOI (**Add DOI** fills it in). It lists \`\\cite\` keys with no entry, and sets every sentence that cites next to the matching passage in the cited source. No AI is used.`},
{id:'data-sources',area:'Settings',title:'Where the data comes from',keywords:'sources data where from api arxiv biorxiv openalex crossref semantic scholar pubmed europe pmc inspire unpaywall wikidata wikipedia doaj youtube podcast apple orcid google scholar how fetched trust provenance',link:'/help',
body:`Research Desk does not have its own database of papers: everything comes from public scholarly services, fetched by your computer and kept in your desk's local database. Which page uses what:

| Page | Where the data comes from |
|---|---|
| **Feed** | **arXiv** (your categories and search terms, newest first) and, if turned on, **bioRxiv** (the last three days in your categories). Fetched at the scheduled refresh times, five a day by default. |
| **Peers** | **arXiv** author search, kept only when the surname and first initial match (and the full first name, when both give one), in your fields, from the last three years. |
| **Topics** | **arXiv** search for the topic's words, for the weeks you chose. |
| **Radar** | **OpenAlex** (an open index of scholarly works, authors, institutions and journals) for watched institutions, journals and topics, and for journals that are not on arXiv. Trends count OpenAlex works per year. |
| **Library** | Paper details from **arXiv** and **Crossref**; citations, "cited by" and graph links from **OpenAlex**. |
| **My research** | Your works and citation counts from **OpenAlex**, from the author record you pick (shown with its **ORCID**). Google Scholar has no API, so its numbers can differ. |
| **Journals** | **OpenAlex** (journals, publishers, metrics, open access, DOAJ listing and fees), with links to **DOAJ**, **Wikidata** (founding year) and **Wikipedia** (summary, shown with attribution). |
| **Talks** | **YouTube** channel feeds and **podcast RSS feeds** (found through Apple Podcasts search), checked once a week. |
| **Check sources** | **Crossref**, **OpenAlex**, **arXiv**, **Europe PMC** and open-access PDFs: see "Check an answer's sources: how it works". |
| **Chat tools** | Feynman and tool-using local models can search **OpenAlex**, **Semantic Scholar**, **PubMed**, **Europe PMC**, **INSPIRE-HEP**, **Crossref** and **Unpaywall**, and the web. |

**How papers are ranked.** New papers are judged from their **title and abstract only**. With Feynman set up, a model scores how close each paper is to your current questions and whether it has a method you could reuse, and writes one sentence on why; it is told not to invent details. Without AI, papers are scored by how many of your search terms they name (double in the title), and the reason says so. Each paper's link goes to arXiv, bioRxiv or the publisher, so you can check it.

**What AI writes, and how it is checked.** Wherever a model reads papers (Radar briefings, paper suggestions in Research, a paper's main findings), it must quote the paper for everything it states, and Research Desk looks that quote up in the paper's own text, without AI. A quote found word for word, or a passage with 60% or more of its words, is shown as the paper's passage, with its page; a quote that is not in the paper is set aside and never shown as the paper's. What the papers say and the model's own reading are kept apart on the page.

**What stays on your computer.** Your profile, library, notes, projects and chats stay in your desk folder. Only search words, identifiers (DOIs, arXiv ids) and titles go to the services above. OpenAlex limits free use per day; a free OpenAlex key in Settings raises it.`},
{id:'notes-rich',area:'Notes',title:'Equations, images and export in notes',keywords:'note equation latex image picture paste screenshot word web export pdf docx markdown pandoc split preview',link:'/notes',
body:`In a note, choose **Split** to see the typeset preview while you write.

- **Equations:** **x²** (⌘E) wraps $…$ around the selection; **∑** (⌘⇧E) starts a display equation; **From library** inserts one you saved on the Equations page.
- **Images:** paste a screenshot, drop a file, or use **🖼 Image**. They are kept with the note.
- **Pasting:** text from a web page, Word or Google Docs becomes Markdown, and equations come over as LaTeX where the page kept it. Hold ⇧ while pasting for plain text.
- **Export ▾:** PDF (typeset with LaTeX), Word (install Pandoc for editable equations) or Markdown (zipped with its images).`},
{id:'chat-folders',area:'Chat',title:'Rename, delete and sort chats into folders',keywords:'folder organise organize chats conversations move drag sort rename name title delete remove',link:'/feynman',
body:`**⋯** on any chat in the list (or a right-click on it) offers **Rename**, **Move to folder** and **Delete**. Rename edits the name in place: Enter saves, Esc cancels, and an empty name shows the first message again. Double-clicking a chat's name renames it too, and clicking the title of an open chat does the same. Delete removes the chat for good, here and in the terminal app.

In the chat list, **Folders → +** makes a folder. Drag a chat onto a folder, or use **⋯ → Move to folder**; a chat you start while a folder is open goes into it. **✎** renames a folder and **✕** deletes it (its chats are kept, outside any folder). Searching chats looks in every folder. Folders only sort chats: a *project* also gives them instructions and files.`},
{id:'talk-folders',area:'Talks',title:'Folders for saved talks',keywords:'talks folder course journal club organise organize lectures podcasts export',link:'/talks?view=library',
body:`On **Talks → Saved**, **Folders → +** makes a folder. Drag a saved talk onto it, or choose a folder in the talk's panel (choosing one also saves the talk). A link you save while a folder is open goes into it. With a folder open, **Export** saves just that folder as Markdown; otherwise it saves everything, grouped by folder. Deleting a folder keeps its talks saved.`},
{id:'my-research',area:'Desk',title:'My research: your own profile',keywords:'me profile google scholar my papers citations h-index i10 orcid publications cv author',link:'/desk?tab=me',
body:`**Desk → My research** shows your papers and citation metrics, like a Google Scholar profile, from OpenAlex.

1. Type your name and choose **Find me**; tick every record that is you, then **This is me**.
2. Under **may be yours**, confirm works that carry your name but that OpenAlex has not linked to your record.
3. Add anything missing by DOI or arXiv id; hide anything that is not yours with ✕.

**BibTeX** and **Publication list** export your papers. Counts can differ from Google Scholar, which also counts theses, slides and web pages.`},
];
