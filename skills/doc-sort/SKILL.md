---
name: doc-sort
description: "Checks a git repository's .md files, sorted by kind (rules, current, decisions, todo, reference). Use for /doc-sort and when the user asks to check or audit a repository's documents: references to files or sections that no longer exist, documents that are too long, documents CLAUDE.md / README.md do not lead to, documents without a kind, or setting up .doc-sort.toml. Not for writing documents or for checking code."
---

# doc-sort

| User says | Do |
|---|---|
| `/doc-sort check`, `/doc-sort`, `/doc-sort 查` | Run the check, report the result |
| `/doc-sort tidy`, `/doc-sort 整理` | Say it is not built yet (planned for the second version). Do not move files by hand in its place |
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

Submodules are other projects: the output names them and does not check them.
They are not problems to fix.

It only reads. Report what it printed, including the numbers of files and
references it skipped. Do not fix anything unless the user asks. A hit can be a
false one, such as a name used as an example: read the line before calling it
broken. For names that are rightly absent, suggest `allow_missing`.

## Settings

`.doc-sort.toml` at the repository's top. Without it the check still runs, but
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
allow_missing = ["build/generated/"] # fine if it does not exist
max_lines     = 300                  # the default
```

An entry is a file or a folder; the most specific one wins. Leave out kinds the
repository does not use.

To set up a repository: read its documents, propose this file, and say in a few
words why for each entry that is not obvious. Write it only after the user agrees.
