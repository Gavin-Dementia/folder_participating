"""The map in an overview: the check's extra section and `where`."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "skills/doc-sort/scripts/doc_sort.py"
HEAD = "# Overview\n\n| Topic | Before changing | Details |\n|---|---|---|\n"
CONF = 'map = "docs/overview.md"\n'
GOOD = HEAD + """| Ray tracing | `src/rt/`, `shaders/rt_*` | [rt.md](rt.md) |
| Denoiser | `src/rt/denoise.cpp` | [rt.md](rt.md#2-denoising) |
| Camera | `src/camera.cpp` | [Camera](#camera-phase-3) |
| Rendering | `src/` | `docs/rt.md` §1 |

## Camera (Phase 3)

Text.

## End
"""


class Map(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(["git", "init", "-q", tmp.name], check=True)
        self.write({".doc-sort.toml": CONF, "README.md": "[o](docs/overview.md) [r](docs/rt.md)",
                    "docs/overview.md": GOOD, "docs/rt.md": "# RT\n\n## 1. Rays\n\nx\n\n## 2. Denoising\n\ny\n",
                    "src/rt/a.cpp": "", "src/rt/denoise.cpp": "", "src/camera.cpp": "", "src/main.cpp": "",
                    "shaders/rt_gi.comp": "", "shaders/sky.frag": ""})

    def write(self, files):
        for name, data in files.items():
            p = self.root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data if isinstance(data, bytes) else data.encode())

    def run_tool(self, *args):
        r = subprocess.run([sys.executable, str(SCRIPT), *args, "--repo", str(self.root)],
                           capture_output=True, text=True, encoding="utf-8", timeout=20)
        return r.returncode, r.stdout + r.stderr

    def table(self, rows, rest=""):
        self.write({"docs/overview.md": HEAD + rows + "\n" + rest})
        return self.run_tool("check")

    def test_clean_map(self):
        code, out = self.run_tool("check")
        self.assertEqual(code, 0, out)
        self.assertIn("Map (0)\n  - docs/overview.md: 4 topics", out)

    def test_without_the_setting_nothing_is_said(self):
        self.write({".doc-sort.toml": "", "src/main.cpp": '// "Nope" in docs/overview.md\n'})
        code, out = self.run_tool("check")
        self.assertEqual(code, 0, out)
        self.assertNotIn("Map", out)
        code, out = self.run_tool("where", "src/main.cpp")
        self.assertEqual(code, 2)
        self.assertIn("no map is set", out)

    def test_bad_setting(self):
        for conf, why, code in [('map = ["a"]', "map must be the path of one document", 2),
                                ('map = "docs/gone.md"', "Map (1)\n  docs/gone.md  is not an .md file", 1),
                                ('map = "README.md"', "README.md  has no table with the columns", 1)]:
            self.write({".doc-sort.toml": conf})
            got, out = self.run_tool("check")
            self.assertEqual(got, code, out)
            self.assertIn(why, out)
        self.assertEqual(self.run_tool("where", "src/")[0], 2)

    def test_problems_in_rows(self):
        for row, why in [
                ("| A | `src/rt/` | [r](rt.md) |\n| a | `src/` | [r](rt.md) |", ":6  'a' is also in line 5"),
                ("| A | `src/gone/` | [r](rt.md) |", ":5  src/gone/  matches no file"),
                ("| A | `nowhere/x.cpp` | [r](rt.md) |", "nowhere/x.cpp  matches no file"),
                ("| A | `shaders/zz_*` | [r](rt.md) |", "shaders/zz_*  matches no file"),
                ("| A | src/rt | [r](rt.md) |", "'A' names no path in backticks"),
                ("| A | `src/rt/` | see below |", "'A' names no file or section"),
                ("| A | `src/rt/` |", "'A' names no file or section"),
                ("| | `src/rt/` | [r](rt.md) |", "a row without a topic"),
                ("| A | `src/rt/` | [r](gone.md) |", "gone.md  does not exist"),
                ("| A | `src/rt/` | [r](rt.md#gone) |", "rt.md#gone  has no such section"),
                ("| A | `src/rt/` | `docs/rt.md` §9 |", "docs/rt.md §9  has no such section"),
                ("| A | `src/rt/` | [r](#gone) |", "#gone  has no such section")]:
            code, out = self.table(row)
            self.assertEqual(code, 1, (row, out))
            self.assertIn(f"Map (1)\n  docs/overview.md", out, row)
            self.assertIn(why, out)
            self.assertIn("Missing references (0)", out, "listed once, under Map")

    def test_details_do_not_lead_to_another_map(self):
        self.write({"docs/rt.md": HEAD + "| B | `src/rt/` | [o](overview.md) |\n"})
        code, out = self.table("| A | `src/rt/` | [r](rt.md) |")
        self.assertIn("rt.md  has a map of its own", out)

    def test_an_example_in_a_code_block_is_not_a_map(self):
        code, out = self.table("", "")
        self.assertIn("has no table", out)
        self.write({"docs/rt.md": "```\n" + HEAD + "| B | `x` | `y` |\n```\n"})
        code, out = self.table("| A | `src/rt/` | [r](rt.md) |")
        self.assertEqual(code, 0, out)

    def test_allow_missing_covers_generated_folders(self):
        self.write({".doc-sort.toml": CONF + 'allow_missing = ["build/"]\n'})
        self.assertEqual(self.table("| A | `build/spv/` | [r](rt.md) |")[0], 0)

    def test_names_said_to_be_in_the_overview(self):
        good = ['"Ray tracing" in docs/overview.md', 'docs/overview.md\'s "Camera" notes', '"camera (phase 3)" in overview.md.',
                'see `docs/overview.md` ("Denoiser")']
        bad = ['// (see "Hybrid culling" in docs/overview.md).', 'docs/overview.md\'s "Cam" notes', '"Lost" (overview.md)']
        quiet = ['x("a"); // culling" in docs/overview.md', 'f("see overview.md: " + x + "y")', '"Nope" in other/overview.md',
                 '"Nope" in docs/overview.md.bak', 'the overview.md says "Nope"', '"docs/overview.md", "Nope"']
        self.write({"src/main.cpp": "\r\n".join(good + quiet).encode("utf-8") + b"\r\n// \xa1\x57\r\n"})
        code, out = self.run_tool("check")
        self.assertEqual(code, 0, out)
        self.assertIn("4 quoted names", out)
        self.write({"src/main.cpp": "\r\n".join(quiet + bad).encode("utf-8")})
        code, out = self.run_tool("check")
        self.assertEqual(code, 1, out)
        self.assertIn("Map (3)", out)
        self.assertIn('src/main.cpp:7  "Hybrid culling" is neither a topic nor a heading there', out)

    def test_names_in_decisions_and_ignored_files_are_left_alone(self):
        self.write({".doc-sort.toml": CONF + 'decisions = ["d/"]\nignore = ["i/"]\ncurrent = ["docs/", "README.md"]\n',
                    "README.md": "[o](docs/overview.md) [r](docs/rt.md) [d](d/a.md)",
                    "d/a.md": '"Nope" in overview.md', "i/a.md": '"Nope" in overview.md'})
        self.assertEqual(self.run_tool("check")[0], 0)

    def test_where_by_path(self):
        root = str(self.root)
        for query, topic, place in [
                ("src/rt/a.cpp", "Ray tracing", "docs/rt.md  9 lines"), ("src/rt/", "Ray tracing", "docs/rt.md  9 lines"),
                ("src\\rt\\a.cpp", "Ray tracing", "docs/rt.md"), ("./src/rt/new.cpp", "Ray tracing", "docs/rt.md"),
                (f"{root}/src/rt/a.cpp", "Ray tracing", "docs/rt.md"), ("a.cpp", "Ray tracing", "docs/rt.md"),
                ("shaders/rt_gi.comp", "Ray tracing", "docs/rt.md"),
                ("src/rt/denoise.cpp", "Denoiser", "docs/rt.md  lines 7-9  (2. Denoising)"),
                ("src/camera.cpp", "Camera", "docs/overview.md  lines 10-13  (Camera (Phase 3))"),
                ("src/main.cpp", "Rendering", "docs/rt.md  lines 3-6  (1. Rays)")]:
            code, out = self.run_tool("where", query)
            self.assertEqual(code, 0, (query, out))
            self.assertIn(f"  topic: {topic}\n  read:  {place}", out)
            self.assertEqual(out.count("topic:"), 1)
        self.assertIn("wider, not needed for this alone: Ray tracing, Rendering",
                      self.run_tool("where", "src/rt/denoise.cpp")[1])

    def test_where_lists_every_row_that_is_equally_close(self):
        self.table("| A | `src/rt/` | [r](rt.md) |\n| B | `src/rt/` | [r](rt.md) |\n| C | `src/` | [r](rt.md) |")
        out = self.run_tool("where", "src/rt/a.cpp")[1]
        self.assertIn("topic: A", out)
        self.assertIn("topic: B", out)
        self.assertNotIn("topic: C", out)

    def test_a_deeper_path_is_closer_even_when_it_is_shorter(self):
        self.write({"include/renderer/ui/x.h": ""})
        self.table("| Wide | `include/renderer/` | [r](rt.md) |\n| UI | `*/renderer/ui/` | [r](rt.md) |")
        out = self.run_tool("where", "include/renderer/ui/x.h")[1]
        self.assertIn("topic: UI", out)
        self.assertIn("alone: Wide", out)

    def modules(self, rows, *more):
        self.write({f: "" for f in ("src/vk/rt/a.cpp", "include/vk/rt/a.h", "src/vk/b.cpp", "include/vk/b.h",
                                    "src/vk/rt/deep/c.cpp", "shaders/x.comp", "tools/src/vk/rt/t.cpp", *more)})
        return self.table("\n".join(f"| {t} | {p} | [r](rt.md) |" for t, p in rows))

    def topics(self, query):
        out = self.run_tool("where", query)[1]
        return [line[9:] for line in out.splitlines() if line.startswith("  topic: ")]

    def test_a_module_covers_source_and_header(self):
        for written in ("`vk/rt`", "`vk/rt/`", "`VK/RT/`"):
            code, out = self.modules([("RT", written), ("VK", "`vk/`")])
            self.assertEqual(code, 0, out)
            for f in ("src/vk/rt/a.cpp", "include/vk/rt/a.h", "include\\vk\\rt\\a.h", "src/vk/rt/deep/c.cpp", "vk/rt", "a.h"):
                self.assertEqual(self.topics(f), ["RT"], (written, f))
            self.assertEqual(self.topics("include/vk/b.h"), ["VK"])
            self.assertEqual(self.topics("tools/src/vk/rt/t.cpp"), [], "only a source folder at the top is left out")

    def test_modules_and_full_paths_together_the_closest_wins(self):
        self.modules([("Wide", "`src/vk/`, `include/vk/`"), ("RT", "`vk/rt/`"), ("Deep", "`src/vk/rt/deep/`"),
                      ("Header", "`include/vk/rt/a.h`"), ("All", "`src/`"), ("B", "`vk/b.*`")])
        for f, topic in [("src/vk/rt/a.cpp", "Header"), ("include/vk/rt/a.h", "Header"), ("src/vk/rt/new.cpp", "RT"), ("src/vk/rt/deep/c.cpp", "Deep"),
                         ("src/vk/new.cpp", "Wide"), ("src/main.cpp", "All"), ("src/vk/b.cpp", "B"), ("include/vk/b.h", "B")]:
            self.assertEqual(self.topics(f), [topic], f)
        self.modules([("Module", "`vk/rt/deep/`"), ("Star", "`*/vk/rt/`")])
        self.assertEqual(self.topics("src/vk/rt/deep/c.cpp"), ["Module"])

    def test_a_module_can_be_asked_for_when_the_table_has_full_paths(self):
        self.modules([("Src", "`src/vk/rt/`"), ("Inc", "`include/vk/rt/`"), ("VK", "`vk/`")])
        self.assertEqual(self.topics("vk/rt"), ["Src", "Inc"])
        self.assertEqual(self.topics("vk/b.*"), ["VK"])
        self.assertEqual(self.topics("vk/new.cpp"), ["VK"])
        self.assertEqual(self.topics("gone/new.cpp"), [])

    def test_either_column_title(self):
        self.write({"docs/overview.md": GOOD.replace("Before changing", "Read before changing")})
        self.assertEqual(self.run_tool("check")[0], 0)
        self.assertEqual(self.topics("src/rt/a.cpp"), ["Ray tracing"])

    def test_a_header_stands_for_its_source_too(self):
        more = ("src/vk/rt/a_test.cpp", "src/vk/a.cpp", "shaders/x.frag", "tools/b.h", "tools/b.c")
        self.modules([("A", "`include/vk/rt/a.h`"), ("Folder", "`src/vk/rt/`, `vk/`"), ("X", "`shaders/x.comp`"),
                      ("B", "`tools/b.h`"), ("C", "`src/vk/rt/deep/c.cpp`")], *more)
        for f, topic in [("src/vk/rt/a.cpp", "A"), ("include/vk/rt/a.h", "A"), ("src\\vk\\rt\\a.cpp", "A"),
                         ("src/vk/rt/a_test.cpp", "Folder"), ("src/vk/a.cpp", "Folder"), ("include/vk/rt/deep/c.hpp", "C"),
                         ("tools/b.c", "B"), ("shaders/x.comp", "X")]:
            self.assertEqual(self.topics(f), [topic], f)
        self.assertEqual(self.topics("shaders/x.frag"), [], "only C and C++ files come in pairs")
        self.assertEqual(self.topics("tools/src/vk/rt/a.cpp"), [])
        self.modules([("Header", "`include/vk/rt/a.h`"), ("Source", "`src/vk/rt/a.cpp`"), ("Module", "`vk/b.h`"),
                      ("Star", "`src/vk/*`")])
        self.assertEqual(self.topics("src/vk/rt/a.cpp"), ["Source"], "the file itself is closer than its pair")
        self.assertEqual(self.topics("include/vk/rt/a.h"), ["Header"])
        self.assertEqual(self.topics("src/vk/b.cpp"), ["Module"])

    def test_a_header_that_is_gone_is_a_problem_even_if_its_source_is_there(self):
        code, out = self.modules([("C", "`include/vk/rt/deep/c.h`")])
        self.assertEqual(code, 1)
        self.assertIn("include/vk/rt/deep/c.h  matches no file", out)

    def test_the_same_place_is_named_once(self):
        self.table("| A | `src/rt/` | [`rt.md`](rt.md), [again](./rt.md), [2](rt.md#2-denoising) |\n"
                   "| B | `src/camera.cpp` | [`gone.md`](gone.md) |")
        out = self.run_tool("where", "src/rt/a.cpp")[1]
        self.assertEqual(out.count("read:"), 2, out)
        self.assertEqual(out.count("docs/rt.md  9 lines"), 1, out)
        self.assertIn("lines 7-9", out)
        self.assertEqual(self.run_tool("check")[1].count("gone.md  does not exist"), 1)

    def test_files_in_no_row_are_counted_and_can_be_listed(self):
        self.table("| A | `src/rt/` | [r](rt.md) |\n| S | `shaders/rt_*` | [r](rt.md) |")
        self.write({"tools/x.py": "", "top.txt": "", "src/notes.md": "", "README.md": "[o](docs/overview.md) [r](docs/rt.md) "
                    "[n](src/notes.md)"})
        code, out = self.run_tool("check")
        self.assertEqual(code, 0, out)
        self.assertIn("Map (0)\n", out)
        self.assertIn("  - 3 of 6 files under shaders/, src/ are in no row (check --unlisted lists them)\n", out)
        self.assertNotIn("sky.frag", out)
        code, out = self.run_tool("check", "--unlisted")
        self.assertEqual(code, 0, out)
        self.assertIn("  - 3 of 6 files under shaders/, src/ are in no row:\n"
                      "      shaders/sky.frag\n      src/camera.cpp\n      src/main.cpp\n", out)
        self.table("| A | `src/`, `shaders/` | [r](rt.md) |")
        self.assertIn("  - every file under shaders/, src/ is in a row\n", self.run_tool("check")[1])

    def test_unlisted_needs_a_map(self):
        self.write({".doc-sort.toml": ""})
        code, out = self.run_tool("check", "--unlisted")
        self.assertEqual(code, 2)
        self.assertIn("no map is set", out)

    def test_a_file_with_many_topics_brings_a_reminder(self):
        also = "  also:  holds many topics, see the end\n"
        end = "\nWhere a file holds many topics, ask for the one you change by name too.\n  other topics: "
        for written in ("src/main.cpp", "main.cpp"):
            self.write({".doc-sort.toml": CONF + f'many_topics = ["{written}"]\n'})
            code, out = self.run_tool("where", "src/main.cpp", "src\\main.cpp", "src/camera.cpp", "src/", "Rendering")
            self.assertEqual(code, 0, out)
            self.assertEqual(out.count(also), 2, out)
            self.assertTrue(out.endswith(end + "Ray tracing, Denoiser\n"), out)     # once, without those printed above
            self.assertEqual(out.count("other topics"), 1)
            self.assertNotIn("many topics", self.run_tool("where", "src/rt/a.cpp", "Rendering")[1])
            self.assertEqual(self.run_tool("check")[0], 0)
        self.modules([("A", "`src/rt/`"), ("B", "`shaders/`")])
        self.write({".doc-sort.toml": CONF + 'many_topics = ["include/vk/b.h", "src/rt/"]\n'})
        for query, topics in (("src/vk/b.cpp", "A, B"), ("src/rt/a.cpp", "B")):     # in no row; its pair is listed
            out = self.run_tool("where", query)[1]
            self.assertIn(also, out)
            self.assertTrue(out.endswith(end + topics + "\n"), out)
        self.assertNotIn("many topics", self.run_tool("where", "src/rt/a.cpp", "B")[1], "no other topic is left to name")

    def test_topics_that_documents_tell_you_to_ask_for(self):
        good = """`/doc-sort where "Ray tracing"` and `/doc-sort where "ray TRACING" "Camera"`, `/doc-sort where <paths>`,
`/doc-sort where "<topic>"`, `/doc-sort where "topic"`, `/doc-sort where src/rt/a.cpp "Denoiser"`, `/doc-sort where
"Ray
tracing"`. Run /doc-sort where first, then say "yes". `/doc-sort where "src/gone.cpp"` `/doc-sort where "a.cpp"`
`/doc-sort where "..."` `/doc-sort where` "Nope" `/doc-sort check` "Nope" `/doc-sort where X`
"""
        self.write({"docs/rt.md": GOOD.split("| Topic")[0] + "## 1. Rays\n## 2. Denoising\n" + good})
        code, out = self.run_tool("check")
        self.assertEqual(code, 0, out)
        bad = ('x\n`/doc-sort where "Shadow maps"` `/doc-sort where src/rt/a.cpp "Ray"`\n```\n/doc-sort where \'Cameras\'\n```\n'
               '`/doc-sort where\n"Lost\nname"`')
        for eol in ("\n", "\r\n"):
            self.write({"docs/rt.md": "## 1. Rays\n## 2. Denoising\n", "docs/overview.md": (GOOD + bad).replace("\n", eol)})
            code, out = self.run_tool("check")
            first = GOOD.count("\n") + 2
            self.assertEqual(code, 1, out)
            self.assertIn("Map (4)\n", out)
            for line, name in ((first, "Shadow maps"), (first, "Ray"), (first + 2, "Cameras"), (first + 5, "Lost name")):
                self.assertIn(f'  docs/overview.md:{line}  /doc-sort where "{name}": no such topic\n', out)

    def test_topics_asked_for_are_not_checked_in_history_or_without_a_map(self):
        ask = '`/doc-sort where "Nope"`'
        self.write({".doc-sort.toml": CONF + 'decisions = ["d/"]\nignore = ["i/"]\ncurrent = ["docs/", "README.md"]\n',
                    "README.md": "[o](docs/overview.md) [r](docs/rt.md) [d](d/a.md)", "d/a.md": ask, "i/a.md": ask})
        self.assertEqual(self.run_tool("check")[0], 0)
        self.write({".doc-sort.toml": 'ignore = ["i/"]\n'})
        self.assertNotIn("Nope", self.run_tool("check")[1])

    def test_many_topics_names_files_that_exist(self):
        for conf in (CONF, ""):
            self.write({".doc-sort.toml": conf + 'many_topics = ["src/main.cpp", "src/gone.cpp"]\n'})
            code, out = self.run_tool("check")
            self.assertEqual(code, 1, out)
            self.assertIn("Missing references (1)\n  .doc-sort.toml  src/gone.cpp\n", out)
        self.write({".doc-sort.toml": CONF + 'many_topics = "src/main.cpp"\n'})
        code, out = self.run_tool("check")
        self.assertEqual(code, 2)
        self.assertIn("many_topics must be a list of paths", out)

    def test_a_module_that_is_nowhere_is_a_problem(self):
        for gone in ("vk/gone/", "nope", "src/rt/vk/", "(root)"):
            code, out = self.modules([("G", f"`{gone}`")])
            self.assertEqual(code, 1, gone)
            self.assertIn(f"{gone}  matches no file", out)

    def test_where_by_topic_and_not_found(self):
        code, out = self.run_tool("where", "ray TRACING", "shaders/sky.frag", "shaders/", "Clouds")
        self.assertEqual(code, 1)
        self.assertIn("ray TRACING\n  topic: Ray tracing\n  read:  docs/rt.md", out)
        self.assertIn("shaders/sky.frag\n  not in the map. Overview: docs/overview.md\n  topics: Ray tracing, Denoiser", out)
        self.assertIn("shaders/\n  not in the map. Overview: docs/overview.md\n  topics inside it: Ray tracing\n", out)
        self.assertIn("Clouds\n  not in the map", out)

    def test_where_and_check_change_nothing(self):
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.run_tool("check")
        self.run_tool("where", "src/rt/a.cpp")
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})


if __name__ == "__main__":
    unittest.main()
