# Models: set up and change

Research Desk has no AI of its own. Everything that uses AI (chats, the feed's ranking, briefings, Write's AI panel,
identifying your PDFs) asks a model **you** set up: through **Feynman** (Claude, ChatGPT, Gemini and others, with your own account
or key), or **on your computer** with **Ollama** (free, private, offline). This guide covers setting them up and
changing them, so you do not need Feynman's GitHub page.

## Contents

1. [The two kinds of model](#1-the-two-kinds-of-model)
2. [First time: set up Feynman](#2-first-time-set-up-feynman)
3. [Add or remove a provider](#3-add-or-remove-a-provider)
4. [Set up local models (Ollama)](#4-set-up-local-models-ollama)
5. [Which model does what, and how to change it](#5-which-model-does-what-and-how-to-change-it)
6. [Changing the model in a chat](#6-changing-the-model-in-a-chat)
7. [When a model fails: limits, quota, sign-in](#7-when-a-model-fails-limits-quota-sign-in)
8. [Commands at a glance](#8-commands-at-a-glance)
9. [Questions people ask](#9-questions-people-ask)

---

## 1. The two kinds of model

| | Through Feynman | On your computer (Ollama) |
|---|---|---|
| Examples | Claude (Anthropic), ChatGPT and Codex models (OpenAI), Gemini (Google) | gemma, qwen, llama, mistral… |
| Account | Your own, with that company: a sign-in or an API key | None |
| Cost | That company's prices (a key is pay as you go) | Free |
| Privacy | Your prompts go to that company | Nothing leaves your computer |
| Quality | The strongest for long papers, comparisons and writing | Good for short tasks, private text, offline work |
| Needs | Internet | A computer with enough memory (a 26–30B model wants about 20 GB) |

Research Desk shows the two side by side wherever you choose a model.

## 2. First time: set up Feynman

Open **Terminal** and run:

```bash
feynman setup
```

The setup wizard asks which provider to use and signs you in. When it finishes:

```bash
feynman status
```

shows what is set up, and

```bash
feynman model list
```

lists every model you can now use, grouped by provider. The one marked **current** is Feynman's default.

If anything looks wrong:

```bash
feynman doctor
```

checks the setup, the sign-ins and Feynman's runtime, and says what to fix.

## 3. Add or remove a provider

**Sign in to another provider** (you can have several):

```bash
feynman model login anthropic
```

```bash
feynman model login openai
```

```bash
feynman model login google
```

Without a name, `feynman model login` lists the providers to choose from. Depending on the provider, Feynman opens a
sign-in page in your browser, or asks for an **API key** you create on that provider's website (Anthropic Console,
OpenAI Platform, Google AI Studio). A key is billed pay as you go, usually a few cents per question. Whether a
subscription sign-in (Claude Pro or Max, ChatGPT Plus) may be used from a tool like Feynman is up to each company:
check its terms. A key is always allowed.

**Sign out** of a provider:

```bash
feynman model logout openai
```

**Set Feynman's default model** (the one new Feynman chats start on):

```bash
feynman model set anthropic/claude-opus-5-5
```

Without a model, `feynman model set` shows a list to pick from.

After adding or removing a provider, open **Settings → AI models** in Research Desk and press **Check again**: the
lists update.

## 4. Set up local models (Ollama)

1. Install Ollama from [ollama.com/download](https://ollama.com/download) and open it once.
2. Download a model in Terminal, for example:

```bash
ollama pull gemma3
```

3. See what you have:

```bash
ollama list
```

Research Desk finds Ollama's models by itself: they appear as **On this computer** in every model menu, and in
Feynman's list as `ollama/<name>`. Choose models that fit your memory; models that can **use tools** get web search
and the research databases in chats (Chat → Instructions & models).

**Remove** a model you no longer want:

```bash
ollama rm gemma3
```

## 5. Which model does what, and how to change it

| What | Which model | Change it in |
|---|---|---|
| A Feynman chat | The one picked in the chat (new chats start on Feynman's default) | The chat's **model picker**; Feynman's default with `feynman model set` |
| An Ollama chat | The local model picked in the chat | The chat's model picker |
| Write's AI panel, Radar briefings, Research suggestions | **Your AI model** | **Settings → AI models** |
| Ranking the feed, quick jobs | **Quick jobs** | **Settings → AI models** |
| Setup suggestions, longer explanations | **Longer writing** | **Settings → AI models** |
| When one of those fails | **Fallbacks**, in order, then local models | **Settings → AI models** |
| Identifying a PDF you imported (when it has no DOI) | A local model, unless you allow online ones for your own PDFs | **Settings → Private files** |

**Example.** You want the feed ranked cheaply and Write's helper to use the best model: set **Quick jobs** to
`anthropic/claude-haiku-5-5` and **Your AI model** to `anthropic/claude-opus-5-5`.

**Example.** You want nothing to leave your computer: set **Your AI model**, **Quick jobs** and **Longer writing** to an
Ollama model, clear **Fallbacks**, and leave online models off in **Settings → Private files**.

Everything you choose is kept in the desk's settings (`~/.research-desk/config.json`), so you never need to edit it by
hand.

## 6. Changing the model in a chat

In a chat, the **model picker** next to the message box lists every model Feynman can use, and the local ones. Change
it at any point, even mid-conversation: the chat goes on with the new model (useful when one reaches its limit).
**Thinking** (for example off, low, medium, high: the levels depend on the model) sets how long it reasons before it
answers.

**Feynman · local** runs the full research agent (its tools, skills, workflows) on a local model. An **Ollama** chat
is a lighter chat with a local model, with web search and the databases if the model can use tools.

## 7. When a model fails: limits, quota, sign-in

| You see | What it means | What to do |
|---|---|---|
| *limit*, *quota*, *429*, *overloaded* | The provider's limit for now | Wait, or switch model in the chat; the desk's helpers move on to their **Fallbacks** by themselves |
| *not signed in*, *no API key*, *unauthorized* | Feynman's sign-in for that provider is missing or expired | `feynman model login <provider>` |
| A fallback listed as **Not available now** in Settings → AI models | You are not signed in to that provider | Sign in, or remove it from Fallbacks |
| *Feynman not found* | Feynman is not installed, or not where the desk looks | Install it again; `feynman doctor` |
| A local model is slow or stops | Not enough memory for that model | Choose a smaller model (`ollama pull` one with fewer billions of parameters) |

## 8. Commands at a glance

| Command | Does |
|---|---|
| `feynman setup` | First-time setup wizard |
| `feynman status` | What is set up |
| `feynman doctor` | Check everything and say what to fix |
| `feynman model list` | Every model you can use now |
| `feynman model login [provider]` | Sign in to a provider (browser sign-in or API key) |
| `feynman model logout [provider]` | Sign out of a provider |
| `feynman model set [provider/model]` | Feynman's default model |
| `ollama pull <model>` | Download a local model |
| `ollama list` | Local models you have |
| `ollama rm <model>` | Remove a local model |

## 9. Questions people ask

**Which model should I use?** For reading and writing about papers, the strongest model you have through Feynman (for
example Claude Opus). For quick jobs (ranking the feed), a fast one (for example Claude Haiku). For private material or
offline, a local model.

**Does changing the model in a chat change it everywhere?** No. A chat's picker changes that chat. Feynman's default
(`feynman model set`) changes new Feynman chats. Settings → AI models changes the desk's helpers.

**Do I need an API key?** For Ollama, no. For a provider through Feynman: a key always works; some providers also
offer a sign-in, subject to their terms.

**Is my private text sent to the provider?** Chats send what you write to the chat's model. The desk never sends text
from your own PDFs to an online model unless you allow it in Settings → Private files. Local models send nothing.

**Where are the sign-ins kept?** In Feynman's folder (`~/.feynman/agent`), not in Research Desk.
