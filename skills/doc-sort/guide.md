# The manual: how the documents are used

Writes into the repository's manual how its documents are used, for people and for
Claude alike, and points to it from `CLAUDE.md`. It has to make sense to someone
who does not have this plugin.

## What goes where

**The manual** is the document that says how to work in the repository:
`docs/guides/dev-workflow.md`, `CONTRIBUTING.md` or the like. If there is one, add to
it, in the section that already speaks of documents if it has one. Only if there is
none, propose a new file: `docs/guides/documents.md` where `docs/guides/` exists, else
`docs/documents.md`. It answers four questions, in some ten to twenty lines:

1. **Which document holds what?** One link to the index. Do not copy the list of
   files: copies go out of date.
2. **What do I read before changing a file?** With a map: find the file in the table
   (link it; the closest path wins), read what its row names and stop there; with
   the plugin, `/doc-sort where <file>` does the same. If the settings have
   `many_topics`, name those files and say to look up the topic too.
   Put a topic in quotes, `/doc-sort where "Shadows"`: the check then notices when it
   is renamed.
   Without a map: start from the index. Do not mention `where`, it would fail.
3. **What do I update when I add, move or rename something?** Only what this
   repository has: the index for a document, the map's row for a source file,
   `.doc-sort.toml` for a document's kind or a path it names.
4. **How do I check it?** `/doc-sort check` with the plugin, the repository's own
   script if it has one, and by hand without either: open the links you touched.

**`CLAUDE.md`** gets one or two lines, since it is read in every conversation: what to do
before changing code (with a map: `/doc-sort where <files>`, or the table where the
plugin is missing; without a map: the index), and a link to the manual. No list of files.

## Do it

1. Run the check. Read `CLAUDE.md`, `README.md`, the index, the settings and the manual if
   there is one. Look for what already answers the four questions, and for sentences
   that say something else, such as "read the whole overview first" where there is a map.
2. Propose, changing nothing in the repository: a diff for each file with the exact
   wording. Leave out what is already written, and say where it is. Replace a sentence
   that says something else, do not add a second one beside it. For a new file, include its line
   in the index, and in `.doc-sort.toml` if kinds are set there. If all is there already,
   say so and stop.
3. Ask whether to write it. Answers to questions and wishes about the wording are not
   a yes: show the new diff and ask again.
4. Only after the user has said to write it, make exactly those changes and keep each
   file's line endings. If a file has changed since the proposal, show the diff again.
5. Run the check, and with a map `where` for one file. Report problems that were not
   there in step 1. Do not commit unless asked.

If the repository has no index either, say that `init` starts one, and stop there
unless the user wants the manual alone.
