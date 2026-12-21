import shutil
import subprocess
import textwrap
from pathlib import Path, PurePosixPath

import pytest

from mutation_gate import Mutant, main, module_names, mutants_in, parse_results, score_mutants

Capture = pytest.CaptureFixture[str]


def test_changed_files_become_module_names_without_tests() -> None:
    files = [
        "pkg/src/shop/__init__.py",
        "pkg/src/shop/orders/service.py",
        "pkg/src/shop/orders/README.md",
        "pkg/src/shop/tests/test_service.py",
        "pkg/src/shop/conftest.py",
        "pkg/src/shop/pricing_test.py",
    ]

    modules = module_names(files, PurePosixPath("pkg/src"))

    assert modules == ["shop", "shop.orders.service"]


def test_results_are_parsed_and_noise_ignored() -> None:
    text = "mutmut 3\n    shop.x_total__mutmut_1: killed\n    shop.x_total__mutmut_2: no tests\n"

    assert parse_results(text) == [
        Mutant("shop.x_total__mutmut_1", "killed"),
        Mutant("shop.x_total__mutmut_2", "no tests"),
    ]


def test_only_mutants_of_named_modules_are_kept() -> None:
    mutants = [
        Mutant("shop.x_total__mutmut_1", "killed"),
        Mutant("shop.x\u01c1Cart\u01c1add__mutmut_1", "survived"),
        Mutant("shop.xml.x_parse__mutmut_1", "survived"),
        Mutant("shopping.x_list__mutmut_1", "survived"),
    ]

    kept = mutants_in(mutants, ["shop"])

    assert [mutant.name for mutant in kept] == [
        "shop.x_total__mutmut_1",
        "shop.x\u01c1Cart\u01c1add__mutmut_1",
    ]


def test_score_counts_timeouts_as_caught_and_ignores_skipped() -> None:
    mutants = [
        Mutant("a", "killed"),
        Mutant("b", "timeout"),
        Mutant("c", "survived"),
        Mutant("d", "no tests"),
        Mutant("e", "skipped"),
    ]

    score = score_mutants(mutants)

    assert (score.caught, score.counted) == (2, 4)
    assert score.percent == 50.0
    assert [mutant.name for mutant in score.missed] == ["c", "d"]


def test_no_mutants_scores_full_marks() -> None:
    assert score_mutants([]).percent == 100.0


def git(repo: Path, *arguments: str) -> None:
    subprocess.run(["git", *arguments], cwd=repo, check=True, capture_output=True)


def make_repo(tmp_path: Path) -> Path:
    package = tmp_path / "pkg"
    (package / "src" / "calc").mkdir(parents=True)
    (package / "tests").mkdir()
    (package / "pyproject.toml").write_text('[tool.mutmut]\nsource_paths = ["src"]\n')
    (package / "src" / "calc" / "__init__.py").write_text("")
    (package / "src" / "calc" / "steady.py").write_text("def double(x):\n    return x * 2\n")
    (package / "tests" / "test_calc.py").write_text(
        textwrap.dedent("""
            from calc.ops import clamp
            from calc.steady import double

            def test_double():
                assert double(2) == 4

            def test_clamp_runs():
                clamp(5, 0, 10)
        """)
    )
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", "-A")
    git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
    ops = "def clamp(x, low, high):\n    if x < low:\n        return low\n    return min(x, high)\n"
    (package / "src" / "calc" / "ops.py").write_text(ops)
    return tmp_path


# The gate runs in this process, so coverage sees it. mutmut's own output goes
# straight to the terminal's file descriptors, so only the gate's report is read.
def run_gate(
    repo: Path, base: str, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> tuple[int, str]:
    monkeypatch.chdir(repo)
    arguments = ["mutation_gate.py", "--package", "pkg", "--base", base, "--minimum", "90"]
    monkeypatch.setattr("sys.argv", arguments)
    status = main()
    return status, capsys.readouterr().out


@pytest.mark.skipif(shutil.which("mutmut") is None, reason="mutmut is not installed")
def test_weak_test_of_changed_code_fails_and_names_survivors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    repo = make_repo(tmp_path)

    status, output = run_gate(repo, "HEAD", monkeypatch, capsys)

    assert status == 1, output
    assert "mutating 1 modules: calc.ops" in output
    assert "survived" in output
    assert "mutmut show calc.ops.x_clamp__mutmut_" in output


@pytest.mark.skipif(shutil.which("mutmut") is None, reason="mutmut is not installed")
def test_unchanged_package_passes_without_running_mutmut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    repo = make_repo(tmp_path)
    (repo / "pkg" / "src" / "calc" / "ops.py").unlink()

    status, output = run_gate(repo, "HEAD", monkeypatch, capsys)

    assert status == 0
    assert "no changed modules in pkg" in output


@pytest.mark.skipif(shutil.which("mutmut") is None, reason="mutmut is not installed")
def test_without_a_base_every_module_is_mutated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    repo = make_repo(tmp_path)

    status, output = run_gate(repo, "", monkeypatch, capsys)

    assert "mutating 3 modules: calc, calc.ops, calc.steady" in output
    assert status == 1


def find_nothing(_name: str) -> None:
    return None


def test_missing_mutmut_fails_with_a_hint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    repo = make_repo(tmp_path)
    monkeypatch.setattr("shutil.which", find_nothing)

    status, output = run_gate(repo, "HEAD", monkeypatch, capsys)

    assert status == 1
    assert "mutmut is not installed" in output
