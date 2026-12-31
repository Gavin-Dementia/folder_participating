# Layers and the map

For a document that has to be read before any change in an area, and has grown so
long that most of it is beside the point each time.

## Three layers, by when they are read

| Layer | Read | Usually |
|---|---|---|
| Entry | every time | `CLAUDE.md` |
| Overview | before changing something of that sort | `docs/architecture/overview.md` |
| Details | only when that topic is touched | a file per topic, beside the overview |

Reading stops at the details: they do not send the reader on to a fourth layer.
`decisions` are not a layer. They say why, and are read when someone asks why.

A section moves out of the overview only if the answer to all three is yes:

1. Is it not needed for most changes in the area?
2. Can it be understood without the text around it?
3. Can one sentence in the overview say when to read it?

Length is a reason to look, not a reason to split. A rule that breaks something
when it is not followed stays in the overview, even if it is about one topic.

## The map

One table in the overview, with these three column titles
("Read before changing" does as well as "Before changing"):

```
| Topic | Before changing | Details |
|---|---|---|
| Shadows | `src/shadow/`, `shaders/shadow_*` | [Shadows](#shadows), [shadows.md](shadows.md) |
| Camera | `core/Camera.*` | [Camera](#camera) |
| Ray tracing | `vulkan/raytracing/` | [Ray tracing](#ray-tracing), [ray-tracing.md](ray-tracing.md) |
```

- **Topic:** a fixed name. Comments in the code say `"Shadows" in overview.md` and
  never name the details file, so that a later split changes only the table.
- **Before changing:** files, folders ending in `/`, or names with `*`, in backticks, from
  the repository's top. The closest one wins. Leave out a source root at the top (`src`,
  `include`, `lib` and the like) to name a module: `vulkan/raytracing/` is both
  `src/vulkan/raytracing/` and `include/vulkan/raytracing/`. Prefer that where a class
  has its header and its source in two trees. For C and C++, naming the header or the
  source is enough: the same name in the same module is one unit.
- **Details:** a link to a file or a section. A topic that stays in the overview
  links to its section there. A topic that moved but left rules in the overview links
  to both, the section with the rules and the details file. With only the file, a
  reader who follows the table misses the rules.

Some files hold a bit of every topic, and their row says too little. List them in the
settings as `many_topics`, written like the paths in the table, and `where` adds a
reminder to look up the topic by name. Candidates are the files that most commits
touch: `git log -n 200 --format= --name-only | sort | uniq -c | sort -rn`. Few, or
the reminder is no longer noticed.

One table, one step: no details file has a map of its own. Six to ten rows. More
means that the topics are too small.

## Do it

1. Run the check. Read the overview whole, and look at which folders the code has
   and which comments name the overview. If the repository has a
   `.code_tograph.toml` and `code-tograph-query` runs, start the topics from its
   `modules` list (what exists, and what calls what) and merge them into six to ten.
   Its `X.*` can go into the table as it is, its `(root)` cannot: name the files.
2. Propose, changing nothing: the table; for each section whether it stays or
   moves, with the answer that decides it; the lines that must stay; and the new
   wording where `CLAUDE.md` tells the reader to read the whole overview, which
   would undo the gain. Suggest splitting **one** topic first, to see if it helps.
3. Ask which of these to do. Answers to other questions are not a yes.
4. For each section agreed to:
   - Copy its lines with a script, as bytes, not by retyping. In the new file they
     follow a title and nothing else is changed, except links that are relative to
     another folder.
   - In the overview keep the heading as it is, so that links to it still work, with
     the rules that stay, one sentence on when to read the details, and the link.
   - Compare with `git show HEAD:<overview>`: every line that left the overview is
     in the new file, in the same order. Report the two line counts.
5. Add the table, set `map` (and `many_topics`, if agreed) in `.doc-sort.toml`, add the new file to the index of
   documents. Point comments that name a heading which moved to the topic; ask
   first, since that edits source files.
6. Run the check, and `where` for one path of each topic. Report problems that were
   not there in step 1. Do not commit unless asked.

Then suggest `/doc-sort guide`: it writes down for everyone how the table is used.

Later, to see which documents a change concerns, give `where` the files that `git diff
--name-only` lists, or the modules in `code-tograph-query changes`.

Not in `init`: a new repository has nothing to split.
