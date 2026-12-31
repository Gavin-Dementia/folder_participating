"""Check a git repository's .md files. Reads only, never writes.

    python doc_sort.py check [--repo DIR] [--config FILE]

Lists references to files or sections that do not exist, files that are too
long, files that CLAUDE.md / README.md do not lead to, and files without a kind.
Exit code: 0 nothing found, 1 problems listed, 2 could not run.
"""
import argparse
import collections
import os
import posixpath
import re
import subprocess
import sys
import urllib.parse

if sys.version_info < (3, 11):
    sys.exit("doc-sort needs Python 3.11 or newer")
import tomllib

KINDS = ("rules", "current", "decisions", "todo", "reference")
ENTRY = ("CLAUDE.md", "README.md")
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


Ref = collections.namedtuple("Ref", "line text path anchor section link")


def git(root, *args):
    try:
        r = subprocess.run(["git", "-C", root, *args], capture_output=True)
    except FileNotFoundError:
        raise Stop("git was not found")
    if r.returncode:
        raise Stop(r.stderr.decode("utf-8", "replace").strip())
    return r.stdout.decode("utf-8", "surrogateescape")


# --- settings ---------------------------------------------------------------

def load_settings(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            conf = tomllib.loads(f.read())
    except OSError as e:
        raise Stop(f"cannot read {path}: {e.strerror}")
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        raise Stop(f"{path} is not valid TOML: {e}")
    lists = KINDS + ("ignore", "allow_missing")
    for key, value in conf.items():
        if key == "max_lines":
            if type(value) is not int or value < 1:
                raise Stop(f"{path}: max_lines must be a whole number above 0")
        elif key not in lists:
            raise Stop(f"{path}: unknown key '{key}' (known: {', '.join(lists)}, max_lines)")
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
            yield Ref(n, m[1], path, anchor, s and s[1], False)
        plain = TICK.sub(lambda m: " " * len(m[0]), line)
        for m in [*LINK.finditer(plain), *LINK_DEF.finditer(plain)]:
            target = next(g for g in m.groups() if g is not None)
            if own_url:
                target = own_url.sub("/", target)
            if re.match(r"[A-Za-z][A-Za-z0-9+.\-]*:|//", target) or not target:
                continue
            path, anchor = split_target(urllib.parse.unquote(target))
            s = SECTION.match(line, m.end())
            yield Ref(n, target, path, anchor, s and s[1], True)


def sections(text):
    """(anchors a link can use, section numbers) of a document."""
    anchors, numbers, seen = set(), set(), collections.Counter()
    for _, line in prose(text):
        anchors.update(re.findall(r"<[^>]+\b(?:id|name)=[\"']([^\"']+)", line))
        m = HEADING.match(line)
        if not m:
            continue
        title = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", m[1])
        slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
        anchors.add(f"{slug}-{seen[slug]}" if seen[slug] else slug)
        seen[slug] += 1
        number = re.match(r"§?\s*(\d+(?:\.\d+)*)(?=[.):\s]|$)", title)
        if number:
            numbers.add(number[1])
    return anchors, numbers


# --- the check --------------------------------------------------------------

class Repo:
    def __init__(self, start):
        self.root = git(start, "rev-parse", "--show-toplevel").strip()
        # tracked files plus new ones git does not ignore
        listed = git(self.root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
        self.files = sorted({f for f in listed.split("\0") if f and self.exists(f)})
        self.submodules = self.find_submodules()
        # links to this repository's own GitHub pages are links to its files
        config = subprocess.run(["git", "-C", self.root, "config", "--get", "remote.origin.url"],
                                capture_output=True, text=True).stdout.strip()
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

    def isdir(self, path):
        return os.path.isdir(os.path.join(self.root, path))

    def read(self, path):
        with open(os.path.join(self.root, path), encoding="utf-8-sig", errors="replace") as f:
            return f.read()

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


def check(repo, conf, conf_name):
    kind_of = conf.get("kind_of", {})
    allowed = {posixpath.normpath(p) for p in conf.get("allow_missing", [])}
    max_lines = conf.get("max_lines", 300)
    every = [f for f in repo.files if f.lower().endswith(".md")]
    seen = [f for f in every if kind(f, kind_of) != "ignore"]
    docs = [f for f in seen if f.isascii()]
    texts = {f: repo.read(f) for f in docs}
    outline = {}

    missing, leads_to = [], collections.defaultdict(set)
    in_decisions = unread_refs = unknown_sections = in_submodules = 0
    refs = {f: [(r, *repo.resolve(f, r)) for r in references(t, repo.own_url)] for f, t in texts.items()}
    # A bare `name.ext` is a submodule's file if some document gives its full path
    # there. Looking inside would give another answer once it is downloaded.
    sub_names = {posixpath.basename(p) for rs in refs.values() for _, state, p in rs if state == "submodule"}

    for doc in docs:
        found = {}
        for ref, state, path in refs[doc]:
            if state == "submodule" or state == "missing" and ref.path in sub_names:
                in_submodules += path not in repo.submodules   # naming the submodule itself is fine
                continue
            if state == "unknown":
                continue
            if not ref.path.isascii():
                unread_refs += 1
                continue
            label = ref.text
            if state == "found":
                if path is None:
                    continue
                leads_to[doc].add(posixpath.normpath(posixpath.join(path, "README.md"))
                                  if repo.isdir(path) else path)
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
            elif allowed & {*parents(path), *parents(posixpath.normpath(ref.path))}:
                continue
            found.setdefault((ref.line, label), None)
        if kind(doc, kind_of) == "decisions":
            in_decisions += len(found)
        else:
            missing += [f"{doc}:{n}  {label}" for n, label in found]

    for entry, k in kind_of.items():
        if k != "ignore" and entry.isascii() and not repo.exists(entry) and not repo.in_submodule(entry):
            slash = "/" if not entry.endswith(".md") else ""
            missing.append(f"{conf_name}  {entry}{slash}")

    lengths = {f: len(t.splitlines()) for f, t in texts.items()}
    long = [f"{f}  {n} lines" for f, n in sorted(lengths.items(), key=lambda x: -x[1]) if n > max_lines]

    reached = [f for f in ENTRY if f in texts]
    for f in reached:
        reached += [t for t in sorted(leads_to[f]) if t in texts and t not in reached]
    lost = [f for f in docs if f not in reached]
    kinds = collections.Counter(kind(f, kind_of) for f in docs)

    # --- report
    aside = []
    if len(every) > len(seen):
        aside.append(f"{len(every) - len(seen)} ignored")
    if len(seen) > len(docs):
        n = len(seen) - len(docs)
        aside.append(f"{n} skipped: non-ASCII name{'s' * (n > 1)}")
    print(f"doc-sort check  {posixpath.basename(repo.root)}")
    print(f"read {len(docs)} of {len(every)} .md files" + (f" ({'; '.join(aside)})" if aside else ""))
    if kind_of:
        print("kinds: " + ", ".join(f"{k} {kinds[k]}" for k in KINDS if kinds[k]))
    else:
        print(f"no {SETTINGS}: kinds are not checked")

    notes = []
    if in_decisions:
        notes.append(f"{in_decisions} in decisions, not listed: old names are normal there")
    if unread_refs:
        notes.append(f"{unread_refs} reference{'s' * (unread_refs > 1)} to non-ASCII names not checked")
    if unknown_sections:
        notes.append(f"{unknown_sections} section number{'s' * (unknown_sections > 1)} could not be checked: "
                     "the file has no numbered headings")
    block("Missing references", missing, notes)
    block(f"Too long, over {max_lines} lines", long)
    if any(f in texts for f in ENTRY):
        block("Not in the index", lost)
    else:
        lost = []
        block("Not in the index", [], ["not checked: no CLAUDE.md or README.md at the top"])
    none = [f for f in docs if kind(f, kind_of) is None] if kind_of else []
    if kind_of:
        block("No kind", none)
    if repo.submodules:
        s = "s" * (in_submodules != 1)
        block("Submodules", [f"{p}  {url}" for p, url in repo.submodules.items()],
              [f"other projects: not read, {in_submodules} reference{s} into them not checked"])
    return bool(missing or long or lost or none)


def block(title, items, notes=()):
    print(f"\n{title} ({len(items)})")
    for i in items:
        print(f"  {i}")
    for n in notes:
        print(f"  - {n}")


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="backslashreplace")
    ap = argparse.ArgumentParser(prog="doc-sort", description="Check a repository's documents. Reads only.")
    ap.add_argument("command", choices=["check"])
    ap.add_argument("--repo", default=".", help="a folder in the repository (default: here)")
    ap.add_argument("--config", help=f"settings file (default: {SETTINGS} at the repository's top)")
    args = ap.parse_args()
    try:
        repo = Repo(args.repo)
        path = args.config or os.path.join(repo.root, SETTINGS)
        conf = load_settings(path) if args.config or os.path.exists(path) else {}
        return 1 if check(repo, conf, os.path.basename(path)) else 0
    except BrokenPipeError:   # the reader (`| head`) stopped early
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 1
    except Stop as e:
        print(f"doc-sort: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
