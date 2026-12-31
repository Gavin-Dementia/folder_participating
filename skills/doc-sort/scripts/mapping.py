"""The map: a table in one document that says what to read before changing what.

    | Topic | Before changing | Details |
    |---|---|---|
    | Shadows | `src/shadow/`, `shaders/shadow_*` | [shadows.md](shadows.md) |
    | Camera | `core/Camera.*` | [Camera](#camera) |

`map` in the settings names the document. Reads only.
"""
import collections
import os
import posixpath
import re

import checking
from checking import Stop, kind, parents

# taken out of a path to get its module, when at the top (the rule of code_tograph)
SOURCE_ROOTS = ("src", "source", "sources", "include", "includes", "inc", "lib", "libs")
PAIRED = (".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx", ".inl")     # a header and its source
COLUMNS = ("topic", "before changing", "details")
SAME_TITLE = {"read before changing": "before changing"}
Row = collections.namedtuple("Row", "line topic paths details")


def cells(line):
    """[(start, end)] of each cell of a table row."""
    bars = [m.start() for m in re.finditer(r"(?<!\\)\|", line)]
    if not line.lstrip().startswith("|"):
        bars.insert(0, -1)
    if not line.rstrip().endswith("|"):
        bars.append(len(line))
    return [(a + 1, b) for a, b in zip(bars, bars[1:])]


def plain(text):
    return re.sub(r"\s+", " ", re.sub(r"[`*]", "", text)).strip()


def rows(text, own_url=None):
    """The rows of every table in the text that has the three columns."""
    lines = list(checking.prose(text))
    out, order = [], None
    for i, (n, line) in enumerate(lines):
        if "|" not in line:
            order = None
            continue
        if order is None:
            names = [plain(line[a:b]).lower() for a, b in cells(line)]
            names = [SAME_TITLE.get(n, n) for n in names]
            if set(COLUMNS) <= set(names) and i + 1 < len(lines) and re.fullmatch(r"[\s|:\-]*-[\s|:\-]*", lines[i + 1][1]):
                order = [names.index(c) for c in COLUMNS]
            continue
        spans = cells(line)
        if re.fullmatch(r"[\s|:\-]*", line):
            continue
        topic, paths, details = (spans[c] if c < len(spans) else (0, 0) for c in order)
        out.append(Row(n, plain(line[slice(*topic)]), [m[1].strip() for m in checking.TICK.finditer(line[slice(*paths)])],
                       [r for r in checking.references(line, own_url) if details[0] <= r.start < details[1]]))
    return out


class Place:
    """A file, a folder, a name with `*` (not past a /), or a module: a folder
    without the source root above it, so that `vulkan/frame` is both
    src/vulkan/frame and include/vulkan/frame."""

    def __init__(self, path):
        p = posixpath.normpath(path.replace("\\", "/"))
        first = p.split("/")[0].lower()
        self.depth = p.count("/") + 1
        self.spelled = len(p.replace("*", ""))
        roots = "|".join(SOURCE_ROOTS)
        root = "" if first in SOURCE_ROOTS or first == "*" else rf"(?P<root>(?:{roots})/)?"
        body = "".join("[^/]*" if c == "*" else re.escape(c) for c in p)
        self.rule = re.compile(rf"{root}{body}(?:/.*)?" if p != "." else ".*", re.I)
        if p == ".":
            self.depth = 0
        self.pair = None if "*" in p else same_unit(p)

    def closeness(self, path):
        """None if the path is not in this place. Deeper is closer, then the one that
        spells out more."""
        m = self.rule.fullmatch(path)
        return m and (self.depth + bool(m.groupdict().get("root")), self.spelled)

    def closeness_of_pair(self, path):
        """The same, where a header also stands for its source and the other way round.
        The file itself is closer than its pair."""
        close = self.closeness(path)
        if close or not self.pair or same_unit(path) != self.pair:
            return close
        return path.count("/") + 1, len(posixpath.splitext(path)[0])


def same_unit(path):
    """include/vulkan/A.h and src/vulkan/A.cpp are both vulkan/a; None for other files."""
    stem, ext = posixpath.splitext(path.lower())
    if ext not in PAIRED:
        return None
    top, _, rest = stem.partition("/")
    return rest if rest and top in SOURCE_ROOTS else stem


class Map:
    def __init__(self, repo, conf):
        self.repo, self.conf = repo, conf
        self.doc = posixpath.normpath(conf["map"])
        self.there = self.doc in repo.files and self.doc.lower().endswith(".md")
        self.text = repo.read(self.doc) if self.there else ""
        self.rows = rows(self.text, repo.own_url)
        self.lines = {r.line for r in self.rows}
        self.names_read = 0

    # --- the check ---

    def problems(self):
        if not self.there:
            return [f"{self.doc}  is not an .md file of this repository"]
        if not self.rows:
            return [f"{self.doc}  has no table with the columns Topic, Before changing (or Read before changing), Details"]
        out, first = [], {}
        for r in self.rows:
            def add(text):
                out.append(checking.where(self.doc, r.line, text))
            if not r.topic:
                add("a row without a topic")
            elif first.setdefault(r.topic.casefold(), r.line) != r.line:
                add(f"'{r.topic}' is also in line {first[r.topic.casefold()]}")
            if not r.paths:
                add(f"'{r.topic}' names no path in backticks")
            for p in r.paths:
                if not self.known(p):
                    add(f"{p}  matches no file")
            if not r.details:
                add(f"'{r.topic}' names no file or section to read")
            for ref in r.details:
                why = self.unreadable(ref)
                if why:
                    add(f"{ref.text}{f' §{ref.section}' if ref.section else ''}  {why}")
        return list(dict.fromkeys(out)) + self.wrong_names()

    def uncovered(self, names):
        """What to say about files that no row covers. It looks only under the
        top folders that the table itself speaks of, and not at documents."""
        places = [Place(p) for r in self.rows for p in r.paths]
        tops = {f.split("/")[0] + "/" for f in self.repo.files if "/" in f and any(p.closeness(f) for p in places)}
        files = [f for f in self.repo.files if f.startswith(tuple(tops)) and not f.lower().endswith(".md")]
        if not files:
            return []
        lost = [f for f in files if not any(p.closeness_of_pair(f) for p in places)]
        where = ", ".join(sorted(tops))
        if not lost:
            return [f"every file under {where} is in a row"]
        text = f"{len(lost)} of {len(files)} files under {where} are in no row"
        return [text + ":" + "".join(f"\n      {f}" for f in lost) if names else text + " (check --unlisted lists them)"]

    def allowed(self, path):
        allow = {posixpath.normpath(p) for p in self.conf.get("allow_missing", [])}
        return bool(allow & {*parents(posixpath.normpath(path))})

    def known(self, path):
        if self.allowed(path) or self.repo.in_submodule(posixpath.normpath(path)):
            return True
        place = Place(path)
        return any(place.closeness(f) for f in self.repo.files)

    def unreadable(self, ref):
        state, path = self.repo.resolve(self.doc, ref)
        if state == "submodule" or state == "missing" and self.allowed(path):
            return None
        if state != "found" or path is None:
            return "does not exist" if state == "missing" else "is not clearly one file"
        if not path.lower().endswith(".md"):
            return None
        text = self.repo.read(path)
        anchors, numbers = checking.sections(text)
        if ref.anchor and ref.anchor.lower() not in {a.lower() for a in anchors}:
            return "has no such section"
        if ref.section and ref.section not in numbers:
            return "has no such section"
        if path != self.doc and rows(text):
            return "has a map of its own: details are where the reading stops"
        return None

    def wrong_names(self):
        """`"Some name" in overview.md` anywhere, when neither a topic nor a heading
        has that name. Only quotes right beside the file's name count."""
        base = posixpath.basename(self.doc)
        file = rf"`?((?:[\w.\-]+/)*{re.escape(base)})(?![\w/#\-]|\.\w)"
        before = re.compile(rf'"([^"]{{2,120}})"(?:\s+(?:in|of)\s+|\s*\(){file}')
        after = re.compile(rf"(?<![\w./\-]){file}`?(?:['’]s)?:?\s+\(?\"([^\"]{{2,120}})\"")
        names = [plain(n).casefold() for n in
                 [r.topic for r in self.rows] + [h[2] for h in checking.headings(self.text)]]
        out = []
        for f in self.repo.files:
            k = kind(f, self.conf.get("kind_of", {})) if f.lower().endswith(".md") else None
            text = None if k in ("ignore", "decisions") else self.repo.raw(f)
            if text is None or base not in text:
                continue
            for n, line in enumerate(text.splitlines(), 1):
                for rule, name, path in ((before, 1, 2), (after, 2, 1)):
                    for m in rule.finditer(line):
                        # an odd number of quotes before it: this one closes, it does not open
                        if line[:m.start(name) - 1].count('"') % 2 or not self.is_doc(m[path]):
                            continue
                        self.names_read += 1
                        said = plain(m[name]).rstrip(".,;:").casefold()
                        if not any(re.match(re.escape(said) + r"(?!\w)", known) for known in names):
                            out.append(checking.where(f, n, f"\"{m[name]}\" is neither a topic nor a heading there"))
        return out

    def is_doc(self, path):
        path = re.sub(r"^(?:\.{1,2}/)+", "", path)
        if "/" not in path:
            return len(self.repo.by_name[path]) == 1
        return f"/{self.doc}".endswith(f"/{path}")

    # --- where ---

    def where(self, query):
        """(rows to read, wider rows left out)"""
        same = [r for r in self.rows if r.topic.casefold() == plain(query).casefold()]
        if same:
            return same, []
        near, wide = set(), set()       # lines of rows
        for path in self.paths(query):
            score = {}                  # {row's line: how close its closest place is}
            for r in self.rows:
                close = [c for p in r.paths if (c := Place(p).closeness_of_pair(path))]
                if close:
                    score[r.line] = max(close)
            best = max(score.values(), default=None)
            near |= {n for n in score if score[n] == best}
            wide |= {n for n in score if score[n] != best}
        return [r for r in self.rows if r.line in near], [r for r in self.rows if r.line in wide - near]

    def paths(self, query):
        """What the query can mean: a path, a file's name alone, or a module."""
        path = self.from_top(query)
        named = self.repo.by_name.get(path, []) if "/" not in path else []
        if len(named) == 1:
            return named
        if self.repo.exists(path):
            return [path]
        place = Place(path)
        tops = sorted({f.split("/")[0] for f in self.repo.files
                       if place.closeness(f) and f.split("/")[0].lower() in SOURCE_ROOTS})
        return [f"{top}/{path}" for top in tops if not path.startswith(top + "/")] or [path]

    def inside(self, query):
        """Topics with a file in the folder asked for."""
        folders = tuple(p.casefold() + "/" for p in self.paths(query))
        files = [f for f in self.repo.files if f.casefold().startswith(folders)]
        return [r for r in self.rows if any(Place(p).closeness_of_pair(f) for p in r.paths for f in files)]

    def from_top(self, query):
        if os.path.isabs(query):
            try:
                query = os.path.relpath(os.path.realpath(query), os.path.realpath(self.repo.root))
            except ValueError:      # another drive
                pass
        return posixpath.normpath(query.replace("\\", "/"))

    def place(self, ref):
        """`docs/a.md  lines 10-42  (Title)`"""
        state, path = self.repo.resolve(self.doc, ref)
        if state == "submodule":
            return f"{path}  (in a submodule)"
        why = self.unreadable(ref)
        if why:
            return f"{ref.text}  {why}: run the check"
        if not path.lower().endswith(".md") or not self.repo.exists(path):
            return path
        text = self.repo.read(path)
        for (line, _, title, end), (anchor, number) in zip(checking.headings(text), checking.titles(text)):
            if ref.anchor and anchor == ref.anchor.lower() or not ref.anchor and ref.section and number == ref.section:
                return f"{path}  lines {line}-{end}  ({plain(title)})"
        return f"{path}  {len(text.splitlines())} lines"


def load(repo, conf):
    if not conf.get("map"):
        raise Stop(f"no map is set: 'map' in {checking.SETTINGS} names the document that holds it")
    return Map(repo, conf)


def where(repo, conf, queries):
    m = load(repo, conf)
    if not m.rows:
        raise Stop(m.problems()[0])
    lost = False
    for i, q in enumerate(queries):
        print(("\n" if i else "") + q)
        found, wider = m.where(q)
        for r in found:
            print(f"  topic: {r.topic}")
            for place in dict.fromkeys(m.place(ref) for ref in r.details):
                print(f"  read:  {place}")
        if wider:
            print(f"  wider, not needed for this alone: {', '.join(r.topic for r in wider)}")
        if not found:
            lost = True
            inside = m.inside(q)
            print(f"  not in the map. Overview: {m.doc}")
            print(f"  topics{' inside it' if inside else ''}: {', '.join(r.topic for r in inside or m.rows)}")
    return lost
