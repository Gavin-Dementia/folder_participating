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
- **Names in English.** Commands, settings, output and file names.
- **Non-ASCII file names are left for later**, and their number is printed, so a
  short result is not taken for a complete one.
- **Submodules are named, not checked.** They belong to other projects. The
  answer is the same whether they are downloaded or not. Whether a repository
  should describe its submodules in a document of its own is still open.
- **`Class::member` is not checked.** It belongs to C++ projects.

"Which file, which section" is an idea from
[ICM](https://github.com/RinDig/Interpretable-Context-Methodology). The check covers
section references that are already written. A table in `CLAUDE.md` (task, file,
section) is left to `tidy`.

## Second version: `tidy`

List each file with its kind, where it would move, and every place that names it,
source files included. Move only after the user agrees.
