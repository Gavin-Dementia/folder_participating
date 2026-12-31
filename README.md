# doc-sort

A Claude Code plugin that checks and sorts a repository's `.md` files. Install it
once and use it in every repository.

`/doc-sort check` only reads. It lists:

- references to files or sections that do not exist
- files that are too long (over 300 lines by default)
- files that `CLAUDE.md` and `README.md` do not lead to
- files without a kind

A name in backticks without a folder, such as `stddef.h`, that matches no file is only counted
as possible; `--possible` lists them. A document that is on your computer but ignored by git gets
a reminder. Neither is counted as a problem. `CHANGELOG.md` and `SKILL.md` need not be in the index.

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

`/doc-sort where src/shadow/map.cpp` says what to read before changing that file, from
a table in your overview document (topic, paths, details). The table can name a module:
`vulkan/frame` stands for that folder under both `src/` and `include/`. A header stands
for its source file too, and the other way round. It only reads.

`/doc-sort layers` helps to make that table and to split an overview that has grown
long: what is read every time, what before a change of that sort, and what only for
one topic. It proposes first and changes what you agree to. How it decides is in
[`layers.md`](skills/doc-sort/layers.md).

`/doc-sort guide` writes into your manual how the documents are used: where to look, what to read
before changing a file, what to update afterwards. It adds to the manual you have or proposes a
new one, and puts a line or two in `CLAUDE.md` that lead there. You see the diff first. The
wording is for people too, with or without the plugin. See [`guide.md`](skills/doc-sort/guide.md).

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
- With a map set, `check` also looks at names quoted right beside the overview's name, such as
  `"Shadows" in overview.md`, in every text file. Other wordings, and quotes split over two lines, are missed.
  In documents it looks at topics quoted after `/doc-sort where`, such as `/doc-sort where "Shadows"`; without
  quotes they are missed.
- Only a source folder at the repository's top is left out of a module's name, not one further down.
- Section numbers (`§3`) are checked only in files with numbered headings.

## Working on it

`python -m unittest discover tests`; CI also runs `tests/trial.py` on Linux and Windows. What it should do and why is in
[`docs/design.md`](docs/design.md).
