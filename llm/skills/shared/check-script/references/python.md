# Python projects

The checks a Python project runs, the config that makes each one strict, the helpers to copy or write, the pitfalls, and one worked example of `check.sh`. The commands assume uv. Adapt them to the project's own tools and layout.

## Steps and commands

Every command runs through `uv run --locked`, so the lock file is never rewritten and a stale lock fails the check instead of being silently fixed.

| Step | Full run | Scoped run | Why |
| --- | --- | --- | --- |
| `lint` | `ruff check --output-format concise .` | same, on package folders | Bug patterns, security rules, import order, modern syntax |
| `format` | `ruff format --check .` | same, on package folders | Check mode only |
| `mypy` | `mypy` (paths from config) | `mypy <folders>` | Strict mode. Catches things pyright misses, and runs plugins such as pydantic's |
| `pyright` | `pyright` (paths from config) | `pyright <folders>` | Strict mode. Better inference and unknown-type reporting than mypy. Running both is worth the seconds |
| `deptry` | `deptry src` inside each package folder | same, chosen packages only | Each package's imports match its own declared dependencies. A root-level run can't see per-package mistakes |
| `imports` | `lint-imports --config <generated>` | whole workspace | Layer rules between packages |
| `licenses` | `uv export ... \| python scripts/checks/license_check.py` | whole workspace | Shipped dependencies only |
| `smells` | `python scripts/checks/find_test_smells.py` | whole workspace | Tests that check nothing |
| `ratchet` | `bash scripts/checks/ratchet.sh` | whole workspace | Suppression counts match the record |
| `service` | provide a server (`assets/test_service.sh`) | optional, with a NOTE | Only when tests need one |
| `tests` | `pytest -q -rs --cov` | `pytest -q -rs --cov <folders with tests>` | `-rs` prints each skip reason, which the summary groups |
| `diff-coverage` | `diff-cover coverage.xml --compare-branch <base>` | same, on package folders | Coverage of changed lines |
| `mutation` | `mutation_gate.py` for each package | same, chosen packages only | mutmut on changed modules |

With `--parallel`, add `-n auto --dist loadscope` (pytest-xdist). `loadscope` keeps each module on one worker, so module-scoped fixtures are built once. pytest-cov combines the workers' coverage itself.

Notes on specific steps.

- **deptry** reads the `pyproject.toml` in its working directory, so `cd` into each package. Exclude test folders that live under `src` (`--extend-exclude '.*/tests/'`), since they never ship and may import test tools.
- **Licenses.** Export only runtime dependencies, and leave the workspace's own packages out:
  `uv export --locked --all-packages --no-default-groups --no-emit-workspace --no-hashes --no-header --no-annotate`.
- **Dev tools** (ruff, mypy, pyright, deptry, import-linter, pytest, pytest-xdist, pytest-cov, diff-cover, mutmut, hypothesis) go in the root `[dependency-groups] dev`, never in a shipped package's dependencies.
- **`py.typed`.** Each package ships an empty `src/<name>/py.typed`, so strict pyright reads its types when another package or a test imports it.
- **Pin uv itself** with `[tool.uv] required-version`, so every machine resolves the same way.
- **mutmut** runs inside each package folder, so each package configures it in its own `pyproject.toml`.
  ```toml
  [tool.mutmut]
  source_paths = ["src"]
  # Without it pytest falls back to the root testpaths, finds none from the
  # package folder, and the warning fails the run under filterwarnings = error.
  pytest_add_cli_args_test_selection = ["tests"]
  ```
  mutmut copies the code into a `mutants/` folder there, so add `mutants/` to `.gitignore`. Mark an equivalent mutant's line with `# pragma: no mutate`, which the ratchet counts. A typical one is `value < low` becoming `value <= low` in a clamp, where both return `low` when the two are equal.
- **mutmut runs a copy of the tests one folder deeper**, in `mutants/tests`. A test that reaches a repository file by counting folders, as in `Path(__file__).parents[4]`, breaks there, and the step fails before any mutant runs. Find the repository root by a marker instead, such as the first parent that holds `uv.lock`. Files beside the test, as in `Path(__file__).parent / "fixtures"`, are copied with it and still work.
- **`mutants/` holds a copy of the package, its `pyproject.toml` included.** A project helper that walks the tree, such as the import contract generator, must skip it.
- **Expect old survivors.** A changed file is judged as a whole, so the first edit to an old module can fail on mutants that survived before the gate existed. Run the gate over every package once, and set `MUTATION_SCORE_MIN` to a floor the code meets today.
- **Crashing mutants count as killed.** A test that only calls the code with no assertion still kills mutants that make it raise. That is why the `smells` step exists, and why the mutation floor alone is not enough.

## Tool config

Put strictness in `pyproject.toml`, not in command-line flags, so editors and the script agree.

```toml
[tool.ruff]
target-version = "py312"
line-length = 100
# A bare name matches the folder at any depth, the repo root included.
extend-exclude = ["mutants"]
# The check tools import each other as top-level modules.
src = [".", "scripts/checks"]

[tool.ruff.lint]
select = [
    "E", "W", "F", "I", "N", "UP", "B", "A", "C4", "S",
    "SIM", "PT", "PTH", "T20", "ERA", "RUF",
]

[tool.ruff.lint.per-file-ignores]
# pytest reports through assert, and tests run tools by absolute path.
"**/tests/**" = ["S101", "S603"]
# The check tools exist to run other tools and print what they found.
"scripts/checks/**" = ["S603", "S607", "T201"]

[tool.mypy]
python_version = "3.12"
strict = true
files = ["packages", "scripts"]   # add "conftest.py" if the repo root has one
exclude = ["(^|/)mutants/"]

[tool.pyright]
pythonVersion = "3.12"
typeCheckingMode = "strict"
include = ["packages", "scripts"]   # add "conftest.py" if the repo root has one
exclude = ["**/mutants"]
extraPaths = ["scripts/checks"]
venvPath = "."
venv = ".venv"

# Paths relative to the repo root, so diff-cover can match them to git's diff.
[tool.coverage.run]
branch = true
relative_files = true
source = ["."]
omit = ["*/tests/*", ".venv/*", "*/mutants/*", "*/node_modules/*"]

[tool.coverage.report]
# Count files no test imports. Without it coverage skips folders that have no
# __init__.py, such as packages/ in a src layout, so an untested new module
# would have no coverage data and pass.
include_namespace_packages = true

[tool.pytest]   # [tool.pytest.ini_options] before pytest 9
testpaths = ["packages", "scripts"]
pythonpath = ["scripts/checks"]
norecursedirs = ["mutants", ".*"]
addopts = ["--import-mode=importlib", "--strict-markers", "--strict-config", "-ra"]
xfail_strict = true
filterwarnings = ["error"]
markers = [
    "postgres: uses a PostgreSQL server, named by MYAPP_TEST_POSTGRES_URL",
]
```

Why these settings.

- The ruff rule set adds bugbear (`B`), security (`S`), pathlib (`PTH`), no stray prints (`T20`) and no commented-out code (`ERA`) to the defaults. `PT` and `B` also catch `assert False`, pointless comparisons and overly broad `pytest.raises`.
- `--strict-markers` and `--strict-config` turn typos in markers and config into errors.
- `filterwarnings = ["error"]` makes deprecations fail now instead of breaking an upgrade later.
- `xfail_strict` makes an expected failure that starts passing fail, so stale `xfail` marks get removed.
- `--import-mode=importlib` lets test files in different packages share names. `pythonpath` lets the check tools' tests import them.
- Include `scripts` in type checking and tests. The check tooling is code too.
- Every tool skips `mutants/`, mutmut's working copy.

Tests that need data or a service should skip with a reason that says how to get it, such as `data/samples is missing, run scripts/fetch-samples.sh`. The skip summary then tells the reader exactly what to do.

## Helpers

Copy these from the skill unchanged, with their tests. They fit pytest and mutmut. `find_test_smells.py` reads pytest's naming, and `mutation_gate.py` runs mutmut on a package with a `src` folder (or the folder `--source` names). A project on another test runner or mutation tool leaves them out and writes its own step, keeping the same rules, which are to report every finding with its file and line, judge only changed files, fail below the floor and list every survivor.

| Skill file | Project file | What it does |
| --- | --- | --- |
| `assets/checks/python/find_test_smells.py` | `scripts/checks/find_test_smells.py` | Reports tests with no check, true-constant asserts, self-comparisons and handlers that swallow every exception |
| `assets/checks/python/mutation_gate.py` | `scripts/checks/mutation_gate.py` | Runs mutmut on a package's changed modules and fails below a score, listing every missed mutant |
| `assets/checks/python/tests/*.py` | `scripts/checks/tests/` | Their tests, run by the full check's pytest |

`find_test_smells.py` counts a test as checking something when it has an `assert`, a `pytest.raises`, `pytest.warns` or `assertRaises` block, a call to a name starting with `assert`, or a `pytest.fail` call. A test that only calls a project helper such as `check_invoice(...)` is reported, so name such helpers `assert_...`.

A test whose whole point is that a call raises nothing has no assertion to make. Wrap the call in `with does_not_raise():`, the name pytest's documentation gives `contextlib.nullcontext`, and the helper counts it. That states the intent where a reviewer can see it.

```python
from contextlib import nullcontext as does_not_raise


def test_delete_of_a_missing_key_is_not_an_error(store: ObjectStore) -> None:
    with does_not_raise():
        store.delete("never/stored")
```

A comparison of an expression with itself is reported only when it holds no call. `assert draw(seed=7) == draw(seed=7)` checks that a function gives the same answer twice, so it passes.

Write these two per project, in Python, type checked like the rest of the code, with tests in `scripts/checks/tests/`.

**`import_contracts.py`.** Generates the import-linter config instead of hand-writing it. The root `pyproject.toml` lists the architecture layers in order (lowest first), each with a peer rule (`independent` means peers never import each other, `acyclic` means peers may import a declared dependency as long as there is no cycle). Each package names its layer in its own `pyproject.toml`. The script refuses, before writing anything, a package with no layer, a package outside `packages/<layer>/<name>`, or a cycle among declared dependencies, reporting every problem and not only the first. It can also add a contract that keeps I/O modules (`os`, `pathlib`, `http`, database drivers) out of pure layers. `check.sh` writes the generated file into the log folder and runs `lint-imports` on it.

**`license_check.py`.** Reads the pinned runtime dependencies from standard input and each one's license from its installed metadata. Rules worth keeping:
- an allow-list of SPDX IDs in `[tool.<project>.licenses] allowed`, never a deny-list, and no copyleft entries if the project ships closed or permissive code,
- every license in an expression must be allowed, so `MIT OR GPL-3.0-only` is refused,
- exceptions after `WITH` need their own allow-list,
- a package whose metadata gives no SPDX license needs a reviewed entry naming the version it was read from, so an upgrade forces another review,
- code a wheel bundles from other projects (shared libraries, SBOMs) needs a bundled entry, since package metadata only covers the package's own code.

## Ratchet record

Start `scripts/checks/ratchet.tsv` with these markers, then run `bash scripts/checks/ratchet.sh --update` once to record today's counts.

```
# count	pathspecs	marker
0	*.py	# *((ruff|flake8): *)?noqa
0	*.py	# *type: *ignore
0	*.py	# *pyright:
0	*.py	# *pragma[: ]? *no *cover
0	*.py	# *pragma[: ]? *no *mutate
0	*.py	mark\.skip
0	*.py	mark\.xfail
0	*.py	pytest\.skip\(
0	*.py	importorskip\(
0	*.py	unittest\.skip
0	*pyproject.toml	ignore_errors
0	*pyproject.toml	^"[^"]+" *= *\[
```

The fields are separated by tabs. Each marker is a regular expression matched without regard to case, because the tools accept `#noqa`, `# NOQA` and `# type:ignore` as readily as the usual spellings.

- `# *pyright:` counts every pyright comment, since `# pyright: basic` at the top of a file loosens the whole file.
- `mark\.skip` also counts `skipif`, and matches `@mark.skip` after `from pytest import mark`. The copied helper tests hold three such marks (they skip when mutmut is missing), so the first update records them.
- The two `pyproject.toml` lines count config-level suppressions, in every package's file as well as the root's. `ignore_errors` is a mypy override. The last line counts entries with a quoted key and a list value, which is the shape of ruff's `per-file-ignores`, so the two entries in the config above are recorded by the first update. Add a line for any other setting the project could use to switch a check off.

## Worked example

This is the `check.sh` of a sample uv workspace with packages in `packages/<layer>/<name>`, from `declare_packages` down. It was run and each gate was broken on purpose. It is one way to write the file, not a template. A single-package repo names its one package with `package_group python "pyproject.toml"`, and a project with other tools or steps writes its own.

```bash
# ---- packages ---------------------------------------------------------------
declare_packages() {
    package_group python "packages/*/*/pyproject.toml"
}

# ---- checks -----------------------------------------------------------------
lint() { uv run --locked ruff check --output-format concise "$@"; }
format_check() { uv run --locked ruff format --check "$@"; }

# A full run passes ".", which means "use the configured paths".
type_check_mypy() {
    if [[ "$*" == "." ]]; then uv run --locked mypy; else uv run --locked mypy "$@"; fi
}
type_check_pyright() {
    if [[ "$*" == "." ]]; then uv run --locked pyright; else uv run --locked pyright "$@"; fi
}

# deptry reads the pyproject.toml in its working directory, so it runs inside
# each package and checks that package against its own dependencies.
dependency_check() {
    local status=0 package
    for package in "$@"; do
        echo "== $package"
        (cd "$package" && uv run --locked deptry src --extend-exclude '.*/tests/') || status=1
    done
    return "$status"
}

# With no folder named, it searches the whole repository, skipping hidden folders,
# node_modules and mutants.
test_smells() { uv run --locked python scripts/checks/find_test_smells.py; }
suppression_ratchet() { bash scripts/checks/ratchet.sh; }
check_tool_tests() {
    bash scripts/checks/tests/ratchet_test.sh && bash scripts/checks/tests/check_lib_test.sh
}

has_test_files() {
    [[ -n "$(find "$1" -name 'test_*.py' -not -path '*/__pycache__/*' -not -path '*/mutants/*' | head -n 1)" ]]
}

run_test_command() { uv run --locked pytest "$@"; }

# Reads pytest's -rs lines, such as "SKIPPED [3] path: reason".
skip_reasons() {
    awk 'match($0, /^SKIPPED \[[0-9]+\] [^ ]+: /) {
        count[substr($0, RLENGTH + 1)] += substr($0, 10) + 0
    }
    END { for (reason in count) printf "%d\t%s\n", count[reason], reason }' "$1" |
        sort -t "$(printf '\t')" -k1,1nr -k2 |
        awk -F '\t' '{ printf "      %d skipped: %s\n", $1, $2 }'
}

# A full run judges all changed code, the check tools included. A scoped run judges
# only the chosen packages. Without a base commit every line counts, so the whole
# report must reach the floor.
diff_coverage() {
    local folder globs=() diff_options=() report_options=() patterns=""
    for folder in "$@"; do
        ((scoped == 1)) && [[ "$folder" != "." ]] || continue
        globs+=("$folder/**")
        patterns+="${patterns:+,}$folder/*"
    done
    # diff-cover takes every glob after one --include, and coverage a comma list.
    [[ -z "$patterns" ]] || diff_options=(--include "${globs[@]}")
    [[ -z "$patterns" ]] || report_options=(--include "$patterns")
    if [[ -z "$base_commit" ]]; then
        uv run --locked coverage report --fail-under "$DIFF_COVERAGE_MIN" "${report_options[@]}"
        return
    fi
    uv run --locked diff-cover "$log_dir/coverage.xml" --compare-branch "$base_commit" \
        --include-untracked --fail-under "$DIFF_COVERAGE_MIN" "${diff_options[@]}"
}

mutation_test() {
    local status=0 folder
    for folder in "$@"; do
        echo "== $folder"
        uv run --locked python scripts/checks/mutation_gate.py --package "$folder" \
            --base "$base_commit" --minimum "$MUTATION_SCORE_MIN" || status=1
    done
    return "$status"
}

# ---- steps ------------------------------------------------------------------
# The tests, then the steps that judge them, which mean nothing unless the tests
# passed. A scoped run tests only the chosen packages that have tests.
run_test_steps() {
    local options=(-q -rs --cov "--cov-report=xml:$log_dir/coverage.xml") paths=() folder
    # Coverage data stays in the log folder, so a check never writes into the tree.
    export COVERAGE_FILE="$log_dir/coverage.data"
    ((parallel == 0)) || options+=(-n auto --dist loadscope)
    for folder in "${python_folders[@]}"; do
        ((scoped == 1)) && has_test_files "$folder" && paths+=("$folder")
    done
    if ((scoped == 1 && ${#paths[@]} == 0)); then
        skip_steps "none of the chosen packages has a test file" "$narrowed_note" \
            tests diff-coverage mutation
        return
    fi
    if ! run_step tests "$narrowed_note" run_test_command "${options[@]}" "${paths[@]}"; then
        skip_steps "needs a passing test run" "$diff_note" diff-coverage mutation
        return
    fi
    tail -n 1 "$log_dir/tests.log" | indent
    skip_reasons "$log_dir/tests.log"
    run_step diff-coverage "$diff_note" diff_coverage "${python_folders[@]}"
    run_step mutation "$diff_note" mutation_test "${python_folders[@]}"
}

run_checks() {
    # Tools that take paths get "." in a full run and the chosen folders in a scoped one.
    local paths=(.)
    ((scoped == 0)) || paths=("${python_folders[@]}")
    run_step lint "$narrowed_note" lint "${paths[@]}"
    run_step format "$narrowed_note" format_check "${paths[@]}"
    run_step mypy "$narrowed_note" type_check_mypy "${paths[@]}"
    run_step pyright "$narrowed_note" type_check_pyright "${paths[@]}"
    run_step deps "$narrowed_note" dependency_check "${python_folders[@]}"
    # The tests of the check tools run only in a full check.
    if ((scoped == 0)); then
        run_step check-tools "" check_tool_tests
    fi
    run_step smells "$whole_note" test_smells
    run_step ratchet "$whole_note" suppression_ratchet
    run_test_steps
}
```

Add `imports` and `licenses` steps once the two project helpers above exist.

```bash
import_contracts() {
    local contracts="$log_dir/importlinter.ini"
    uv run --locked python scripts/checks/import_contracts.py "$contracts" &&
        uv run --locked lint-imports --config "$contracts"
}

# Only runtime dependencies ship, so dependency groups are left out.
licenses() {
    uv export --locked --all-packages --no-default-groups --no-emit-workspace \
        --no-hashes --no-header --no-annotate |
        uv run --locked python scripts/checks/license_check.py
}
```

If the database tests use an environment variable the test fixtures read, name it after the project (`MYAPP_TEST_POSTGRES_URL`) and use the SQLAlchemy driver form the code expects, such as `postgresql+psycopg://`. Mark every test that needs the server with a marker the fixture adds, so none goes unmarked.
