"""Run: python -m unittest discover tests"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "skills/doc-sort/scripts/doc_sort.py"


class Check(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(["git", "init", "-q", tmp.name], check=True)

    def write(self, files):
        for name, text in files.items():
            p = self.root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")

    def check(self, files, *args):
        self.write(files)
        r = subprocess.run([sys.executable, str(SCRIPT), "check", "--repo", str(self.root), *args],
                           capture_output=True, text=True, encoding="utf-8", timeout=10)
        return r.returncode, r.stdout + r.stderr

    def test_clean_repo(self):
        code, out = self.check({"CLAUDE.md": "See `docs/a.md`.", "docs/a.md": "# A"})
        self.assertEqual(code, 0, out)
        self.assertIn("read 2 of 2 .md files", out)

    def test_each_of_the_four_problems_is_found(self):
        code, out = self.check({
            ".doc-sort.toml": 'rules = ["CLAUDE.md"]\ncurrent = ["docs/"]\nmax_lines = 5\n',
            "CLAUDE.md": "[a](docs/a.md) [gone](docs/gone.md) [b](b.md)",
            "docs/a.md": "x\n" * 6,
            "docs/lost.md": "# nobody links here",
            "b.md": "# no kind",
        })
        self.assertEqual(code, 1)
        self.assertIn("Missing references (1)\n  CLAUDE.md:1  docs/gone.md", out)
        self.assertIn("Too long, over 5 lines (1)\n  docs/a.md  6 lines", out)
        self.assertIn("Not in the index (1)\n  docs/lost.md", out)
        self.assertIn("No kind (1)\n  b.md", out)

    def test_reference_forms(self):
        code, out = self.check({
            "src/real.py": "",
            "README.md": "\n".join([
                "`src/gone1.py:12` `gone2.md` `gone3.py` `./gone4.md`",
                "[x](gone5.md#top) ![i](gone6.png) [t](<gone7.md> \"title\")",
                "[ref]: gone8.md",
                "`src/real.py:3` `real.py` [d](src/) [u](https://a.b/c.md) [m](mailto:a@b.c)",
                "`src/*.py` `src/<name>.py` `NNN-x.md` `.md` `other/thing/` `a.md or b` `~/x.md`",
                "```", "`gone9.md` [z](gone9.md)", "```",
                "`[not a link](gone10.md)`",
            ]),
        }, "--possible")
        found = [f"gone{i}." in out for i in range(1, 11)]
        self.assertEqual(found, [True] * 8 + [False] * 2, out)
        self.assertIn("Missing references (6)\n", out)
        self.assertIn("2 possible", out)

    def test_links_are_relative_and_spaces_are_decoded(self):
        code, out = self.check({"README.md": "[a](docs/a%20b.md)",
                                "docs/a b.md": "[up](../README.md) `c.md`", "docs/c.md": ""})
        self.assertEqual(code, 0, out)

    def test_sections(self):
        code, out = self.check({
            "README.md": "`g.md` §2, `g.md` §9, [g](g.md) §1, [ok](g.md#2-two-words) "
                         "[bad](g.md#nope) [self](#top) `n.md` §4",
            "g.md": "## 1. One\n## 2. Two words\n```\n## 9. in code\n```\n",
            "n.md": "# No numbers",
        })
        self.assertIn("Missing references (3)", out)
        for s in ("g.md §9", "g.md#nope", "#top"):
            self.assertIn(s, out)
        self.assertIn("1 section number could not be checked", out)

    def test_decisions_are_counted_not_listed(self):
        code, out = self.check({
            ".doc-sort.toml": 'current = ["README.md"]\ndecisions = ["adr/"]\n',
            "README.md": "[1](adr/1.md)", "adr/1.md": "[x](old.md) [y](older.md)"})
        self.assertEqual(code, 0, out)
        self.assertNotIn("old.md", out)
        self.assertIn("2 in decisions", out)

    def test_most_specific_entry_wins_and_ignore_is_not_read(self):
        code, out = self.check({
            ".doc-sort.toml": 'current = ["README.md", "docs/"]\ntodo = ["docs/todo.md"]\n'
                              'ignore = ["books/"]\nallow_missing = ["docs/built/"]\n',
            "README.md": "`docs/todo.md` `docs/built/x.md`", "docs/todo.md": "",
            "books/a.md": "[x](gone.md)"})
        self.assertEqual(code, 0, out)
        self.assertIn("read 2 of 3 .md files (1 ignored)", out)
        self.assertIn("todo 1", out)

    def test_non_ascii_names_are_skipped_and_counted(self):
        code, out = self.check({"README.md": "`spec/目的.md` `spec/沒有.md` [a](%E7%9B%AE.md)",
                                "spec/目的.md": "[x](gone.md)"})
        self.assertEqual(code, 0, out)
        self.assertIn("read 1 of 2 .md files (1 skipped: non-ASCII name)", out)
        self.assertIn("3 references to non-ASCII names not checked", out)

    def test_other_non_ascii_text_is_not_counted_as_a_name(self):
        code, out = self.check({"README.md": "`N·V` `a×b/c` `±1.5`"})
        self.assertNotIn("non-ASCII", out)

    def test_paths_from_an_inner_projects_top(self):
        code, out = self.check({"README.md": "[p](p/steps/one.md)", "p/shared/a.md": "",
                                "p/steps/one.md": "`shared/a.md` `shared/gone.md`"})
        self.assertIn("Missing references (1)\n  p/steps/one.md:1  shared/gone.md", out)

    def test_links_to_own_github_pages(self):
        subprocess.run(["git", "-C", str(self.root), "remote", "add", "origin",
                        "https://github.com/me/proj.git"], check=True)
        url = "https://github.com/Me/proj/blob/main/"
        code, out = self.check({"README.md": f"[a]({url}a.md) [b]({url}gone.md) "
                                             "[c](https://github.com/me/other/blob/main/x.md)", "a.md": ""})
        self.assertIn("Missing references (1)\n  README.md:1  /gone.md", out)
        self.assertIn("Not in the index (0)", out)

    def add_submodule(self, path, url):
        git = ["git", "-C", str(self.root)]
        subprocess.run([*git, "update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},{path}"], check=True)
        subprocess.run([*git, "config", "-f", ".gitmodules", f"submodule.{path}.path", path], check=True)
        subprocess.run([*git, "config", "-f", ".gitmodules", f"submodule.{path}.url", url], check=True)
        (self.root / path).mkdir(parents=True)

    def test_submodule_is_named_but_not_checked(self):
        self.add_submodule("tools/x", "https://user:secret@github.com/me/x.git")
        files = {"README.md": "`tools/x/` `tools/x/a.ps1` `a.ps1` [g](tools/x/README.md#nope) "
                              "`tools/xy.md` `b.ps1`"}
        code, out = self.check(files)
        self.assertEqual(code, 1)
        self.assertIn("Missing references (1)\n  README.md:1  tools/xy.md\n  - 1 possible", out)
        self.assertIn("Submodules (1)\n  tools/x  https://github.com/me/x.git", out)
        self.assertIn("3 references into them", out)
        self.assertNotIn("secret", out)
        # the same answer once it is downloaded
        self.write({"tools/x/README.md": "[x](gone.md)\n" * 400, "tools/x/b.ps1": ""})
        subprocess.run(["git", "init", "-q", str(self.root / "tools/x")], check=True)
        self.assertEqual(self.check({})[1], out)

    def test_a_name_without_a_folder_is_only_possible(self):
        files = {"README.md": "`stddef.h` `x.html#a`\n`y.md:3` `z.md` §2 [a](a.md)", "a.md": "`stddef.h`"}
        code, out = self.check(files)
        self.assertEqual(code, 0, out)
        self.assertIn("Missing references (0)\n  - 5 possible: names without a folder that match no file "
                      "(check --possible lists them)\n", out)
        self.assertNotIn("stddef.h", out)
        code, out = self.check({}, "--possible")
        self.assertEqual(code, 0, out)
        self.assertIn("match no file:\n      README.md:1  stddef.h\n      README.md:1  x.html#a\n"
                      "      README.md:2  y.md:3\n      README.md:2  z.md\n      a.md:1  stddef.h\n", out)
        # a link, a path, a missing section and an entry in the settings are problems as before
        code, out = self.check({"README.md": "[l](gone.md) `./gone.md` `docs/gone.md` `a.md#nope` [a](a.md) `stddef.h`",
                                ".doc-sort.toml": 'many_topics = ["gone.cpp"]\nallow_missing = ["stddef.h"]\n'})
        self.assertEqual(code, 1)
        self.assertIn("Missing references (5)\n", out)
        self.assertIn("  .doc-sort.toml  gone.cpp\n", out)
        self.assertNotIn("possible", out)

    def test_names_in_decisions_are_counted_there(self):
        out = self.check({".doc-sort.toml": 'decisions = ["d.md"]\ncurrent = ["README.md"]\n',
                          "README.md": "[d](d.md)", "d.md": "`old.h` `d/old.md`"}, "--possible")[1]
        self.assertIn("2 in decisions, not listed", out)
        self.assertNotIn("possible", out)

    def test_changelog_and_skill_need_not_be_in_the_index(self):
        code, out = self.check({"README.md": "x", "CHANGELOG.md": "", "skills/x/SKILL.md": "[m](more.md)",
                                "skills/x/more.md": "", "skills/x/MY-SKILL.md": "", "p/changelog.md": ""})
        self.assertEqual(code, 1)
        self.assertIn("Not in the index (2)\n  skills/x/MY-SKILL.md\n  skills/x/more.md\n", out)
        self.assertEqual(self.check({"CHANGELOG.md": "[g](gone.md)"})[1].count("CHANGELOG.md:1  gone.md"), 1)

    def test_documents_only_on_this_computer(self):
        files = {".gitignore": "plans/\nbuild/\nlocal.md\n", "plans/p.md": "", "build/out.html": "", "local.md": "",
                 "README.md": "[p](plans/p.md)\n`plans/p.md` [b](build/out.html) `local.md` `plans/` [d](d.md)",
                 "d.md": "`plans/p.md`", ".doc-sort.toml": 'decisions = ["d.md"]\ncurrent = ["README.md"]\n'}
        code, out = self.check(files)
        self.assertEqual(code, 0, out)
        self.assertIn("  - local.md is only on this computer, git ignores it: README.md:2\n"
                      "  - plans/p.md is only on this computer, git ignores it: README.md:1, README.md:2, d.md:1\n", out)
        self.assertEqual(out.count("only on this computer"), 2)
        out = self.check({".doc-sort.toml": 'allow_missing = ["plans/", "local.md"]\n'})[1]
        self.assertNotIn("only on this computer", out)
        subprocess.run(["git", "-C", str(self.root), "add", "-f", "plans/p.md", "local.md"], check=True)
        self.assertNotIn("only on this computer", self.check({".doc-sort.toml": ""})[1])     # tracked after all

    def test_no_submodules_no_section(self):
        self.assertNotIn("Submodules", self.check({"README.md": "`.git/hooks/x`"})[1])

    def test_folder_mention_reaches_only_its_readme(self):
        code, out = self.check({"README.md": "`docs/`", "docs/README.md": "", "docs/b.md": ""})
        self.assertIn("Not in the index (1)\n  docs/b.md", out)

    def test_bad_settings(self):
        base = {"README.md": ""}
        for text, msg in [('rule = ["a"]', "unknown key"), ("rules = 'a'", "list of paths"),
                          ("max_lines = 'x'", "whole number"), ("rules = [", "not valid TOML"),
                          ('rules = ["a.md"]\ntodo = ["a.md"]', "both")]:
            code, out = self.check({**base, ".doc-sort.toml": text})
            self.assertEqual(code, 2, text)
            self.assertIn(msg, out)

    def test_settings_without_kinds(self):
        self.assertIn("\nno .doc-sort.toml: kinds are not checked\n", self.check({"README.md": ""})[1])
        for text in ("", "max_lines = 9", 'ignore = ["x/"]'):
            code, out = self.check({".doc-sort.toml": text, "README.md": ""})
            self.assertEqual(code, 0, (text, out))
            self.assertIn("\n.doc-sort.toml sets no kinds: they are not checked\n", out)
            self.assertNotIn("No kind", out)

    def test_settings_that_are_not_utf8(self):
        text = '# Phase 24 \u2014 notes\ncurrent = ["README.md"]\n'
        for encoding in ("cp950", "utf-16"):
            self.write({"README.md": ""})
            (self.root / ".doc-sort.toml").write_bytes(text.encode(encoding))
            code, out = self.check({})
            self.assertEqual(code, 2, out)
            self.assertIn(".doc-sort.toml is not UTF-8 (line 1). Save it again as UTF-8", out)
            self.assertNotIn("TOML:", out)
        (self.root / ".doc-sort.toml").write_bytes(text.encode("utf-8-sig"))
        code, out = self.check({})
        self.assertEqual(code, 0, out)

    def test_settings_entry_that_matches_nothing(self):
        code, out = self.check({".doc-sort.toml": 'current = ["README.md", "gone/"]', "README.md": ""})
        self.assertEqual(code, 1)
        self.assertIn(".doc-sort.toml  gone/", out)

    def test_config_flag_and_nothing_written(self):
        cfg = Path(tempfile.mkdtemp()) / "x.toml"
        cfg.write_text('current = ["README.md"]', encoding="utf-8")
        self.write({"README.md": ""})
        before = {p: p.stat().st_mtime_ns for p in self.root.rglob("*")}
        code, out = self.check({}, "--config", str(cfg))
        self.assertEqual(code, 0, out)
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in self.root.rglob("*")})

    def test_output_is_utf8_whatever_the_system_uses(self):
        self.write({"README.md": "`g.md` §9", "g.md": "## 1. One"})
        r = subprocess.run([sys.executable, str(SCRIPT), "check", "--repo", str(self.root)],
                           capture_output=True, env={**os.environ, "PYTHONIOENCODING": "cp1252"})
        self.assertIn("g.md §9", r.stdout.decode("utf-8"))

    def test_no_docs_or_no_repo(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, str(SCRIPT), "check", "--repo", d], capture_output=True, text=True, timeout=10)
            self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
