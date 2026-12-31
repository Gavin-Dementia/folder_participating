"""Check and tidy a git repository's .md files.

    python doc_sort.py check [--repo DIR] [--config FILE] [--possible] [--unlisted]
    python doc_sort.py where PATH_OR_TOPIC ... [--repo DIR] [--config FILE]
    python doc_sort.py tidy --plan FILE [--pick all|1,3-5] [--except 2] [--edits] [--apply]

check and where read only. tidy shows what a plan would do; only --apply changes files,
and it never commits.
Exit code: 0 fine, 1 problems listed or not found, 2 could not run.
"""
import sys

if sys.version_info < (3, 11):
    sys.exit("doc-sort needs Python 3.11 or newer")
sys.dont_write_bytecode = True
import argparse
import os

import checking
import mapping
import tidying


def main():
    for stream in (sys.stdout, sys.stderr):
        # Windows would use its own code page in a pipe, and the reader expects UTF-8
        stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    ap = argparse.ArgumentParser(prog="doc-sort", description="Check and tidy a repository's documents.")
    sub = ap.add_subparsers(dest="command", required=True)
    for name, text in (("check", "list problems; reads only"),
                       ("where", "say what to read before changing a path, by the map; reads only"),
                       ("tidy", "show what a plan would move; changes files only with --apply")):
        p = sub.add_parser(name, help=text, description=text)
        p.add_argument("--repo", default=".", help="a folder in the repository (default: here)")
        p.add_argument("--config", help=f"settings file (default: {checking.SETTINGS} at the repository's top)")
        if name == "check":
            p.add_argument("--possible", action="store_true",
                           help="also list the names without a folder that match no file")
            p.add_argument("--unlisted", action="store_true", help="also list the files that no row of the map covers")
        if name == "where":
            p.add_argument("what", nargs="+", help="a path from the repository's top, or a topic")
    p.add_argument("--plan", required=True, help="the plan, a TOML file (see the skill)")
    p.add_argument("--pick", help="numbers of the moves to take: all, or like 1,3-5")
    p.add_argument("--except", dest="leave", help="all moves but these numbers")
    p.add_argument("--edits", action="store_true", help="print every reference that changes")
    p.add_argument("--apply", action="store_true", help="really move and edit (needs --pick or --except)")
    args = ap.parse_args()
    try:
        repo = checking.Repo(args.repo)
        path = args.config or os.path.join(repo.root, checking.SETTINGS)
        conf = checking.load_settings(path) if args.config or os.path.exists(path) else {}
        if args.command == "check":
            the_map = mapping.load(repo, conf) if conf.get("map") or args.unlisted else None
            return 1 if checking.check(repo, conf, os.path.basename(path), the_map, args.unlisted, args.possible) else 0
        if args.command == "where":
            return 1 if mapping.where(repo, conf, args.what) else 0
        return 1 if tidying.tidy(repo, conf, path, args) else 0
    except BrokenPipeError:   # the reader (`| head`) stopped early
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 1
    except checking.Stop as e:
        print(f"doc-sort: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
