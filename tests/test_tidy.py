"""Run: python -m unittest discover tests"""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "skills/doc-sort/scripts/doc_sort.py"
MOVE = '[[file]]\npath = "docs/a.md"\nkind = "current"\nto = "docs/arch/a.md"\n'


class Tidy(unittest.TestCase):
    def setUp(self):
        for name in ("root", "out"):
            tmp = tempfile.TemporaryDirectory()
            self.addCleanup(tmp.cleanup)
            setattr(self, name, Path(tmp.name))
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.git("config", "core.autocrlf", "false")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True,
                              text=True, encoding="utf-8").stdout

    def commit(self, files):
        for name, data in files.items():
            p = self.root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data if isinstance(data, bytes) else data.encode())
        self.git("add", "-A")
        self.git("commit", "-qm", "x")

    def tidy(self, plan, *args):
        (self.out / "plan.toml").write_bytes(plan if isinstance(plan, bytes) else plan.encode())
        r = subprocess.run([sys.executable, str(SCRIPT), "tidy", "--repo", str(self.root),
                            "--plan", str(self.out / "plan.toml"), *args],
                           capture_output=True, text=True, encoding="utf-8", timeout=20)
        return r.returncode, r.stdout + r.stderr

    def snapshot(self):
        return {str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob("*")
                if p.is_file() and ".git" not in p.relative_to(self.root).parts}

    def read(self, name):
        return (self.root / name).read_bytes().decode("utf-8", "replace")

    def test_preview_changes_nothing(self):
        self.commit({"README.md": "[a](docs/a.md)", "docs/a.md": ""})
        before = self.snapshot()
        code, out = self.tidy(MOVE)
        self.assertEqual(code, 0, out)
        self.assertIn("1. docs/a.md  current  ->  docs/arch/a.md  1 reference", out)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_markdown_references(self):
        self.commit({
            "README.md": "[a](docs/a.md#top) `docs/a.md` `./docs/a.md:3` [d](/docs/a.md)\n"
                         "```\ncat docs/a.md\n```\n`python x.py docs/a.md` docs/a.md. `a.md`\n"
                         "[ref]: docs/a.md\n",
            "docs/a.md": "# Top\n[b](b.md) [r](../README.md) ![i](img/x.png) `b.md` [me](#top) [w](https://x.y/z.md)\n",
            "docs/b.md": "[a](a.md) [`a.md`](./a.md) `docs/a.md`\n", "docs/img/x.png": b"\0\1"})
        code, out = self.tidy(MOVE, "--pick", "all", "--apply")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.read("README.md"),
                         "[a](docs/arch/a.md#top) `docs/arch/a.md` `./docs/arch/a.md:3` [d](/docs/arch/a.md)\n"
                         "```\ncat docs/arch/a.md\n```\n`python x.py docs/arch/a.md` docs/arch/a.md. `a.md`\n"
                         "[ref]: docs/arch/a.md\n")
        self.assertEqual(self.read("docs/arch/a.md"),
                         "# Top\n[b](../b.md) [r](../../README.md) ![i](../img/x.png) `b.md` [me](#top) "
                         "[w](https://x.y/z.md)\n")
        self.assertEqual(self.read("docs/b.md"), "[a](arch/a.md) [`a.md`](./arch/a.md) `docs/arch/a.md`\n")
        self.assertFalse((self.root / "docs/a.md").exists())

    def test_source_comments_keep_crlf_and_other_bytes(self):
        big5 = "// 說明）".encode("cp950")
        self.commit({"docs/a.md": "",
                     "src/x.cpp": big5 + b" docs/a.md \xa75\r\nint docs_a; // xdocs/a.md docs/a.mdx docs/a.md.bak\r\n",
                     "bin/x.dat": b"\0docs/a.md"})
        code, out = self.tidy(MOVE, "--pick", "all", "--apply")
        self.assertEqual((self.root / "src/x.cpp").read_bytes(),
                         big5 + b" docs/arch/a.md \xa75\r\nint docs_a; // xdocs/a.md docs/a.mdx docs/a.md.bak\r\n")
        self.assertEqual((self.root / "bin/x.dat").read_bytes(), b"\0docs/a.md")

    def test_unclear_references_are_listed_not_changed(self):
        text = "// ../docs/a.md\n// docs\\a.md\n// see docs/\n// a.md\n// a.md\n// docs/a §3\n// https://o.x/docs/a.md\n"
        self.commit({"docs/a.md": "", "src/x.c": text})
        code, out = self.tidy(MOVE, "--pick", "all", "--apply")
        self.assertEqual(self.read("src/x.c"), text)
        hand = out[out.index("by hand"):]
        self.assertEqual(re.findall(r"src/x\.c:(\d)", hand), ["1", "2", "4", "6"], out)
        self.assertIn("1 give only the file's name", out)

    def test_bare_name_is_listed_when_the_name_changes(self):
        self.commit({"docs/a.md": "", "x.c": "// a.md"})
        code, out = self.tidy(MOVE.replace("arch/a.md", "arch/b.md"))
        self.assertIn("x.c:1  a.md", out)

    def test_bare_name_in_markdown_follows_a_new_name(self):
        self.commit({"docs/a.md": "", "docs/c.md": "`a.md` [a](a.md)"})
        self.tidy(MOVE.replace("arch/a.md", "arch/b.md"), "--pick", "all", "--apply")
        self.assertEqual(self.read("docs/c.md"), "`b.md` [a](arch/b.md)")

    def test_decisions_change_links_only(self):
        self.commit({".doc-sort.toml": 'decisions = ["adr/"]\ncurrent = ["README.md", "docs/a.md"]\n',
                     "README.md": "`docs/a.md` [1](adr/1.md)", "docs/a.md": "",
                     "adr/1.md": "[a](../docs/a.md) `docs/a.md` docs/a.md"})
        code, out = self.tidy(MOVE, "--pick", "all", "--apply")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.read("adr/1.md"), "[a](../docs/arch/a.md) `docs/a.md` docs/a.md")
        self.assertIn("2 old paths stay", out)
        self.assertIn('"docs/arch/a.md"', self.read(".doc-sort.toml"))

    def test_undo_brings_everything_back(self):
        self.commit({"README.md": "[a](docs/a.md)\r\n", "docs/a.md": "[r](../README.md)\r\n", "x.py": "# docs/a.md"})
        before = self.snapshot()
        code, out = self.tidy(MOVE, "--pick", "all", "--apply")
        self.assertNotEqual(self.snapshot(), before)
        undo = re.search(r"To go back: git -C \"(.+)\" (.+)", out)
        subprocess.run(["git", "-C", undo[1], *undo[2].split()], check=True)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_plan_that_is_not_utf8(self):
        self.commit({"README.md": "", "docs/a.md": "", "docs/b.md": "# B\n\n## Phase 24 \u2014 RT\n\n## Open\n"})
        plan = MOVE + ('[[file]]\npath = "docs/b.md"\n'
                       'mixed = { decisions = ["Phase 24 \u2014 RT"], todo = ["Open"] }\n')
        before = self.snapshot()
        for encoding in ("cp950", "utf-16"):
            code, out = self.tidy(plan.encode(encoding), "--pick", "all", "--apply")
            self.assertEqual(code, 2, out)
            self.assertIn("plan.toml is not UTF-8 (line", out)
            self.assertNotIn("TOML:", out)
            self.assertEqual(self.snapshot(), before)
        code, out = self.tidy(plan.encode("utf-8-sig"))
        self.assertEqual(code, 0, out)
        self.assertIn("Phase 24 \u2014 RT", out)

    def test_apply_refuses(self):
        self.commit({"README.md": "", "docs/a.md": ""})
        code, out = self.tidy(MOVE, "--apply")
        self.assertEqual(code, 2)
        self.assertIn("needs --pick", out)
        (self.root / "new.txt").write_text("x")
        code, out = self.tidy(MOVE, "--pick", "all", "--apply")
        self.assertEqual(code, 2)
        self.assertIn("not committed", out)
        self.assertTrue((self.root / "docs/a.md").exists())

    def test_places_that_are_refused(self):
        self.commit({"README.md": "", "docs/a.md": "", "docs/b.md": "", "docs/目的.md": "", "books/x.md": "",
                     "docs/keep.md": "", ".gitignore": "out/", "file": "",
                     ".doc-sort.toml": 'keep = ["docs/keep.md"]\nignore = ["books/"]\n'})
        for src, dst, why in [("docs/a.md", "docs/b.md", "already there"), ("docs/a.md", "../a.md", "plain path"),
                              ("docs/a.md", "docs/B.md", "already there"), ("docs/a.md", "/tmp/a.md", "plain path"),
                              ("docs/a.md", ".git/a.md", "plain path"), ("docs/a.md", "out/a.md", "git ignores"),
                              ("docs/a.md", "file/a.md", "is a file"), ("README.md", "docs/r.md", "looked for"),
                              ("docs/目的.md", "docs/p.md", "non-ASCII"), ("docs/a.md", "docs/目.md", "non-ASCII"),
                              ("docs/keep.md", "k.md", "settings keep"), ("books/x.md", "x.md", "ignore it"),
                              ("gone.md", "x.md", "not an .md file")]:
            code, out = self.tidy(f'[[file]]\npath = "{src}"\nkind = "todo"\nto = "{dst}"\n')
            self.assertEqual(code, 2, (src, dst, out))
            self.assertIn(why, out)

    def test_pick_and_except(self):
        self.commit({f"{n}.md": "" for n in "abcd"})
        plan = "".join(f'[[file]]\npath = "{n}.md"\nkind = "todo"\nto = "todo/{n}.md"\n' for n in "abcd")
        self.assertEqual(self.tidy(plan, "--pick", "9")[0], 2)
        self.tidy(plan, "--except", "2,4", "--apply")
        self.assertEqual(sorted(p.name for p in (self.root / "todo").iterdir()), ["a.md", "c.md"])
        self.assertTrue((self.root / "b.md").exists())

    def test_two_files_swap_folders(self):
        self.commit({"p/a.md": "[b](../q/b.md)", "q/b.md": "[a](../p/a.md) `p/a.md` `q/b.md`"})
        self.tidy('[[file]]\npath = "p/a.md"\nkind = "todo"\nto = "q/a.md"\n'
                  '[[file]]\npath = "q/b.md"\nkind = "todo"\nto = "p/b.md"\n', "--pick", "all", "--apply")
        self.assertEqual(self.read("q/a.md"), "[b](../p/b.md)")
        self.assertEqual(self.read("p/b.md"), "[a](../q/a.md) `q/a.md` `p/b.md`")

    def test_non_ascii_files_and_submodules_are_left_alone(self):
        self.commit({"README.md": "", "docs/a.md": "[p](目的.md) [s](../sub/x.md)", "docs/目的.md": "[a](a.md) docs/a.md"})
        self.git("update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},sub")
        self.git("commit", "-qm", "s")
        (self.root / "sub").mkdir()
        (self.root / "sub/x.md").write_text("docs/a.md")
        code, out = self.tidy(MOVE, "--pick", "all", "--apply")
        self.assertIn("Done: 1 moved", out)
        self.assertEqual(self.read("docs/目的.md"), "[a](a.md) docs/a.md")
        self.assertIn(":1  docs/a.md", out[out.index("by hand"):])
        self.assertEqual(self.read("sub/x.md"), "docs/a.md")
        self.assertEqual(self.read("docs/arch/a.md"), "[p](../目的.md) [s](../../sub/x.md)")
        self.assertEqual(self.tidy(MOVE.replace("docs/a.md", "docs/arch/a.md").replace('"docs/arch/a.md"\n', '"sub/a.md"\n', 2)
                                   .replace('path = "sub/a.md"', 'path = "docs/arch/a.md"'))[0], 2)

    def test_mixed_files_are_listed_with_lines(self):
        self.commit({"bugs.md": "# Bugs\n## Open\n### 1\nx\n## Fixed\ny\n"})
        plan = '[[file]]\npath = "bugs.md"\nmixed = { todo = ["Open"], decisions = ["%s"] }\n'
        code, out = self.tidy(plan % "Fixed")
        self.assertEqual(code, 0, out)
        self.assertIn("todo: Open  (lines 2-4)", out)
        self.assertIn("decisions: Fixed  (lines 5-6)", out)
        self.assertIn("no heading 'Nope'", self.tidy(plan % "Nope")[1])

    def folder(self, path, more='kind = "decisions"'):
        return f'[[file]]\npath = "{path}"\n{more}\n'

    def test_folder_entry_closest_wins(self):
        self.commit({"README.md": "", "docs/a.md": "docs/z.md", "docs/b.md": "# B\n## X\n## Y\n", "docs/n.txt": "",
                     "docs/in/c.md": "docs/z.md", "docs/in/d.md": "docs/z.md", "docs/set.md": "docs/z.md",
                     "docs/skip/e.md": "", "docs/\u76ee.md": "", "docs/z.md": "",
                     ".doc-sort.toml": 'todo = ["docs/set.md"]\nreference = ["docs/"]\nignore = ["docs/skip/"]\n'})
        single = self.folder("docs/in/d.md", 'kind = "current"')
        mixed = self.folder("docs/b.md", 'mixed = { todo = ["X"], decisions = ["Y"] }')
        move = self.folder("docs/z.md", 'kind = "current"\nto = "arch/z.md"')
        parts = [self.folder("docs/"), self.folder("docs/in/", 'kind = "todo"'), single, mixed, move]
        for plan in ("".join(parts), "".join(reversed(parts))):       # the order does not matter
            code, out = self.tidy(plan, "--edits")
            self.assertEqual(code, 0, out)
            self.assertIn("Stay (4)\n", out)
            self.assertIn("  docs/  decisions  (1 file, 5 others have a closer entry)\n", out)
            self.assertIn("  docs/in/  todo  (1 file, 1 other has a closer entry)\n", out)
            self.assertIn("  docs/in/d.md  current\n", out)
            self.assertIn("  docs/b.md  mixed\n", out)
            self.assertIn("Neither in the plan nor in the settings (1)\n  README.md\n", out)
            self.assertIn("1 old paths stay as they are in decisions", out)      # docs/a.md only
            self.assertEqual(out.count("docs/z.md  ->  arch/z.md"), 3, out)       # c, d and set

    def test_folder_entry_equals_its_files_written_out(self):
        self.commit({"README.md": "[a](docs/h/a.md)", **{f"docs/h/{n}.md": "docs/x.md [x](../x.md)" for n in "abc"},
                     "docs/x.md": ""})
        move = self.folder("docs/x.md", 'kind = "current"\nto = "arch/x.md"')
        one = self.folder("docs/h/") + move
        each = "".join(self.folder(f"docs/h/{n}.md") for n in "abc") + move
        previews, results = [], []
        for plan in (one, each):
            before = self.snapshot()
            code, out = self.tidy(plan, "--edits")
            self.assertEqual(code, 0, out)
            self.assertIn("Stay (3)", out)
            previews.append([line for line in out.splitlines() if "docs/h/" not in line or "->" in line])
            code, out = self.tidy(plan, "--pick", "all", "--apply")
            self.assertEqual(code, 0, out)
            results.append(self.snapshot())
            self.git("restore", "--source=HEAD", "--staged", "--worktree", ".")
            self.assertEqual(self.snapshot(), before)
        self.assertEqual(previews[0], previews[1])
        self.assertEqual(results[0], results[1])

    def test_folder_entry_that_is_refused(self):
        self.commit({"README.md": "", "docs/a.md": "", "src/x.c": "", "books/b.md": "",
                     ".doc-sort.toml": 'ignore = ["books/"]\n'})
        for plan, why in [
                (self.folder("docs/", 'kind = "todo"\nto = "x/"'), "docs/: a folder entry takes only a kind"),
                (self.folder("docs/", 'mixed = { todo = ["A"], rules = ["B"] }'), "takes only a kind"),
                (self.folder("docs/", ""), "takes only a kind"),
                (self.folder("docs/", 'kind = "misc"'), "unknown kind 'misc'"),
                (self.folder("gone/"), "'gone/' is not a folder of this repository"),
                (self.folder("../"), "is not a folder of this repository"),
                (self.folder("src/"), "'src/' holds no .md file to check"),
                (self.folder("books/"), "'books/' holds no .md file to check"),
                (self.folder("docs"), "a folder ends in /"),
                (self.folder("docs/") * 2, "listed twice"),
                (self.folder("docs/") + self.folder("docs//"), "listed twice")]:
            code, out = self.tidy(plan)
            self.assertEqual(code, 2, (plan, out))
            self.assertIn(why, out)

    def test_whole_repository_as_a_folder(self):
        self.commit({"README.md": "", "docs/a.md": ""})
        code, out = self.tidy(self.folder("./"))
        self.assertEqual(code, 0, out)
        self.assertIn("  ./  decisions  (2 files)", out)

    def test_new_problem_is_reported_after_the_move(self):
        self.commit({"README.md": "`docs/`", "docs/README.md": "[a](sub/)", "docs/sub/README.md": "", "docs/x/b.md": "",
                     "docs/c.md": "[folder](x/)"})
        code, out = self.tidy('[[file]]\npath = "docs/x/b.md"\nkind = "todo"\nto = "todo/b.md"\n', "--pick", "1", "--apply")
        self.assertEqual(code, 1, out)
        self.assertIn("missing reference: docs/c.md:1  x/", out)

    def test_a_name_without_a_folder_that_breaks_is_a_new_problem(self):
        self.commit({"README.md": "[a](a/x.md) [b](b/x.md)\n`x.md` `stddef.h`", "a/x.md": "", "b/x.md": ""})
        plan = "".join(f'[[file]]\npath = "{d}/x.md"\nkind = "todo"\nto = "todo/{d}.md"\n' for d in "ab")
        code, out = self.tidy(plan, "--pick", "all", "--apply")
        self.assertEqual(code, 1, out)
        self.assertIn("New problems (1)\n  missing reference: README.md:2  x.md\n", out)


if __name__ == "__main__":
    unittest.main()
