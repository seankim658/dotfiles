"""Run mutmut on a package's changed modules and fail when too few mutants are caught.

A mutant counts as caught when the tests killed it or timed out on it. Survived,
suspicious, untested and unchecked mutants count as missed, and each is listed.
Skipped mutants count as neither. Without --base every module of the package is
mutated. Run from the repository root, since changes are read from git there.
"""

import argparse
import re
import shutil
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

CAUGHT = frozenset({"killed", "timeout"})
NOT_COUNTED = frozenset({"skipped"})
RESULT_LINE = re.compile(r"^\s*(?P<name>\S+): (?P<status>.+?)\s*$")


@dataclass(frozen=True)
class Mutant:
    name: str
    status: str


@dataclass(frozen=True)
class Score:
    caught: int
    counted: int
    missed: list[Mutant]

    @property
    def percent(self) -> float:
        return 100.0 if self.counted == 0 else 100.0 * self.caught / self.counted


def main() -> int:
    arguments = parse_arguments()
    package = PurePosixPath(arguments.package)
    files = changed_files(package / arguments.source, arguments.base)
    modules = module_names(files, package / arguments.source)
    if not modules:
        print(f"no changed modules in {package}, nothing to mutate")
        return 0
    mutmut = shutil.which("mutmut")
    if mutmut is None:
        print("mutmut is not installed. Add it to the dev dependency group.")
        return 1
    print(f"mutating {len(modules)} modules: {', '.join(modules)}")
    if not run_mutmut(mutmut, Path(package), modules):
        return 1
    results = read_results(mutmut, Path(package))
    score = score_mutants(mutants_in(results, modules))
    report(score, arguments.minimum)
    return 0 if score.percent >= arguments.minimum else 1


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run mutmut on changed modules and judge the score."
    )
    parser.add_argument(
        "--package", required=True, help="the package folder, from the repository root"
    )
    parser.add_argument(
        "--base", default="", help="the commit changes are measured from, or empty for all code"
    )
    parser.add_argument(
        "--minimum", type=float, required=True, help="the lowest passing score, in percent"
    )
    parser.add_argument("--source", default="src", help="the source folder inside the package")
    return parser.parse_args()


def changed_files(source: PurePosixPath, base: str) -> list[str]:
    if base:
        changed = git_lines("diff", "--name-only", "--diff-filter=d", base, "--", str(source))
    else:
        changed = git_lines("ls-files", "--", str(source))
    untracked = git_lines("ls-files", "--others", "--exclude-standard", "--", str(source))
    return sorted(set(changed) | set(untracked))


def git_lines(*arguments: str) -> list[str]:
    completed = subprocess.run(["git", *arguments], capture_output=True, text=True, check=True)
    return [line for line in completed.stdout.splitlines() if line]


def module_names(files: Iterable[str], source: PurePosixPath) -> list[str]:
    modules: set[str] = set()
    for file in files:
        path = PurePosixPath(file)
        if path.suffix != ".py" or is_test_code(path):
            continue
        parts = list(path.relative_to(source).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        if parts:
            modules.add(".".join(parts))
    return sorted(modules)


def is_test_code(path: PurePosixPath) -> bool:
    name = path.name
    in_tests = "tests" in path.parts or "test" in path.parts
    return (
        in_tests or name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py"
    )


def run_mutmut(mutmut: str, package: Path, modules: list[str]) -> bool:
    patterns = [f"{module}.x*" for module in modules]
    completed = subprocess.run([mutmut, "run", *patterns], cwd=package, check=False)
    if completed.returncode != 0:
        print(f"mutmut run exited {completed.returncode}, so no score was taken")
        return False
    return True


def read_results(mutmut: str, package: Path) -> list[Mutant]:
    completed = subprocess.run(
        [mutmut, "results", "--all", "true"],
        cwd=package,
        capture_output=True,
        text=True,
        check=True,
    )
    return parse_results(completed.stdout)


def parse_results(text: str) -> list[Mutant]:
    mutants: list[Mutant] = []
    for line in text.splitlines():
        match = RESULT_LINE.match(line)
        if match:
            mutants.append(Mutant(match["name"], match["status"]))
    return mutants


# mutmut's glob demo.x* also matches a module named demo.xml, so names are matched
# on the exact module before the function part.
def mutants_in(mutants: Iterable[Mutant], modules: Iterable[str]) -> list[Mutant]:
    prefixes = tuple(
        prefix for module in modules for prefix in (f"{module}.x_", f"{module}.x\u01c1")
    )
    return [mutant for mutant in mutants if mutant.name.startswith(prefixes)]


def score_mutants(mutants: Iterable[Mutant]) -> Score:
    counted = [mutant for mutant in mutants if mutant.status not in NOT_COUNTED]
    missed = [mutant for mutant in counted if mutant.status not in CAUGHT]
    return Score(caught=len(counted) - len(missed), counted=len(counted), missed=missed)


def report(score: Score, minimum: float) -> None:
    caught = f"{score.caught} of {score.counted} caught"
    print(f"mutation score {score.percent:.1f}% ({caught}), minimum {minimum:g}%")
    for mutant in score.missed:
        print(f"  {mutant.status:<12} {mutant.name}  (mutmut show {mutant.name})")


if __name__ == "__main__":
    sys.exit(main())
