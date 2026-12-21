"""Report tests that pass whatever the code under test does.

Each finding names the file, the line and the rule it breaks. Ruff's PT and B
rules already catch assert False, pointless comparisons and broad pytest.raises,
so this covers only what they miss.
"""

import argparse
import ast
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TypeGuard

SKIPPED_FOLDERS = frozenset({"node_modules", "mutants", "__pycache__", "build", "dist"})
# does_not_raise is the name pytest's documentation gives contextlib.nullcontext. A
# test whose whole point is that a call raises nothing wraps the call in it.
CHECKING_CONTEXTS = frozenset(
    {"raises", "warns", "deprecated_call", "assertRaises", "assertWarns", "does_not_raise"}
)
BROAD_EXCEPTIONS = frozenset({"Exception", "BaseException"})


@dataclass(frozen=True, order=True)
class Finding:
    path: Path
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Report tests that pass whatever the code does.")
    parser.add_argument("roots", nargs="*", type=Path, default=[Path()], help="folders to search")
    arguments = parser.parse_args()
    missing = [str(root) for root in arguments.roots if not root.exists()]
    if missing:
        print(f"no such folder or file: {', '.join(missing)}")
        return 2
    files = sorted(file for root in arguments.roots for file in find_test_files(root))
    findings = sorted(finding for file in files for finding in check_file(file))
    for finding in findings:
        print(finding)
    if findings:
        print(f"{len(findings)} tests check nothing or hide failures, in {len(files)} test files")
        return 1
    print(f"no findings in {len(files)} test files")
    return 0


def find_test_files(root: Path) -> Iterator[Path]:
    if root.is_file():
        yield root
        return
    for path in root.rglob("*.py"):
        relative_parts = path.relative_to(root).parts[:-1]
        if any(part.startswith(".") or part in SKIPPED_FOLDERS for part in relative_parts):
            continue
        if path.name.startswith("test_") or path.name.endswith("_test.py"):
            yield path


def check_file(path: Path) -> list[Finding]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError as error:
        return [Finding(path, error.lineno or 0, f"cannot parse: {error.msg}")]
    findings: list[Finding] = []
    for test in find_tests(tree):
        findings.extend(Finding(path, line, message) for line, message in check_test(test))
    return findings


def find_tests(tree: ast.Module) -> Iterator[ast.FunctionDef | ast.AsyncFunctionDef]:
    for node in tree.body:
        if is_test(node):
            yield node
        elif isinstance(node, ast.ClassDef) and is_test_class(node):
            yield from (member for member in node.body if is_test(member))


# pytest collects a unittest.TestCase subclass whatever its name. Its bases cannot
# be followed across files, so any class with a base counts.
def is_test_class(node: ast.ClassDef) -> bool:
    return node.name.startswith("Test") or bool(node.bases)


def is_test(node: ast.stmt) -> TypeGuard[ast.FunctionDef | ast.AsyncFunctionDef]:
    if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        return False
    return node.name.startswith("test")


def check_test(test: ast.FunctionDef | ast.AsyncFunctionDef) -> Iterator[tuple[int, str]]:
    nodes = list(ast.walk(test))
    if not any(is_check(node) for node in reachable_nodes(test, nodes)):
        yield (
            test.lineno,
            f"{test.name} checks nothing: it has no assert, raises block or assert call",
        )
    for node in nodes:
        if isinstance(node, ast.Assert):
            yield from check_assert(node)
        elif isinstance(node, ast.Try):
            yield from check_try(node)


# A check inside a nested function runs only when the test calls that function.
def reachable_nodes(test: ast.AST, nodes: list[ast.AST]) -> Iterator[ast.AST]:
    called = {called_name(node) for node in nodes if isinstance(node, ast.Call)}
    pending = [test]
    while pending:
        node = pending.pop()
        yield node
        for child in ast.iter_child_nodes(node):
            if is_uncalled_function(child, called):
                continue
            pending.append(child)


def is_uncalled_function(node: ast.AST, called: set[str]) -> bool:
    if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        return False
    return node.name not in called


def is_check(node: ast.AST) -> bool:
    if isinstance(node, ast.Assert):
        return True
    if isinstance(node, ast.With | ast.AsyncWith):
        return any(called_name(item.context_expr) in CHECKING_CONTEXTS for item in node.items)
    if isinstance(node, ast.Call):
        name = called_name(node)
        return name.startswith("assert") or name == "fail"
    return False


def called_name(node: ast.AST) -> str:
    if not isinstance(node, ast.Call):
        return ""
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return ""


def check_assert(node: ast.Assert) -> Iterator[tuple[int, str]]:
    if isinstance(node.test, ast.Constant) and node.test.value:
        yield node.lineno, "asserts a true constant, which always passes"
    if isinstance(node.test, ast.Compare) and len(node.test.comparators) == 1:
        left = ast.dump(node.test.left)
        if left == ast.dump(node.test.comparators[0]) and not has_call(node.test.left):
            yield node.lineno, "compares an expression with itself"


# Two calls written the same way may still differ, as in a check that a function
# gives the same answer twice.
def has_call(node: ast.expr) -> bool:
    return any(isinstance(child, ast.Call) for child in ast.walk(node))


def check_try(node: ast.Try) -> Iterator[tuple[int, str]]:
    for handler in node.handlers:
        if catches_everything(handler) and not reports_failure(handler):
            yield handler.lineno, "catches every exception without failing, so errors pass silently"


def catches_everything(handler: ast.ExceptHandler) -> bool:
    if handler.type is None:
        return True
    names = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    return any(isinstance(name, ast.Name) and name.id in BROAD_EXCEPTIONS for name in names)


def reports_failure(handler: ast.ExceptHandler) -> bool:
    nodes = [node for statement in handler.body for node in ast.walk(statement)]
    return any(isinstance(node, ast.Raise) or is_check(node) for node in nodes)


if __name__ == "__main__":
    sys.exit(main())
