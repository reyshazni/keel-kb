"""House style that linters cannot check: one-line comments and docstrings, short functions."""

import ast
import io
import itertools
import tokenize
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SOURCES = sorted(
    p
    for d in ("keel", "bench", "tests")
    for p in (REPO / d).rglob("*.py")
    if ".work" not in p.parts
)


def comment_blocks(source: str) -> list[int]:
    """Return the line of each comment that directly follows another full-line comment."""
    full_line = [
        tok.start[0]
        for tok in tokenize.generate_tokens(io.StringIO(source).readline)
        if tok.type == tokenize.COMMENT and not tok.line[: tok.start[1]].strip()
    ]
    return [line for prev, line in itertools.pairwise(full_line) if line == prev + 1]


def long_docstrings(source: str) -> list[int]:
    """Return the line of each module, class, or function docstring that spans lines."""
    kinds = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    nodes = [n for n in ast.walk(ast.parse(source)) if isinstance(n, kinds)]
    return [n.body[0].lineno for n in nodes if "\n" in (ast.get_docstring(n, clean=False) or "")]


# One function, one job: ruff limits complexity and statements, this limits length.
MAX_FUNCTION_LINES = 40


def long_functions(source: str) -> list[int]:
    """Return the line of each function longer than MAX_FUNCTION_LINES, decorators excluded."""
    kinds = (ast.FunctionDef, ast.AsyncFunctionDef)
    nodes = [n for n in ast.walk(ast.parse(source)) if isinstance(n, kinds)]
    return [
        n.lineno for n in nodes if (n.end_lineno or n.lineno) - n.lineno + 1 > MAX_FUNCTION_LINES
    ]


class OneLineTest(unittest.TestCase):
    def test_sources_found(self) -> None:
        self.assertTrue(SOURCES)

    def test_comments_are_one_line(self) -> None:
        found = [
            f"{p.relative_to(REPO)}:{n}" for p in SOURCES for n in comment_blocks(p.read_text())
        ]
        self.assertEqual(found, [], "merge each comment block into one line")

    def test_docstrings_are_one_line(self) -> None:
        found = [
            f"{p.relative_to(REPO)}:{n}" for p in SOURCES for n in long_docstrings(p.read_text())
        ]
        self.assertEqual(found, [], "write each docstring as one line")

    def test_functions_are_short(self) -> None:
        found = [
            f"{p.relative_to(REPO)}:{n}" for p in SOURCES for n in long_functions(p.read_text())
        ]
        self.assertEqual(found, [], f"split each function longer than {MAX_FUNCTION_LINES} lines")


if __name__ == "__main__":
    unittest.main()
