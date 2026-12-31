# Design

Agreed 2026-12-31.

## Purpose

Install once; in every repository, see whether the documents are intact and
whether each has a kind. Files are sorted by the kind of information they hold,
not by the steps of a job.

## Approaches

| | Trade-off |
|---|---|
| **Plugin with one standard-library script** (chosen) | nothing to install besides Python; updates with the plugin |
| Plugin plus a PyPI package, as code_tograph does | needs `uv` and a release per version; worth it only with dependencies |
| Copy a script into each repository | has to be redone in every repository, which is what this replaces |

## Decisions

- **Settings name files as well as folders.** One folder can hold several kinds.
- **Missing references in `decisions` are counted, not listed.** History names
  things that were later removed.
- **A bare name that matches no file is only possible.** In seven repositories 21 of 22
  were system headers, examples or generated files. After `tidy` it does count: there it
  is known that the move broke it.
- **Names in English.** Commands, settings, output and file names.
- **Non-ASCII file names are left for later**, and their number is printed, so a
  short result is not taken for a complete one.
- **Submodules are named, not checked.** They belong to other projects. The
  answer is the same whether they are downloaded or not. A repository describes
  its submodules in its own `setup.md`, not in a separate document.
- **`Class::member` is not checked.** It belongs to C++ projects.

"Which file, which section" is an idea from
[ICM](https://github.com/RinDig/Interpretable-Context-Methodology). The check covers
section references that are already written. A table in `CLAUDE.md` (task, file,
section) is drafted by Claude during `tidy` and agreed to separately.

## Skill text

- **One file per command that needs judgement** (`tidy.md`, `init.md`, `layers.md`, `guide.md`),
  read when it is used. `check` runs most often and needs none of them.
- **The script's path stands only in `SKILL.md`**: the plugin's folder is filled in there, not in
  files that are read later.

## Init

- **Instructions only, no script.** What to write is judgement; the check then
  confirms that the result has no problems.
- **Few files, no empty folders.** Folders come from `tidy`, once there are
  enough documents of a kind.
- **Existing files are never touched.** A missing link to the new index is
  proposed separately.

## Tidy

- **Judgement and mechanics are apart.** Claude reads the documents and writes a
  plan (kind, new place, headings of mixed files). The script checks the plan,
  moves and edits. The plan stays outside the repository.
- **One plan entry can cover a folder**, so that a repository in good order needs a
  few lines, not one per document. The closest entry wins, as in the settings. It
  only gives a kind: moves and mixed files are listed one by one, because moving
  a whole folder on one line is easy to agree to by mistake.
- **Preview first.** `--apply` also needs the agreed numbers.
- **All or nothing to undo.** It starts only from a clean working tree, so one
  `git restore` brings everything back. It never commits.
- **What is changed:** Markdown links, and full paths in any text file, byte for
  byte otherwise (line endings and encodings stay). In `decisions` only links are
  changed: an old path in the text is part of the record.
- **What is only listed:** paths that cannot be tied to the file with certainty,
  and anything in files with non-ASCII names or under `ignore`.
- **Mixed files are not split.** That changes content.

## Layers and the map

- **Layers follow when a document is read**, kinds follow what it holds. The layer
  is judgement, so it is in the instructions (`layers.md`) and not a setting.
- **The map is a Markdown table in the overview**, not a file of its own: people read
  it too, and it stays next to the text it leads to. `map` in the settings names the
  document. Without it nothing is checked and the output is as before.
- **One step only.** A map that leads to another map brings back the long search.
- **`where` does not guess.** It names the closest rows, or says that there is none. It is
  not called `find`, because code_tograph has a `find` for functions and both are
  used in one repository. The exit codes mean the same in both.
- **A header and its source are one unit** in the map: people name the header. The check
  still wants the named file itself to exist.
- **Modules as in code_tograph:** a source root at the top is left out, so that a row covers a
  class's header and source. Only the rule is borrowed: code_tograph need not be there.
- **Quoted names are checked only right beside the overview's name.** Missing some is
  better than false alarms in source files.
- **`layers.md` is read only when needed**, as it recommends itself.

- **Files with many topics are listed by hand** (`many_topics`). Counting commits finds
  candidates, but whether a file mixes topics is judgement. `where` only adds a reminder.

## Guide

- **The manual holds the text, `CLAUDE.md` only points to it.** People and Claude read the same,
  and what is read in every conversation stays short.
- **No list of places in either.** The index and the map have them; a copy goes out of date.
- **It must work without the plugin**, so each command stands beside the way to do it by hand.
- **Instructions only, no script**, as for init: what to write is judgement.

`checking.py` finds problems, `tidying.py` moves files, `mapping.py` reads the map,
`places.py` compares paths, `doc_sort.py` is the command.
