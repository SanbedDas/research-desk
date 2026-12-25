# Third-party software, data and services

Research Desk's own code is in this repository. It bundles one third-party work, the kaobook LaTeX class (see
[Bundled](#bundled)); everything else below is installed separately by the user, loaded at run time, or reached over the
network. This file records what each one is, its
licence or terms, and how Research Desk uses it. It was last checked on 25 December 2026.

## Bundled

| What | Licence | Where and how |
|---|---|---|
| [kaobook](https://github.com/fmarotta/kaobook), copyright 2020-2021 Federico Marotta: `kaobook.cls`, `kaohandt.cls`, `kao.sty`, `kaobiblio.sty`, `kaorefs.sty`, `kaotheorems.sty` | LPPL 1.3 or later ([copy](templates/style-kaobook/LICENSE)) | Unmodified, as of commit [2037b9e](https://github.com/fmarotta/kaobook/tree/2037b9e7d596d2cbf9990e914ed2bc0b34137e3d) (27 September 2022), in `templates/style-kaobook` and `templates/style-kaohandt`, because it is not on CTAN. The other files there are Research Desk's own. Its authors give no support for Research Desk: report problems with these two styles here, not to them. |

## Software Research Desk runs on (installed by the user)

| Component | Licence | How it is used |
|---|---|---|
| [Feynman](https://github.com/companion-inc/feynman) | MIT | Research agent: chat, reports, ranking and lessons. Installed by the user; launched as a separate program. |
| [Pi coding agent](https://github.com/earendil-works/pi) (`@earendil-works/pi-coding-agent`, `pi-ai`) and Feynman's Pi packages (`pi-subagents`, `pi-web-access`, `pi-docparser`, `pi-btw`) | MIT | The runtime inside Feynman. Ollama chats start Feynman's bundled Pi with only the tools Research Desk names: `pi-web-access` for web search (models that can use tools), or none. |
| [Anthropic Python SDK](https://github.com/anthropics/anthropic-sdk-python) | MIT | Optional API-key path for ranking and lessons; `pip`-installed into the app's own environment by the installers. |
| [pypdf](https://github.com/py-pdf/pypdf) | BSD 3-Clause | Reads text from PDFs added to chat projects; `pip`-installed by the installers. |
| [keyring](https://github.com/jaraco/keyring) | MIT | Windows and Linux: stores the optional API key in Windows Credential Manager or the Secret Service; `pip`-installed by the installers. |
| Python standard library; Apple frameworks (AppKit, WebKit) on macOS | Python Software Foundation License; Apple SDK | Server and the native Mac app window. |
| [Git](https://git-scm.com) (optional, already on the user's computer) | GPL v2 | Run as a separate program for projects shared through Git. Not bundled. |
| [Pandoc](https://pandoc.org) (optional, already on the user's computer) | GPL v2 or later | Run as a separate program, when found, to turn a note into Word with editable equations. Not bundled. |
| [Ollama](https://ollama.com) (optional, installed by the user) | MIT | Runs local models; Research Desk talks to it on `127.0.0.1:11434` and lists the models it has pulled. |
| Microsoft Edge, Google Chrome or Chromium (already on the user's computer) | Their own | Windows and Linux: the app opens in their "app" window mode. Nothing is installed. |

## Libraries the pages load from a CDN (cdnjs)

| Library | Licence |
|---|---|
| [KaTeX](https://github.com/KaTeX/KaTeX) 0.16.9 (maths rendering, with its fonts) | MIT |
| [d3](https://github.com/d3/d3) 7.9.0 (library graph) | ISC |
| [CodeMirror](https://github.com/codemirror/codemirror5) 5.65.16 (LaTeX editor, with its addons) | MIT |
| [PDF.js](https://github.com/mozilla/pdf.js) 3.11.174 (PDF preview in Write) | Apache License 2.0 |
| [MathJax](https://github.com/mathjax/MathJax) 3.2.2 (equation images, drawn as SVG paths) | Apache License 2.0 |

## Optional extras (not bundled; installed only if the user runs the script)

| Extra | Licence | Notes |
|---|---|---|
| [context-mode](https://github.com/mksglu/context-mode) by Mert Koseoglu (`extras/install-context-mode.sh`) | Elastic License 2.0 | Free to use. ELv2 forbids offering it to others as a hosted or managed service and circumventing its licence features. Research Desk only installs it from npm for the user's own Feynman. |
| [Academic Research Skills](https://github.com/Imbad0202/academic-research-skills) v3.23.0 by Cheng-I Wu (Chat → Skills, or `extras/install-academic-research-skills.sh`) | CC BY-NC 4.0 | **Non-commercial use only.** Installed from GitHub into the user's Feynman with Feynman's own Pi, only when the user presses Install after seeing the licence. Research Desk adds two small alias skills that point at it, and Write's ARS menu only names the files to read; it copies none of ARS's content. |

## LaTeX engine (downloaded only when the user asks)

| Component | Licence | Notes |
|---|---|---|
| [Tectonic](https://github.com/tectonic-typesetting/tectonic) 0.17.0 | MIT | Fetched from its GitHub release by the Write page's install button, checked against the published SHA-256, and kept in `~/.research-desk/bin`. Not bundled or redistributed. |
| [TinyTeX](https://github.com/rstudio/tinytex-releases) 2026.10 (TinyTeX-1) | TinyTeX's own tooling is MIT; the TeX Live programs and packages inside keep their own free licences (GPL, LPPL, Artistic and others) | Fetched from its GitHub release when the user presses Install, checked against the published SHA-256, and kept in `~/.research-desk/tinytex`. Not bundled or redistributed. |
| TeX Live packages installed later (with `tlmgr`), Biber | Each package's own licence (Biber: Artistic 2.0) | Downloaded from CTAN mirrors by TeX Live's own package manager, on the user's computer, when a document needs them or the user asks. |
| TeX packages and fonts in Tectonic's bundle | Each package's own licence (mostly the LaTeX Project Public Licence, plus GPL, OFL and others) | Downloaded by Tectonic, on the user's computer, as documents need them. Research Desk does not redistribute them. |
| [Typst](https://github.com/typst/typst) 0.15.1 | Apache-2.0 | Fetched from its GitHub release by the Write page's Engines dialog, checked against the published SHA-256, and kept in `~/.research-desk/bin`. Not bundled or redistributed. Its built-in fonts (New Computer Modern, Libertinus, DejaVu Sans Mono) keep their own licences (OFL, GUST, Bitstream Vera). |
| Typst Universe packages | Each package's own licence | Downloaded by Typst, on the user's computer, when a document imports one. |
| TeX Live / MacTeX via latexmk (optional) | Their own | Used if the user installs it and chooses it in `config.json`. |

The Write templates in `templates/` are short starter files written for Research Desk and are MIT, like the rest of the
code, except the kaobook files listed under [Bundled](#bundled). They copy none of the publishers' template files; they only load these classes, which TeX Live installs from
CTAN when a document first needs them, each under its own free licence: REVTeX (LPPL 1.3c), achemso (LPPL 1.3c),
nature (LPPL 1), elsarticle (LPPL 1.3), IEEEtran (LPPL 1.3), acmart (LPPL 1.3), llncs (CC BY 4.0), AASTeX (LPPL 1.3c),
mnras (LPPL 1.3), quantumarticle (LPPL 1.3c), rsc (LPPL 1.3), KOMA-Script (LPPL 1.3c), beamer and the Metropolis theme,
tikzposter (LPPL 1.2) and moderncv (LPPL 1.3c). The Style library's templates also load classicthesis (GPL 2 or later),
tufte-latex (Apache 2.0), memoir (LPPL 1.3c) and ElegantPaper (LPPL 1.3c). Journal names identify where each template is meant to be used; the
templates are not affiliated with or endorsed by the publishers. The example references are real, published papers.

## Data sources

| Source | Terms | How Research Desk complies |
|---|---|---|
| [arXiv API](https://info.arxiv.org/help/api/tou.html) | Metadata is CC0. Make no more than one request every three seconds, over a single connection, and do not imply arXiv endorses your project. Do not re-host e-prints. | Requests are spaced 3 s apart; the app links to arXiv pages and never re-hosts PDFs. Research Desk is not affiliated with or endorsed by arXiv. |
| [bioRxiv API](https://api.biorxiv.org/) | No usage terms stated on the API page. | Reads recent metadata for the user's own feed. |
| [Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) | Metadata is free to use for any purpose. Some abstracts may be copyrighted by publishers or authors. | Metadata and abstracts are stored locally for the user's personal research only and are never published. |
| [OpenAlex](https://help.openalex.org/how-to-use-the-api/api-overview) | All data CC0. Free without a key. | Citation links and "cited by" lists, and the Journals page (journal search, metrics, suggestions), cached locally. |
| [Wikidata](https://www.wikidata.org/wiki/Wikidata:Licensing) | Data CC0. | Journals: founding year. |
| [Wikipedia](https://en.wikipedia.org/wiki/Wikipedia:Text_of_the_Creative_Commons_Attribution-ShareAlike_4.0_International_License) | Text CC BY-SA 4.0; attribution required. | Journals: the short summary, shown with a link to the article. |
| [Zotero](https://www.zotero.org/support/dev/web_api/v3/start) (local API of the Zotero 7 app, or the zotero.org Web API) | The user's own library, read with the user's own key; Zotero's API terms apply. | Optional. Read-only: Write's References panel lists items and copies the chosen ones into the paper's `.bib`. The zotero.org key stays in the system keychain. |
| Mendeley | — | Not contacted. Users export BibTeX or RIS from Mendeley themselves and drop the file into Write. |
| [Exa](https://exa.ai) (keyless search through pi-web-access), [DuckDuckGo](https://duckduckgo.com) | Each service's terms. | Only for local chats on a model that can use tools: the model's web searches and the pages it reads. |
| [arXiv](https://arxiv.org), publishers' open-access PDFs (located through OpenAlex), [Europe PMC](https://europepmc.org) full text | Each source's terms; papers keep their own copyright and licences. | Check sources: the open text of a cited paper is read to find the passage that matches a claim, kept locally for a month, never shown beyond short passages or re-hosted. |
| [YouTube](https://www.youtube.com/t/terms) channel feeds and the privacy-enhanced embedded player, podcast RSS feeds, [Apple Podcasts search](https://performance-partners.apple.com/search-api) | Each service's terms; talks and episodes stay their creators'. | Talks: channel and feed metadata read once a week; videos play in YouTube's own player and episodes from their own audio files. Nothing is downloaded or re-hosted. |
| [Semantic Scholar API](https://www.semanticscholar.org/product/api), [NCBI E-utilities (PubMed)](https://www.ncbi.nlm.nih.gov/books/NBK25497/), [Europe PMC](https://europepmc.org/RestfulWebService), [INSPIRE-HEP](https://github.com/inspirehep/rest-api-doc), [Unpaywall](https://unpaywall.org/products/api) | Free for non-commercial research use under each service's terms; some ask for a contact email and modest request rates. | Only when the optional Research Desk tools are installed in Feynman and Feynman calls them: one request per search, at the model's pace, with the user's sharing email as contact when set. Results are shown in the chat, not stored by Research Desk. |

Abstracts and paper metadata collected in a user's `~/.research-desk` database are for that user's own use. Do not
publish such databases: some abstracts are under the publishers' or authors' copyright.

## AI model providers (the user's own accounts)

Research Desk sends requests only through the model each user sets up in Feynman, billed to that user, and shows the
tokens and cost of every reply as the provider reports them. It never
handles, stores or shares other people's credentials.

- **Anthropic (Claude).** Anthropic's [legal and compliance page](https://code.claude.com/docs/en/legal-and-compliance)
  says OAuth sign-in with a Claude Free, Pro or Max subscription is intended for Claude Code and Anthropic's own
  apps. Third-party tools should use an API key from the [Claude Console](https://platform.claude.com/) or a
  supported cloud provider. **Use an Anthropic API key with Research Desk**, either through `feynman model login
  anthropic` (choose the API-key option) or `./install.sh --reset-key`.
- **OpenAI (ChatGPT).** "Sign in with ChatGPT" (`openai-codex`) is not an officially documented integration for
  third-party apps and may stop working. An OpenAI API key (`feynman model login openai`) is the supported route.
- **Google (Gemini).** Uses the user's own Gemini API key. On the free tier, Google may use prompts and responses to
  improve its products; see Google's Gemini API terms.
- **Other providers** (Hugging Face, Moonshot, DeepSeek, Mistral, xAI, OpenRouter and more) work if the user sets Feynman
  up with them; Research Desk itself only offers Feynman and local Ollama chats.
- **Ollama (local models).** Nothing leaves your computer. Each model has its own licence (for example the Gemma terms or
  Qwen's licence), which the user accepts when pulling it.
- Each provider's usage policy applies to what is sent through it.

## Names

Claude, ChatGPT, Gemini, Feynman, arXiv, bioRxiv, Crossref, OpenAlex, Ollama, Zotero, Mendeley, Hugging Face, Kimi and
the other providers listed above are names of their owners'
products and are used only to identify the services Research Desk can connect to. Research Desk is an independent
project, not affiliated with or endorsed by any of them, and it uses none of their logos.
