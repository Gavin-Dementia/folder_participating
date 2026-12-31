"""How the map and the settings write a place in the code."""
import posixpath
import re

# taken out of a path to get its module, when at the top (the rule of code_tograph)
SOURCE_ROOTS = ("src", "source", "sources", "include", "includes", "inc", "lib", "libs")
PAIRED = (".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx", ".inl")     # a header and its source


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
