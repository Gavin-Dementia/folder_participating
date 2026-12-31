"""Try doc-sort on a fresh clone of a real repository: check, preview, move one
file, undo. Nothing is pushed.

    python tests/trial.py https://github.com/Gavin-Dementia/pety docs/setup.md docs/guides/setup.md
"""
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "skills/doc-sort/scripts/doc_sort.py"


def main(url, old, new):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp) / "repo"
        # CRLF in the working copy, as Git for Windows sets it up
        subprocess.run(["git", "clone", "-q", "--depth", "1", "-c", "core.autocrlf=true", url, str(root)], check=True)

        def git(*args):
            return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True,
                                  text=True, encoding="utf-8").stdout

        def tool(expected, *args):
            r = subprocess.run([sys.executable, str(SCRIPT), *args, "--repo", str(root)],
                               capture_output=True, text=True, encoding="utf-8")
            print(f"--- {' '.join(args)}\n{r.stdout}{r.stderr}", flush=True)
            assert r.returncode in expected, f"exit code {r.returncode}"
            return r.stdout

        def snapshot():
            return {str(p.relative_to(root)): hashlib.sha1(p.read_bytes()).hexdigest() for p in root.rglob("*")
                    if p.is_file() and p.relative_to(root).parts[0] != ".git"}

        def endings():
            """{path: line endings in the working copy}"""
            out = {}
            for line in git("ls-files", "--eol").splitlines():
                info, path = line.split("\t")
                out[path] = info.split()[1]
            return out

        plan = Path(tmp) / "plan.toml"
        plan.write_text(f'[[file]]\npath = "{old}"\nkind = "current"\nto = "{new}"\n', encoding="utf-8")
        files, eol = snapshot(), endings()
        assert eol[old] == "w/crlf", eol[old]

        tool((0, 1), "check")
        tool((0,), "tidy", "--plan", str(plan))
        assert snapshot() == files and not git("status", "--porcelain"), "the preview changed something"

        tool((0, 1), "tidy", "--plan", str(plan), "--pick", "all", "--apply")
        assert (root / new).exists() and not (root / old).exists()
        assert endings() == {new if p == old else p: e for p, e in eol.items()}, "line endings changed"
        left = subprocess.run(["git", "-C", str(root), "grep", "-nF", old], capture_output=True, text=True).stdout
        assert not left, f"old path left:\n{left}"
        print(git("diff", "HEAD", "-M", "--stat"))

        git("restore", "--source=HEAD", "--staged", "--worktree", ".")
        assert snapshot() == files, "undo did not bring back the same files"
        assert not git("status", "--porcelain")
        print("trial passed")


if __name__ == "__main__":
    main(*sys.argv[1:])
