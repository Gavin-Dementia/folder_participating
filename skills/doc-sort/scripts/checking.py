"""Read a repository's .md files and find what is wrong with them. Reads only."""
import collections
import os
import posixpath
import re
import subprocess
import urllib.parse
import tomllib

from places import Place

KINDS = ("rules", "current", "decisions", "todo", "reference")
ENTRY = ("CLAUDE.md", "README.md")
NEEDS_NO_INDEX = ("changelog.md", "skill.md")      # people and tools find these by name
SETTINGS = ".doc-sort.toml"
# A bare `name.ext` counts as a file reference only for these: `CMakeCache.txt`
# or `settings.json` are more often a machine's own files than the repository's.
BARE = tuple(".md .py .c .h .cc .cpp .hpp .cs .rs .go .js .ts .jsx .tsx .java .sh .ps1 .bat "
             ".glsl .vert .frag .comp .geom .rgen .rmiss .rchit .hlsl .usf .html .css".split())

TICK = re.compile(r"`([^`\n]+)`")
LINK = re.compile(r"\]\(\s*(?:<([^>]*)>|([^)\s]+))(?:\s+[\"'][^)]*)?\s*\)")
LINK_DEF = re.compile(r"^ {0,3}\[[^\]]+\]:\s*<?([^\s>]+)")
SECTION = re.compile(r"\s*§\s*(\d+(?:\.\d+)*)")
HEADING = re.compile(r"^ {0,3}#{1,6}\s+(.*?)\s*#*\s*$")


class Stop(Exception):
    pass


Ref = collections.namedtuple("Ref", "line text path anchor section link start end")


def git(root, *args):
    try:
        r = subprocess.run(["git", "-C", root, *args], capture_output=True)
    except FileNotFoundError:
        raise Stop("git was not found")
    if r.returncode:
        raise Stop(r.stderr.decode("utf-8", "replace").strip())
    return r.stdout.decode("utf-8", "surrogateescape")


# --- settings ---------------------------------------------------------------

def load_toml(path):
    """Never guesses an encoding: a wrong guess could name the wrong file."""
    try:
        with open(path, "rb") as f:
            data = f.read()
        return tomllib.loads(data.decode("utf-8-sig").replace("\r\n", "\n"))
    except OSError as e:
        raise Stop(f"cannot read {path}: {e.strerror}")
    except UnicodeDecodeError as e:
        line = e.object[:e.start].count(b"\n") + 1
        raise Stop(f"{path} is not UTF-8 (line {line}). Save it again as UTF-8")
    except tomllib.TOMLDecodeError as e:
        raise Stop(f"{path} is not valid TOML: {e}")


def load_settings(path):
    conf = load_toml(path)
    lists = KINDS + ("ignore", "keep", "allow_missing", "many_topics")
    for key, value in conf.items():
        if key == "max_lines":
            if type(value) is not int or value < 1:
                raise Stop(f"{path}: max_lines must be a whole number above 0")
        elif key == "map":
            if not isinstance(value, str) or not value:
                raise Stop(f"{path}: map must be the path of one document")
        elif key not in lists:
            raise Stop(f"{path}: unknown key '{key}' (known: {', '.join(lists)}, max_lines, map)")
        elif not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
            raise Stop(f"{path}: {key} must be a list of paths")
    kind_of = {}
    for key in KINDS + ("ignore",):
        for entry in conf.get(key, []):
            p = posixpath.normpath(entry)
            if kind_of.setdefault(p, key) != key:
                raise Stop(f"{path}: '{entry}' is in both {kind_of[p]} and {key}")
    conf["kind_of"] = kind_of
    return conf


def parents(path):
    """The path itself, then each folder above it: most specific first."""
    path = path.strip("/")
    while path:
        yield path
        path = posixpath.dirname(path)
    yield "."


def kind(path, kind_of):
    return next((kind_of[p] for p in parents(path) if p in kind_of), None)


# --- reading one document ---------------------------------------------------

def prose(text):
    """(line number, line) for every line outside ``` and ~~~ blocks."""
    fence = None
    for n, line in enumerate(text.splitlines(), 1):
        m = re.match(r"\s*(?:>\s*)*(?:[-*+]\s+|\d+\.\s+)?(`{3,}|~{3,})(.*)", line)
        if fence:
            if m and m[1][0] == fence[0] and len(m[1]) >= len(fence) and not m[2].strip():
                fence = None
        elif m and "`" not in m[2]:
            fence = m[1]
        else:
            yield n, line


def split_target(target):
    path, _, anchor = target.partition("#")
    return re.sub(r":\d+(?:-\d+)?$", "", path), anchor


def references(text, own_url=None):
    for n, line in prose(text):
        for m in TICK.finditer(line):
            path, anchor = split_target(m[1])
            if (not path or re.search(r"[\s*<>{}()\[\]$|\"'=,;\\]|NNN|\.\.\.|…|://|::", path)
                    or path[0] in "/~-@" or re.match(r"[A-Za-z]:", path)):
                continue
            # "`a.md` §3", and "[`a.md`](a.md) §3" is left to the link below
            s = SECTION.match(line, m.end())
            yield Ref(n, m[1], path, anchor, s and s[1], False, *m.span(1))
        plain = TICK.sub(lambda m: " " * len(m[0]), line)
        for m in [*LINK.finditer(plain), *LINK_DEF.finditer(plain)]:
            group = next(i for i, g in enumerate(m.groups(), 1) if g is not None)
            target = m[group]
            if own_url:
                target = own_url.sub("/", target)
            if re.match(r"[A-Za-z][A-Za-z0-9+.\-]*:|//", target) or not target:
                continue
            path, anchor = split_target(urllib.parse.unquote(target))
            s = SECTION.match(line, m.end())
            yield Ref(n, target, path, anchor, s and s[1], True, *m.span(group))


def headings(text):
    """(line, level, title, last line of the section)"""
    found = []
    for n, line in prose(text):
        m = HEADING.match(line)
        if m:
            found.append((n, len(line.lstrip()) - len(line.lstrip().lstrip("#")), m[1]))
    end = len(text.splitlines())
    return [(n, level, title, next((n2 - 1 for n2, l2, _ in found if n2 > n and l2 <= level), end))
            for n, level, title in found]


def titles(text):
    """(anchor, section number or None) of each heading, in order."""
    out, seen = [], collections.Counter()
    for _, _, raw, _ in headings(text):
        title = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", raw)
        slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
        number = re.match(r"§?\s*(\d+(?:\.\d+)*)(?=[.):\s]|$)", title)
        out.append((f"{slug}-{seen[slug]}" if seen[slug] else slug, number and number[1]))
        seen[slug] += 1
    return out


def sections(text):
    """(anchors a link can use, section numbers) of a document."""
    known = titles(text)
    anchors, numbers = {a for a, _ in known}, {n for _, n in known if n}
    for _, line in prose(text):
        anchors.update(re.findall(r"<[^>]+\b(?:id|name)=[\"']([^\"']+)", line))
    return anchors, numbers


# --- the check --------------------------------------------------------------

Result = collections.namedtuple("Result", "every seen docs missing possible local long lost none kinds max_lines "
                                "in_decisions unread_refs unknown_sections in_submodules")


class Repo:
    def __init__(self, start):
        self.root = git(start, "rev-parse", "--show-toplevel").strip()
        # tracked files plus new ones git does not ignore
        listed = git(self.root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
        self.files = sorted({f for f in listed.split("\0") if f and self.exists(f)})
        self.submodules = self.find_submodules()
        # links to this repository's own GitHub pages are links to its files
        config = subprocess.run(["git", "-C", self.root, "config", "--get", "remote.origin.url"],
                                capture_output=True, encoding="utf-8", errors="replace").stdout.strip()
        name = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?/?$", config)
        self.own_url = name and re.compile(
            rf"^https://github\.com/{re.escape(name[1])}/(?:blob|tree)/(?:main|master|HEAD)/", re.I)
        self.by_name = collections.defaultdict(list)
        for f in self.files:
            self.by_name[posixpath.basename(f)].append(f)

    def find_submodules(self):
        """{path: address} of the other projects this one contains."""
        staged = git(self.root, "ls-files", "-z", "--stage").split("\0")
        paths = [s.split("\t", 1)[1] for s in staged if s.startswith("160000 ")]
        if not paths:
            return {}
        conf = collections.defaultdict(dict)
        if self.exists(".gitmodules"):
            for item in git(self.root, "config", "-z", "-f", os.path.join(self.root, ".gitmodules"),
                            "--list").split("\0"):
                key, _, value = item.partition("\n")
                name, _, field = key.rpartition(".")
                conf[name][field] = value
        urls = {c.get("path"): c.get("url") for c in conf.values()}
        # an address can hold a user name and password: leave them out
        return {p: re.sub(r"//[^/@]*@", "//", urls.get(p) or "(no address in .gitmodules)") for p in paths}

    def in_submodule(self, path):
        return any(p in self.submodules for p in parents(path))

    def exists(self, path):
        return os.path.exists(os.path.join(self.root, path))

    def ignored(self, path):
        return subprocess.run(["git", "-C", self.root, "check-ignore", "-q", "--", path]).returncode == 0

    def isdir(self, path):
        return os.path.isdir(os.path.join(self.root, path))

    def read(self, path):
        with open(os.path.join(self.root, path), encoding="utf-8-sig", errors="replace") as f:
            return f.read()

    def raw(self, path):
        """Any text file, or None. surrogateescape gives back the very same bytes,
        whatever the encoding."""
        full = os.path.join(self.root, path)
        if path in self.submodules or os.path.islink(full) or not os.path.isfile(full):
            return None
        with open(full, "rb") as f:
            data = f.read()
        return None if b"\0" in data else data.decode("utf-8", "surrogateescape")

    def resolve(self, doc, ref):
        """(state, path): state is 'found', 'missing', 'submodule' (another
        project's, downloaded or not) or 'unknown' (not clearly a path in this
        repository, so nothing is claimed about it)."""
        if not ref.path:
            return ("found", doc) if ref.link else ("unknown", None)
        here = posixpath.dirname(doc)
        relative = posixpath.normpath(posixpath.join(here, ref.path))
        if ref.link:
            tries = [posixpath.normpath(ref.path.lstrip("/"))] if ref.path[0] == "/" else [relative]
        else:
            # from the top, from the document's folder, or from one in between
            # (a project inside the repository names its files from its own top)
            tries = [posixpath.normpath(ref.path), relative]
            tries += [posixpath.normpath(posixpath.join(p, ref.path)) for p in parents(here)]
        tries = [t for t in tries if t != ".." and not t.startswith("../")]
        if not tries:
            return "unknown", None
        for t in tries:
            if self.exists(t) and not self.in_submodule(t):
                return "found", t
        for t in tries:
            if self.in_submodule(t):
                return "submodule", t
        if ref.link:
            return "missing", tries[0]
        if "/" not in ref.path:
            if not ref.path.endswith(BARE) or ref.path.startswith("."):
                return "unknown", None
            same = self.by_name.get(ref.path, [])
            if same:
                return "found", same[0] if len(same) == 1 else None
            return "missing", tries[0]
        if ref.path.startswith(".git/"):
            return "unknown", None
        # `a/b`: a path if it names a document, or if folder a is really there
        first = [posixpath.normpath(posixpath.join(base, ref.path.split("/")[0])) for base in ("", here)]
        if ref.path.endswith(".md") or any(self.isdir(f) for f in first):
            return "missing", tries[0]
        return "unknown", None


def analyse(repo, conf, conf_name):
    """Everything `check` reports, as data."""
    kind_of = conf.get("kind_of", {})
    allowed = {posixpath.normpath(p) for p in conf.get("allow_missing", [])}
    max_lines = conf.get("max_lines", 300)
    every = [f for f in repo.files if f.lower().endswith(".md")]
    seen = [f for f in every if kind(f, kind_of) != "ignore"]
    docs = [f for f in seen if f.isascii()]
    texts = {f: repo.read(f) for f in docs}
    outline = {}

    # possible: `name.ext` without a folder, often a file of something else
    missing, possible, leads_to = [], [], collections.defaultdict(set)
    local, tracked = collections.defaultdict(list), set(repo.files)     # local: git ignores the document
    in_decisions = unread_refs = unknown_sections = in_submodules = 0
    refs = {f: [(r, *repo.resolve(f, r)) for r in references(t, repo.own_url)] for f, t in texts.items()}
    # A bare `name.ext` is a submodule's file if some document gives its full path
    # there. Looking inside would give another answer once it is downloaded.
    sub_names = {posixpath.basename(p) for rs in refs.values() for _, state, p in rs if state == "submodule"}

    for doc in docs:
        found = {}      # {(line, text): is it only possible?}
        for ref, state, path in refs[doc]:
            if state == "submodule" or state == "missing" and ref.path in sub_names:
                in_submodules += path not in repo.submodules   # naming the submodule itself is fine
                continue
            if state == "unknown":
                continue
            if not ref.path.isascii():
                unread_refs += 1
                continue
            label, bare = ref.text, False
            allow = path and allowed & {*parents(path), *parents(posixpath.normpath(ref.path))}
            if state == "found":
                if path is None:
                    continue
                leads_to[doc].add(posixpath.normpath(posixpath.join(path, "README.md"))
                                  if repo.isdir(path) else path)
                if path.lower().endswith(".md") and path not in tracked and not allow:
                    local[path].append(where(doc, ref.line, "").rstrip())
                if not (ref.anchor or ref.section) or not path.lower().endswith(".md"):
                    continue
                if path not in outline:
                    outline[path] = sections(texts.get(path) or repo.read(path))
                anchors, numbers = outline[path]
                bad = []
                if ref.anchor and ref.anchor.lower() not in {a.lower() for a in anchors}:
                    bad.append(ref.text)
                if ref.section and not numbers:
                    unknown_sections += 1
                elif ref.section and ref.section not in numbers:
                    bad.append(f"{ref.text} §{ref.section}")
                if not bad:
                    continue
                label = bad[0]
            elif allow:
                continue
            else:
                bare = not ref.link and "/" not in ref.path
            found[ref.line, label] = bare and found.get((ref.line, label), True)
        if kind(doc, kind_of) == "decisions":
            in_decisions += len(found)
        else:
            for (n, label), bare in found.items():
                (possible if bare else missing).append((doc, n, label))

    for entry, k in kind_of.items():
        if k != "ignore" and entry.isascii() and not repo.exists(entry) and not repo.in_submodule(entry):
            slash = "/" if not entry.endswith(".md") else ""
            missing.append((conf_name, 0, entry + slash))
    for entry in conf.get("many_topics", []):
        if not any(Place(entry).closeness(f) for f in repo.files):
            missing.append((conf_name, 0, entry))

    lengths = {f: len(t.splitlines()) for f, t in texts.items()}
    long = [f"{f}  {n} lines" for f, n in sorted(lengths.items(), key=lambda x: -x[1]) if n > max_lines]

    reached = [f for f in ENTRY if f in texts]
    for f in reached:
        reached += [t for t in sorted(leads_to[f]) if t in texts and t not in reached]
    lost = [f for f in docs if f not in reached and posixpath.basename(f).lower() not in NEEDS_NO_INDEX]

    local = {p: list(dict.fromkeys(at)) for p, at in sorted(local.items()) if repo.ignored(p)}

    return Result(every, seen, docs, missing, possible, local, long, lost if any(f in texts for f in ENTRY) else None,
                  [f for f in docs if kind(f, kind_of) is None] if any(k in KINDS for k in kind_of.values()) else [],
                  collections.Counter(kind(f, kind_of) for f in docs), max_lines,
                  in_decisions, unread_refs, unknown_sections, in_submodules)


def check(repo, conf, conf_name, map=None, unlisted=False, list_possible=False):
    r = analyse(repo, conf, conf_name)
    if map:     # what is wrong in its rows is listed there
        r = r._replace(**{key: [m for m in getattr(r, key) if m[0] != map.doc or m[1] not in map.lines]
                          for key in ("missing", "possible")})
    aside = []
    if len(r.every) > len(r.seen):
        aside.append(f"{len(r.every) - len(r.seen)} ignored")
    if len(r.seen) > len(r.docs):
        n = len(r.seen) - len(r.docs)
        aside.append(f"{n} skipped: non-ASCII name{'s' * (n > 1)}")
    print(f"doc-sort check  {posixpath.basename(repo.root)}")
    print(f"read {len(r.docs)} of {len(r.every)} .md files" + (f" ({'; '.join(aside)})" if aside else ""))
    has_kinds = any(k in KINDS for k in conf.get("kind_of", {}).values())
    if has_kinds:
        print("kinds: " + ", ".join(f"{k} {r.kinds[k]}" for k in KINDS if r.kinds[k]))
    elif "kind_of" in conf:     # the settings were read
        print(f"{conf_name} sets no kinds: they are not checked")
    else:
        print(f"no {SETTINGS}: kinds are not checked")

    notes = [f"{p} is only on this computer, git ignores it: {', '.join(at)}" for p, at in r.local.items()]
    if r.possible:
        text = f"{len(r.possible)} possible: names without a folder that match no file"
        notes.append(text + ":" + "".join(f"\n      {where(*m)}" for m in r.possible) if list_possible
                     else text + " (check --possible lists them)")
    if r.in_decisions:
        notes.append(f"{r.in_decisions} in decisions, not listed: old names are normal there")
    if r.unread_refs:
        notes.append(f"{r.unread_refs} reference{'s' * (r.unread_refs > 1)} to non-ASCII names not checked")
    if r.unknown_sections:
        notes.append(f"{r.unknown_sections} section number{'s' * (r.unknown_sections > 1)} could not be checked: "
                     "the file has no numbered headings")
    block("Missing references", [where(*m) for m in r.missing], notes)
    block(f"Too long, over {r.max_lines} lines", r.long)
    if r.lost is None:
        block("Not in the index", [], ["not checked: no CLAUDE.md or README.md at the top"])
    else:
        block("Not in the index", r.lost)
    if has_kinds:
        block("No kind", r.none)
    if repo.submodules:
        s = "s" * (r.in_submodules != 1)
        block("Submodules", [f"{p}  {url}" for p, url in repo.submodules.items()],
              [f"other projects: not read, {r.in_submodules} reference{s} into them not checked"])
    wrong = map.problems() if map else []
    if map:
        block("Map", wrong, [f"{map.doc}: {len(map.rows)} topics, {map.names_read} quoted names of its sections "
                             "found in other files", *(map.uncovered(unlisted) if map.rows else [])])
    return bool(r.missing or r.long or r.lost or r.none or wrong)


def where(doc, line, text):
    return f"{doc}:{line}  {text}" if line else f"{doc}  {text}"


def block(title, items, notes=(), count=None):
    print(f"\n{title} ({len(items) if count is None else count})")
    for i in items:
        print(f"  {i}")
    for n in notes:
        print(f"  - {n}")
