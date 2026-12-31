---
name: doc-sort
description: "Checks a git repository's .md files, sorted by kind (rules, current, decisions, todo, reference). Use for /doc-sort and when the user asks to check or audit a repository's documents: references to files or sections that no longer exist, documents that are too long, documents CLAUDE.md / README.md do not lead to, documents without a kind, moving documents to the folder of their kind with every reference corrected, starting the documents of a new repository (init), what to read before changing a file (where, by a map in the overview), splitting a long overview by when it is read (layers), writing into the manual and CLAUDE.md how the documents are used (guide), or setting up .doc-sort.toml. Not for writing documents or for checking code."
---

# doc-sort

| User says | Do |
|---|---|
| `/doc-sort check`, `/doc-sort`, `/doc-sort 查` | Run the check, report the result |
| `/doc-sort tidy`, `/doc-sort 整理`, "sort these documents" | See Tidy |
| `/doc-sort init`, "start the documents for this new project" | See Init |
| `/doc-sort where X`, "what do I read before changing X" | See Where |
| `/doc-sort layers`, `/doc-sort 分層`, "split this overview", "make a map" | Read [layers.md](layers.md) and follow it |
| `/doc-sort guide`, `/doc-sort 手冊`, "write down how to use the documents", "put in CLAUDE.md where things are" | Read [guide.md](guide.md) and follow it |
| "set up doc-sort here" | See Settings |

## Check

From inside the repository:

```
python "${CLAUDE_PLUGIN_ROOT}/skills/doc-sort/scripts/doc_sort.py" check
```

Use `python3` where `python` does not exist. It needs Python 3.11 or newer and
git, nothing else. `--repo DIR` checks another folder, `--config FILE` uses
settings from elsewhere. Exit code: 0 nothing found, 1 problems listed, 2 could
not run (the message says why).

With a map set (see [layers.md](layers.md)), it also says how many files no row of the
map covers, under the top folders the map speaks of; `--unlisted` lists them. That is
information, not a problem: some files need no topic.

Submodules are other projects: the output names them and does not check them.
They are not problems to fix.

It only reads. Report what it printed, including the numbers of files and
references it skipped. Do not fix anything unless the user asks. A hit can be a
false one, such as a name used as an example: read the line before calling it
broken. For names that are rightly absent, suggest `allow_missing`.

## Where

Where the settings name a map (a table: topic, paths, what to read):

```
python "${CLAUDE_PLUGIN_ROOT}/skills/doc-sort/scripts/doc_sort.py" where src/shadow/map.cpp
```

It takes paths from the repository's top, modules (`vulkan/frame`) or topics,
several at once, and prints
the file and lines to read. Read those and stop there. If it adds that a file holds
many topics, pick the one you are changing from the list at the end and look it up by name. If the path is not in the
map it says so: go to the overview it names, do not guess a topic. Exit code 1:
something was not found; 2: no map is set, or it cannot be read.

## Tidy

You judge what each document is; the script moves files and corrects references.
Move nothing by hand.

1. Run the check. Look at the folders first: an index, the headings and the first
   lines often show that a folder holds one kind. Read whole the documents that
   could be an exception, hold two kinds or move.
2. Write a plan outside the repository (a temporary folder).
   Use the Write tool: the plan must be UTF-8, and on Windows the output of
   `print` sent to a file with `>` is not. If a script has to make it, open the
   file with `open(path, "w", encoding="utf-8")`.

   ```toml
   [[file]]
   path = "docs/history/"               # a folder: every .md in it is this kind and stays
   kind = "decisions"

   [[file]]
   path = "docs/why-dag.md"
   kind = "decisions"
   to   = "docs/decisions/why-dag.md"   # leave out if it stays

   [[file]]
   path  = "docs/bugs.md"               # holds two kinds: name the headings
   mixed = { todo = ["Open"], decisions = ["Fixed"] }
   ```

   One entry for a folder of one kind; entries for single files only where they
   differ, move or are mixed. A folder entry takes `path`, ending in `/`, and `kind`,
   nothing else. The closest entry wins, those in `.doc-sort.toml` included, and
   what has the right kind there can be left out of the plan.

   Where to: the folder the repository already uses for that kind. If there is
   none, and three files or more are of that kind, a new one: `docs/guides`
   (rules), `docs/architecture` (current), `docs/decisions`, `docs/planning`
   (todo), `docs/reference`. Otherwise leave the file. "Nothing to move" is a good
   answer. README, CLAUDE, CONTRIBUTING, LICENSE and the like never move.
3. Preview. It changes nothing:

   ```
   python "${CLAUDE_PLUGIN_ROOT}/skills/doc-sort/scripts/doc_sort.py" tidy --plan FILE
   ```

   `--edits` also prints every reference that would change.
4. Show the user the numbered list, the mixed files and the references to look at
   by hand. Say which documents you judged by headings or an index without
   reading them. Ask which numbers to move.
5. Only with their answer, the same command with `--pick all`, `--pick 1,3-5` or
   `--except 2`, and `--apply`. It refuses while there are uncommitted changes.
6. Report the new problems it lists, and the command it prints to go back. Go
   through the references left by hand with the user. If `.doc-sort.toml` no
   longer fits, propose the change. The program's own build and tests are not run:
   say so. Do not commit unless asked.

Mixed files are only listed. Splitting one changes its text, so it is a separate
job, done if the user asks.

**Reading table.** After the moves, offer a table for `CLAUDE.md`, agreed to
separately from the moves:

```
| To do this | Read | Section |
|---|---|---|
| Build | `docs/guides/dev-workflow.md` | [4. Building](docs/guides/dev-workflow.md#4-building) |
```

Take the rows from what the documents say; do not invent tasks. Keep it to the ten
or so tasks that come up most: CLAUDE.md is read every time. If it already has a
list such as "Read first", propose the table in its place, not beside it. Linked sections
are covered by the check, so run it after adding the table.

## Init

For a new repository, or one with hardly any documents. It writes the first few,
so that later ones have a place. Create nothing before the user has agreed to the
list in step 3.

1. Look at what is there: files, README, build files, `git log`. If this is not a
   git repository, say so and stop. If there are already four or more documents
   besides README, CLAUDE and the like, say that Check and "set up doc-sort here"
   fit better, and stop there unless the user still wants this.
2. Ask, in one message, what the repository does not show and the user has not
   said: what the project is for, how it is set up and run, what comes first, and
   any rule for working on it. Skip what you already know. An answer may be
   "not decided yet".
3. List the files you would create, each with its kind and one line on what it
   would say, and those that exist already: "exists, skipped". Ask whether to
   create them. Steps 2 and 3 can share a message when little is unknown.

   Answers to the questions are not a yes to the list. If the reply only answers,
   create nothing: show the list again with the answers worked in, and ask.

   | File | Kind | Holds |
   |---|---|---|
   | `CLAUDE.md` | rules | what the project is in a line or two, a pointer to `docs/README.md`, the rules the user gave |
   | `docs/README.md` | current | the index: each document, linked, with one line on what it holds |
   | `docs/setup.md` | current | requirements, how to install and run; submodules, if there are any |
   | `docs/todo.md` | todo | what is not done yet, first things first |
   | `.doc-sort.toml` | | the kinds of the files above and of any document already there |

   Leave out a file with nothing to say yet, and say why. Add no empty folders and
   no other documents: when there are more, Tidy sorts them.
4. Only after the user has said to create them, write them. In English unless the user wants otherwise,
   short, and only from the user's answers and what the repository shows. No
   made-up commands, versions or plans, no empty headings, no placeholders.
   Never overwrite or edit a file that exists. If neither the existing CLAUDE.md
   nor README.md leads to `docs/README.md`, show the line that would and ask about
   it separately.
5. Run the check. Fix what it finds in the files you wrote, and report the rest.
   Do not commit unless asked.

## Settings

`.doc-sort.toml` at the repository's top, in UTF-8: use the Write tool, as for a
plan. Without it the check still runs, but
kinds are not checked.

| Kind | Holds |
|---|---|
| `rules` | how to work here |
| `current` | how things are now; must match the code |
| `decisions` | why it was done so, and other history; missing references are only counted |
| `todo` | what is not done yet |
| `reference` | outside material to look things up in |

```toml
rules     = ["CLAUDE.md"]
current   = ["README.md", "docs/architecture/"]
decisions = ["docs/decisions/"]
todo      = ["docs/planning/open-items.md"]

ignore        = ["examples/"]        # not read at all
keep          = ["docs/notes.md"]    # tidy never moves it
allow_missing = ["build/generated/"] # fine if it does not exist
max_lines     = 300                  # the default
map           = "docs/architecture/overview.md"  # only if it holds a map, see layers.md
many_topics   = ["src/renderer.cpp"] # `where` says to look up the topic by name too
```

An entry is a file or a folder; the most specific one wins. Leave out kinds the
repository does not use.

To set up a repository: read its documents, propose this file, and say in a few
words why for each entry that is not obvious. Write it only after the user agrees.
