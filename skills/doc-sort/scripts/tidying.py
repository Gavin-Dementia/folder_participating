"""Move documents as a plan says and correct every reference to them.

The plan holds the judgement (which kind, where to); this file holds the
mechanics. Nothing changes without --apply, and nothing is ever committed.
"""
import collections
import os
import posixpath
import re
import urllib.parse

import checking
from checking import KINDS, Stop, block, git, kind, parents

# Files that people, tools or GitHub look for in one place.
FIXED = re.compile(r"(README|CLAUDE|AGENTS|GEMINI|CONTRIBUTING|LICEN[SC]E|COPYING|NOTICE|CHANGELOG|SECURITY"
                   r"|CODE_OF_CONDUCT|SUPPORT|SKILL)([-_.].*)?\.md", re.I)
FIXED_FOLDERS = (".github", ".claude", ".claude-plugin")

Entry = collections.namedtuple("Entry", "path kind to mixed")
Folder = collections.namedtuple("Folder", "path kind files others")
Edit = collections.namedtuple("Edit", "line start end new target")


# --- the plan ---------------------------------------------------------------

def load_plan(path, repo, conf):
    """(entries for one file, entries for a folder)"""
    data = checking.load_toml(path)
    files = data.get("file")
    if set(data) != {"file"} or not isinstance(files, list) or not all(isinstance(f, dict) for f in files):
        raise Stop(f"{path}: expected only [[file]] entries")
    entries, folders = [], {}
    for f in files:
        name = f.get("path")
        if isinstance(name, str) and name.endswith("/"):
            place = posixpath.normpath(name)
            if place in folders:
                raise Stop(f"{path}: '{name}' is listed twice")
            folders[place] = check_folder(name, f, repo)
            continue
        if isinstance(name, str) and repo.isdir(name):
            raise Stop(f"{path}: '{name}' is a folder, and a folder ends in /")
        if not isinstance(name, str) or name not in repo.files or not name.lower().endswith(".md"):
            raise Stop(f"{path}: '{name}' is not an .md file of this repository")
        if set(f) - {"path", "kind", "to", "mixed"}:
            raise Stop(f"{name}: unknown key '{min(set(f) - {'path', 'kind', 'to', 'mixed'})}'")
        if ("kind" in f) == ("mixed" in f):
            raise Stop(f"{name}: give either kind or mixed")
        if "kind" in f and f["kind"] not in KINDS:
            raise Stop(f"{name}: unknown kind '{f['kind']}' (known: {', '.join(KINDS)})")
        mixed = f.get("mixed", {})
        if mixed:
            check_mixed(name, mixed, repo)
        entries.append(Entry(name, f.get("kind"), f.get("to"), mixed))
    if len({e.path for e in entries}) < len(entries):
        raise Stop(f"{path}: a file is listed twice")
    check_moves([e for e in entries if e.to is not None], repo, conf)
    return entries, spread(folders, entries, repo, conf.get("kind_of", {}))


def check_folder(name, f, repo):
    place = posixpath.normpath(name)
    if place.startswith(("/", "..")) or not repo.isdir(place):
        raise Stop(f"'{name}' is not a folder of this repository")
    if set(f) != {"path", "kind"}:
        raise Stop(f"{name}: a folder entry takes only a kind. "
                   "List files that move or are mixed one by one")
    if f["kind"] not in KINDS:
        raise Stop(f"{name}: unknown kind '{f['kind']}' (known: {', '.join(KINDS)})")
    return f["kind"]


def spread(folders, entries, repo, kind_of):
    """Which files each folder entry speaks for. The closest entry wins, be it in
    the plan or in the settings; at the same place the plan does."""
    single = {e.path for e in entries}
    closest = {**kind_of, **folders}
    files, others = collections.defaultdict(list), collections.Counter()
    for f in repo.files:
        if not f.lower().endswith(".md") or not f.isascii() or kind(f, kind_of) == "ignore":
            continue
        above = [p for p in parents(f) if p in closest]
        speaks = above[0] if above and f not in single else None
        for p in above:
            if p in folders:
                if p == speaks:
                    files[p].append(f)
                else:
                    others[p] += 1
    out = []
    for p, k in folders.items():
        name = "./" if p == "." else p + "/"
        if not files[p] and not others[p]:
            raise Stop(f"'{name}' holds no .md file to check")
        out.append(Folder(name, k, files[p], others[p]))
    return out


def check_mixed(name, mixed, repo):
    titles = [h[2] for h in headings(repo.read(name))]
    if not isinstance(mixed, dict) or len(mixed) < 2 or set(mixed) - set(KINDS):
        raise Stop(f"{name}: mixed needs two kinds or more, each with its headings")
    for k, names in mixed.items():
        if not isinstance(names, list):
            raise Stop(f"{name}: mixed.{k} must be a list of headings")
        for n in names:
            if n not in titles:
                raise Stop(f"{name}: there is no heading '{n}'")


def check_moves(moves, repo, conf):
    keep = {posixpath.normpath(p) for p in conf.get("keep", [])}
    root = os.path.realpath(repo.root)
    taken = {f.lower() for f in repo.files}
    for e in moves:
        def no(why):
            raise Stop(f"cannot move {e.path} to {e.to}: {why}")
        if not isinstance(e.to, str) or not e.to.isascii() or not e.path.isascii():
            no("non-ASCII names are not moved")
        if (e.to != posixpath.normpath(e.to) or e.to.startswith(("/", "../")) or not e.to.endswith(".md")
                or re.search(r'[\\:*?"<>|\s]', e.to) or ".git" in e.to.split("/")):
            no("the new place must be a plain path from the repository's top, ending in .md")
        if FIXED.fullmatch(posixpath.basename(e.path)) or e.path.split("/")[0] in FIXED_FOLDERS:
            no("this file is looked for where it is")
        if keep & {*parents(e.path)}:
            no("the settings keep it where it is")
        if kind(e.path, conf.get("kind_of", {})) == "ignore":
            no("the settings ignore it")
        if repo.in_submodule(e.path) or repo.in_submodule(e.to):
            no("submodules are other projects")
        if e.to.lower() in taken or repo.exists(e.to):
            no("something is already there")
        taken.add(e.to.lower())
        full = os.path.join(repo.root, e.to)
        if os.path.islink(os.path.join(repo.root, e.path)):
            no("it is a symbolic link")
        if os.path.commonpath([root, os.path.realpath(full)]) != root:
            no("that is outside the repository")
        above = next(p for p in parents(posixpath.dirname(e.to)) if repo.exists(p))
        if not repo.isdir(above):
            no(f"{above} is a file")
        if repo.ignored(e.to):
            no("git ignores that place")


def pick(count, chosen, leave):
    def numbers(text):
        out = set()
        for part in text.replace(" ", "").split(","):
            m = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
            if not m or not 1 <= int(m[1]) <= int(m[2] or m[1]) <= count:
                raise Stop(f"'{part}' is not one of the moves 1 to {count}")
            out |= set(range(int(m[1]), int(m[2] or m[1]) + 1))
        return out
    if chosen and leave:
        raise Stop("use --pick or --except, not both")
    every = set(range(1, count + 1))
    if leave:
        return every - numbers(leave)
    return every if not chosen or chosen == "all" else numbers(chosen)


def headings(text):
    """(line, level, title, last line of the section)"""
    found = []
    for n, line in checking.prose(text):
        m = checking.HEADING.match(line)
        if m:
            found.append((n, len(line.lstrip()) - len(line.lstrip().lstrip("#")), m[1]))
    end = len(text.splitlines())
    return [(n, level, title, next((n2 - 1 for n2, l2, _ in found if n2 > n and l2 <= level), end))
            for n, level, title in found]


# --- finding the references -------------------------------------------------

class References:
    """What has to change in every file so that `moves` {old: new} breaks nothing."""

    def __init__(self, repo, conf, moves, kinds):
        self.repo, self.moves = repo, moves
        self.edits = {}                 # {file: [Edit]}
        self.by_hand = []               # (file, line, text): a person has to look
        self.name_only = 0              # says `a.md` alone, still right after the move
        self.left = 0                   # old paths kept in decisions
        kind_of = conf.get("kind_of", {})
        names = "|".join(sorted((re.escape(o) for o in moves), key=len, reverse=True))
        bases = "|".join(sorted({re.escape(posixpath.basename(o)) for o in moves}, key=len, reverse=True))
        stems = "|".join(re.escape(o[:-3]) for o in moves)
        end = r"(?![\w\-/]|\.\w)"
        # the path from the top, written out: `docs/a.md`, "./docs/a.md"
        self.full = re.compile(rf"(?<![\w./\\~\-])(?:\./)?({names}){end}")
        own = repo.own_url and repo.own_url.pattern.lstrip("^")
        self.url = own and re.compile(rf"(?i:{own})({names}){end}")
        # anything else that ends in the file's name, or the path without .md
        self.other = re.compile(rf"(?<![\w.\-])((?:[\w.~:%\-]*[/\\])*)({bases}){end}"
                                rf"|(?<![\w./\\~\-])({stems})(?![\w\-/.])")
        for f in repo.files:
            data = self.load(f)
            if data is None:
                continue
            md = f.lower().endswith(".md")
            hands_off = not f.isascii() or md and kind(f, kind_of) == "ignore"
            decisions = md and (kinds.get(f) or kind(f, kind_of)) == "decisions"
            self.scan(f, data, md, hands_off, decisions)

    def load(self, f):
        full = os.path.join(self.repo.root, f)
        if f in self.repo.submodules or os.path.islink(full) or not os.path.isfile(full):
            return None
        with open(full, "rb") as h:
            data = h.read()
        # surrogateescape gives back the very same bytes, whatever the encoding
        return None if b"\0" in data else data.decode("utf-8", "surrogateescape")

    def scan(self, f, text, md, hands_off, decisions):
        if not md and not self.other.search(text):
            return
        lines = text.splitlines()
        edits, done = [], collections.defaultdict(list)
        if md and not hands_off:
            for ref in checking.references(text, self.repo.own_url):
                raw = lines[ref.line - 1][ref.start:ref.end]
                known, new, target = self.change(f, ref, raw, decisions)
                if known:
                    done[ref.line].append((ref.start, ref.end))
                if new is not None and new != raw:
                    edits.append(Edit(ref.line, ref.start, ref.end, new, target))
        for n, line in enumerate(lines, 1):
            def free(m):
                return all(m.end() <= a or m.start() >= b for a, b in done[n])
            for rule in filter(None, (self.full, self.url)):
                for m in rule.finditer(line):
                    if not free(m):
                        continue
                    done[n].append(m.span())
                    if hands_off:
                        self.by_hand.append((f, n, m[0]))
                    elif decisions:
                        self.left += 1
                    else:
                        edits.append(Edit(n, *m.span(1), self.moves[m[1]], m[1]))
            for m in self.other.finditer(line):
                if not free(m) or "://" in line[:m.start(2)].rsplit(" ", 1)[-1]:
                    continue
                if decisions:
                    self.left += 1
                elif m[1] or m[3] or self.wrapped(m[2], lines[n - 2] if n > 1 else "") or self.renamed(m[2]):
                    self.by_hand.append((f, n, m[0]))
                else:
                    self.name_only += 1
        if edits:
            self.edits[f] = sorted(edits)

    def renamed(self, base):
        return any(posixpath.basename(o) == base != posixpath.basename(n) for o, n in self.moves.items())

    def wrapped(self, base, before):
        """`docs/` at the end of one line, `a.md` at the start of the next."""
        return any(posixpath.basename(o) == base and "/" in o
                   and before.rstrip().endswith(posixpath.dirname(o) + "/") for o in self.moves)

    def change(self, doc, ref, raw, decisions):
        """(settled here, new text or None, moved file) for one Markdown reference."""
        state, target = self.repo.resolve(doc, ref)
        if not ref.path or target is None:
            if ref.link and ref.path and doc in self.moves:   # leads out of the repository
                self.by_hand.append((doc, ref.line, raw))
                return True, None, None
            return bool(ref.link), None, None
        here, there = posixpath.dirname(doc), posixpath.dirname(self.moves.get(doc, doc))
        new_target = self.moves.get(target, target)
        cut = len(raw) - len(re.search(r"(?::\d+(?:-\d+)?)?(?:#.*)?$", raw)[0])
        path, tail = raw[:cut], raw[cut:]

        def relative():
            new = posixpath.relpath(new_target, there or ".")
            new = urllib.parse.quote(new) if "%" in path else new
            return ("./" if path.startswith("./") and not new.startswith("../") else "") + new + (
                "/" if path.endswith("/") else "")

        if ref.link:
            own = self.repo.own_url and self.repo.own_url.match(raw)
            if own or path.startswith("/"):
                head = own[0] if own else "/"
                return True, head + new_target + tail if new_target != target else None, target
            if new_target == target and here == there:
                return True, None, None
            return True, relative() + tail, target
        plain = posixpath.normpath(ref.path)
        moved = new_target != target
        if "/" not in path and "/" in target + new_target:    # a bare name keeps naming the file
            old, new = posixpath.basename(target), posixpath.basename(new_target)
            if state == "missing" or old == new:
                self.name_only += moved
                return True, None, None
            if decisions:
                self.left += 1
                return True, None, None
            return True, new + tail, target
        if plain == target:                                   # from the top
            if decisions:
                self.left += moved
                return True, None, None
            new = ("./" if path.startswith("./") else "") + new_target
            return True, new + tail if moved else None, target
        if posixpath.normpath(posixpath.join(here, ref.path)) == target and state != "missing":
            if decisions:
                self.left += moved
                return True, None, None
            return True, relative() + tail if moved or here != there else None, target
        return not moved, None, None


def rewrite(text, edits):
    lines = text.splitlines(keepends=True)
    for e in sorted(edits, reverse=True):
        line = lines[e.line - 1]
        lines[e.line - 1] = line[:e.start] + e.new + line[e.end:]
    return "".join(lines)


# --- the command ------------------------------------------------------------

def folder_line(d):
    n = len(d.files)
    more = f", {d.others} other{'s have' if d.others > 1 else ' has'} a closer entry" if d.others else ""
    return f"{d.path}  {d.kind}  ({n} file{'s' * (n != 1)}{more})"


def tidy(repo, conf, conf_path, args):
    entries, folders = load_plan(args.plan, repo, conf)
    listed = [e for e in entries if e.to is not None]
    if args.apply and not (args.pick or args.leave):
        raise Stop("--apply needs --pick or --except: say which moves were agreed to")
    if not listed and (args.pick or args.leave):
        raise Stop("the plan has no moves")
    chosen = pick(len(listed), args.pick, args.leave)
    moves = {e.path: e.to for i, e in enumerate(listed, 1) if i in chosen}
    kinds = {f: d.kind for d in folders for f in d.files}
    kinds.update((e.path, e.kind) for e in entries if e.kind)
    if args.apply:
        if git(repo.root, "status", "--porcelain", "--ignore-submodules=all").strip():
            raise Stop("there are changes that are not committed. Commit or stash them first, "
                       "so that this can be undone as a whole")
    refs = References(repo, conf, moves, kinds) if moves else None

    print(f"doc-sort tidy  {posixpath.basename(repo.root)}" + ("" if args.apply else "  (preview, nothing changed)"))
    count = collections.Counter(e.target for es in refs.edits.values() for e in es) if refs else {}
    block("Move", [f"{i}. {e.path}  {e.kind or 'mixed'}  ->  {e.to}  "
                   + (f"{count[e.path]} reference{'s' * (count[e.path] != 1)} to it" if i in chosen else "not picked")
                   for i, e in enumerate(listed, 1)])
    stay = [e for e in entries if e.to is None]
    block("Stay", [folder_line(d) for d in folders] + [f"{e.path}  {e.kind or 'mixed'}" for e in stay],
          count=len(stay) + sum(len(d.files) for d in folders))
    if any(e.mixed for e in entries):
        print("\nMixed, worth splitting by hand")
        for e in (e for e in entries if e.mixed):
            sections = {h[2]: h for h in headings(repo.read(e.path))}
            print(f"  {e.path}")
            for k, names in e.mixed.items():
                for n in names:
                    print(f"    {k}: {n}  (lines {sections[n][0]}-{sections[n][3]})")
    planned = {e.path for e in entries}.union(*(d.files for d in folders))
    absent = [f for f in repo.files if f.lower().endswith(".md") and f not in planned
              and not kind(f, conf.get("kind_of", {}))]
    block("Neither in the plan nor in the settings", [f for f in absent if f.isascii()],
          [f"{n} skipped: non-ASCII name{'s' * (n > 1)}"] if (n := sum(not f.isascii() for f in absent)) else [])
    if refs:
        total = sum(map(len, refs.edits.values()))
        print(f"\nReferences: {total} to change in {len(refs.edits)} files")
        if refs.name_only:
            print(f"  - {refs.name_only} give only the file's name and stay right")
        if refs.left:
            print(f"  - {refs.left} old paths stay as they are in decisions")
        if args.edits:
            for f, es in refs.edits.items():
                lines = refs.load(f).splitlines()
                for e in es:
                    print(f"  {f}:{e.line}  {lines[e.line - 1][e.start:e.end]}  ->  {e.new}")
        if refs.by_hand:
            block("Look at these by hand, they are not changed", [f"{f}:{n}  {t}" for f, n, t in refs.by_hand])
    if not args.apply or not moves:
        return False
    return apply(repo, conf, conf_path, moves, kinds, refs)


def apply(repo, conf, conf_path, moves, kinds, refs):
    undo = f'git -C "{repo.root}" restore --source=HEAD --staged --worktree .'

    def look(r, c, renamed):
        # the plan's kinds count too, so that old paths left in decisions are not news
        kind_of = dict(c.get("kind_of", {}))
        for f, k in kinds.items():
            kind_of[renamed.get(f, f)] = k
        return checking.analyse(r, {**c, "kind_of": kind_of}, checking.SETTINGS)

    before = look(repo, conf, {})
    texts = {f: rewrite(refs.load(f), es) for f, es in refs.edits.items()}
    try:
        for old, new in moves.items():
            os.makedirs(os.path.dirname(os.path.join(repo.root, new)), exist_ok=True)
            git(repo.root, "mv", "--", old, new)
            for folder in list(parents(posixpath.dirname(old)))[:-1]:   # as git does on a fresh checkout
                if os.listdir(os.path.join(repo.root, folder)):
                    break
                os.rmdir(os.path.join(repo.root, folder))
        for f, text in texts.items():
            with open(os.path.join(repo.root, moves.get(f, f)), "wb") as h:
                h.write(text.encode("utf-8", "surrogateescape"))
        again = checking.Repo(repo.root)
        after = look(again, checking.load_settings(conf_path) if os.path.exists(conf_path) else {}, moves)
    except (OSError, Stop) as e:
        raise Stop(f"stopped halfway: {e}\nTo go back: {undo}")

    known = collections.Counter((moves.get(d, d), n) for d, n, _ in before.missing)
    new = []
    for d, n, text in after.missing:
        if known[d, n]:
            known[d, n] -= 1
        else:
            new.append(checking.where(d, n, text))
    lost = sorted(set(after.lost or []) - {moves.get(f, f) for f in before.lost or []})
    print(f"\nDone: {len(moves)} moved, {len(texts)} files edited. Nothing is committed.")
    block("New problems", [f"missing reference: {m}" for m in new] + [f"not in the index: {f}" for f in lost])
    print(f"\nTo go back: {undo}")
    return bool(new or lost)
