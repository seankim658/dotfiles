import textwrap
from pathlib import Path

import pytest

from find_test_smells import check_file, find_test_files, main


def findings_for(tmp_path: Path, source: str) -> list[str]:
    path = tmp_path / "test_sample.py"
    path.write_text(textwrap.dedent(source))
    return [finding.message for finding in check_file(path)]


def test_test_without_any_check_is_reported(tmp_path: Path) -> None:
    messages = findings_for(tmp_path, "def test_runs():\n    compute()\n")

    assert messages == ["test_runs checks nothing: it has no assert, raises block or assert call"]


@pytest.mark.parametrize(
    "body",
    [
        "assert compute() == 3",
        "with pytest.raises(ValueError):\n        compute()",
        "mock.assert_called_once_with(1)",
        "numpy.testing.assert_allclose(compute(), 1.0)",
        "self.assertEqual(compute(), 3)",
        "if compute():\n        pytest.fail('should be empty')",
        "with does_not_raise():\n        compute()",
    ],
)
def test_each_kind_of_check_counts(tmp_path: Path, body: str) -> None:
    messages = findings_for(tmp_path, f"def test_checks(self):\n    {body}\n")

    assert messages == []


def test_true_constant_assert_is_reported(tmp_path: Path) -> None:
    messages = findings_for(tmp_path, "def test_passes():\n    compute()\n    assert True\n")

    assert messages == ["asserts a true constant, which always passes"]


def test_self_comparison_is_reported(tmp_path: Path) -> None:
    messages = findings_for(
        tmp_path, "def test_same():\n    result = compute()\n    assert result == result\n"
    )

    assert messages == ["compares an expression with itself"]


def test_same_call_made_twice_is_not_a_self_comparison(tmp_path: Path) -> None:
    messages = findings_for(tmp_path, "def test_stable():\n    assert draw(7) == draw(7)\n")

    assert messages == []


@pytest.mark.parametrize("caught", ["", " Exception", " (ValueError, BaseException)"])
def test_handler_that_swallows_everything_is_reported(tmp_path: Path, caught: str) -> None:
    source = f"""
        def test_quiet():
            try:
                assert compute() == 3
            except{caught}:
                pass
    """

    messages = findings_for(tmp_path, source)

    assert messages == ["catches every exception without failing, so errors pass silently"]


def test_handler_that_fails_the_test_is_allowed(tmp_path: Path) -> None:
    source = """
        def test_loud():
            try:
                assert compute() == 3
            except Exception as error:
                pytest.fail(f"compute raised {error}")
    """

    assert findings_for(tmp_path, source) == []


def test_narrow_handler_is_allowed(tmp_path: Path) -> None:
    source = """
        def test_narrow():
            try:
                assert compute() == 3
            except KeyError:
                pass
    """

    assert findings_for(tmp_path, source) == []


def test_only_test_functions_and_test_class_methods_are_checked(tmp_path: Path) -> None:
    source = """
        def helper():
            compute()

        class TestThing:
            def test_method(self):
                compute()

        class Helper:
            def test_not_collected(self):
                compute()
    """

    messages = findings_for(tmp_path, source)

    assert messages == ["test_method checks nothing: it has no assert, raises block or assert call"]


def test_unittest_class_is_checked_whatever_its_name(tmp_path: Path) -> None:
    source = """
        class OrderCases(unittest.TestCase):
            def test_runs(self):
                compute()
    """

    messages = findings_for(tmp_path, source)

    assert messages == ["test_runs checks nothing: it has no assert, raises block or assert call"]


def test_assert_in_a_nested_function_never_called_is_no_check(tmp_path: Path) -> None:
    source = """
        def test_runs():
            compute()

            def unused():
                assert compute() == 3
    """

    messages = findings_for(tmp_path, source)

    assert messages == ["test_runs checks nothing: it has no assert, raises block or assert call"]


def test_assert_in_a_nested_function_the_test_calls_counts(tmp_path: Path) -> None:
    source = """
        def test_checks():
            def check(value):
                assert value == 3

            check(compute())
    """

    assert findings_for(tmp_path, source) == []


def test_unparsable_file_is_reported(tmp_path: Path) -> None:
    messages = findings_for(tmp_path, "def test_broken(:\n")

    assert len(messages) == 1
    assert messages[0].startswith("cannot parse")


def test_search_skips_hidden_and_generated_folders(tmp_path: Path) -> None:
    for folder in ["src/tests", ".venv/lib", "mutants/src", "node_modules/pkg"]:
        (tmp_path / folder).mkdir(parents=True)
        (tmp_path / folder / "test_a.py").write_text("")
    (tmp_path / "src/tests/helpers.py").write_text("")
    (tmp_path / "src/tests/thing_test.py").write_text("")

    found = sorted(path.relative_to(tmp_path).as_posix() for path in find_test_files(tmp_path))

    assert found == ["src/tests/test_a.py", "src/tests/thing_test.py"]


def test_main_exits_1_and_prints_each_finding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "test_bad.py").write_text("def test_bad():\n    assert True\n")
    monkeypatch.setattr("sys.argv", ["find_test_smells.py", str(tmp_path)])

    status = main()

    output = capsys.readouterr().out
    assert status == 1
    assert "test_bad.py:2: asserts a true constant" in output


def test_main_exits_0_on_clean_tests(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "test_good.py").write_text("def test_good():\n    assert compute() == 3\n")
    monkeypatch.setattr("sys.argv", ["find_test_smells.py", str(tmp_path)])

    assert main() == 0
    assert "no findings in 1 test files" in capsys.readouterr().out


def test_main_refuses_a_missing_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.argv", ["find_test_smells.py", str(tmp_path / "packages")])

    assert main() == 2
    assert "no such folder or file" in capsys.readouterr().out
