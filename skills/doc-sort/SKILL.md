---
name: doc-sort
description: "Checks a git repository's .md files, sorted by kind (rules, current, decisions, todo, reference). Use for /doc-sort and when the user asks to check or audit a repository's documents: references to files or sections that no longer exist, documents that are too long, documents CLAUDE.md / README.md do not lead to, documents without a kind, moving documents to the folder of their kind with every reference corrected, starting the documents of a new repository (init), what to read before changing a file (where, by a map in the overview), splitting a long overview by when it is read (layers), writing into the manual and CLAUDE.md how the documents are used (guide), or setting up .doc-sort.toml. Not for writing documents or for checking code."
---

# doc-sort

| User says | Do |
|---|---|
| `/doc-sort check`, `/doc-sort`, `/doc-sort 查` | Run the check, report the result |
| `/doc-sort tidy`, `/doc-sort 整理`, "sort these documents" | Read [tidy.md](tidy.md) and follow it |
| `/doc-sort init`, "start the documents for this new project" | Read [init.md](init.md) and follow it |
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

Names in backticks without a folder, such as `stddef.h`, that match no file are
only possible problems: their number is printed, `--possible` lists them. Mention
the number; look through them only if the user asks.

A document that "is only on this computer" exists here, but git ignores it, so the
reference breaks in every other clone. Tell the user. It is theirs to decide
whether to track it, to change the reference or to put it in `allow_missing`.

`CHANGELOG.md` and `SKILL.md` need not be in the index.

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

## Settings

`.doc-sort.toml` at the repository's top, in UTF-8: use the Write tool, since on
Windows the output of `print` sent to a file with `>` is not UTF-8. Without the
settings the check still runs, but kinds are not checked.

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
