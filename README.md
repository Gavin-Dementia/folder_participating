# doc-sort

A Claude Code plugin that checks a repository's `.md` files. Install it once and
use it in every repository.

It lists:

- references to files or sections that do not exist
- files that are too long (over 300 lines by default)
- files that `CLAUDE.md` and `README.md` do not lead to
- files without a kind

It only reads. Moving files into place (`tidy`) is planned, not built.

## Install

Needs git and Python 3.11 or newer.

```
/plugin install doc-sort --marketplace Gavin-Dementia/folder_partipating
```

Then, in any repository: `/doc-sort check`

Without Claude: `python skills/doc-sort/scripts/doc_sort.py check --repo <folder>`

## Settings

One small file per repository, `.doc-sort.toml`, says which file or folder is
which kind: `rules`, `current`, `decisions`, `todo`, `reference`. The keys are
explained in [the skill](skills/doc-sort/SKILL.md) under Settings. Two real ones are
in [`examples/`](examples/).

## Limits

- Files with non-ASCII names are not read. The output says how many were skipped.
- Submodules are other projects: they are listed with their address, and neither
  their files nor references into them are checked. A bare file name counts as a
  submodule's only if some document also gives its full path there.
- References inside code blocks, and commands with spaces in backticks, are not looked at.
- A path in backticks is reported only when it is clearly one: it names a `.md`
  file, or its first folder exists. If a whole folder is gone, other paths into it are missed.
- Section numbers (`§3`) are checked only in files with numbered headings.

## Working on it

`python -m unittest discover tests`. What it should do and why is in
[`docs/design.md`](docs/design.md).
