# Tidy: move documents to the folder of their kind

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
   python ".../skills/doc-sort/scripts/doc_sort.py" tidy --plan FILE
   ```

   The full path of the script is the one in the command under Check in the skill.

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
