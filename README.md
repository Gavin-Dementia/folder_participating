# doc-sort

A Claude Code plugin that checks and sorts a repository's `.md` files. Install it
once and use it in every repository.

`/doc-sort check` only reads. It lists:

- references to files or sections that do not exist
- files that are too long (over 300 lines by default)
- files that `CLAUDE.md` and `README.md` do not lead to
- files without a kind

`/doc-sort tidy` proposes a folder for each document by its kind, as a numbered
list. After you say which numbers, it moves those files and corrects the
references to them, in source comments too. It does not commit, refuses to start
while there are uncommitted changes, checks again afterwards and prints the
command that undoes everything. Files that hold two kinds are listed, not split.
A folder that holds one kind and stays takes one line in the plan and the list.

`/doc-sort init` starts the documents of a new repository. It asks what the
project is, lists the files it would create (`CLAUDE.md`, an index, a setup guide, a
todo list and the settings) and writes them after you agree. Files that exist are
left as they are.

## Install

Needs git and Python 3.11 or newer.

```
/plugin install doc-sort --marketplace Gavin-Dementia/folder_participating
```

Then, in any repository: `/doc-sort check`

Without Claude: `python skills/doc-sort/scripts/doc_sort.py check --repo <folder>`

## Settings

One small file per repository, `.doc-sort.toml`, says which file or folder is
which kind: `rules`, `current`, `decisions`, `todo`, `reference`. The keys are
explained in [the skill](skills/doc-sort/SKILL.md) under Settings. Two real ones are
in [`examples/`](examples/).

## Limits

- Files with non-ASCII names are not read or moved. The output says how many were skipped.
- Submodules are other projects: they are listed with their address, and neither
  their files nor references into them are checked. A bare file name counts as a
  submodule's only if some document also gives its full path there.
- References inside code blocks, and commands with spaces in backticks, are not looked at.
- A path in backticks is reported only when it is clearly one: it names a `.md`
  file, or its first folder exists. If a whole folder is gone, other paths into it are missed.
- `tidy` changes a reference when the full path is written out. Others, such as a path
  split over two lines, are listed for you to look at.
- Section numbers (`§3`) are checked only in files with numbered headings.

## Working on it

`python -m unittest discover tests`; CI also runs `tests/trial.py` on Linux and Windows. What it should do and why is in
[`docs/design.md`](docs/design.md).
