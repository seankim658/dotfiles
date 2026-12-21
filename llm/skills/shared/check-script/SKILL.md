---
name: "check-script"
description: Design and write a project's local check script (scripts/check.sh) that runs every linter, type checker, dependency, license and architecture check and the tests, with gates that judge whether the tests catch bugs, in any language, with Python and TypeScript references.
---

# Check script

A check script is the single command that tells a developer, or an agent, whether the repository is in a releasable state. It runs every check the project cares about, prints one line per step, keeps going after a failure so one run reports everything, and ends with a summary nobody can misread.

The design below comes from a production repository where agents and people both run the script many times a day. Every rule exists because skipping it caused a real problem, such as a scoped run being mistaken for a full pass, a missing data folder hiding inside a green test run, or a check that quietly rewrote a lock file.

## What is fixed and what is the project's

The skill fixes how a check reports. The project decides what a check runs.

| Fixed, copied as code                                              | The project's, written for each repository                        |
| ------------------------------------------------------------------ | ----------------------------------------------------------------- |
| Options, status words, step lines, the summary and exit codes      | Which steps exist and what they are called                        |
| Running a step, logging it, timing it and showing a failure's tail | The order of the steps                                            |
| Validating `--packages` and the scoped-run banner                  | How packages are laid out and grouped                             |
| The ratchet script and the service script                          | Which tools run, and how tests, coverage and mutation are invoked |
| The rules and the gates in this document                           | Anything unusual about the repository                             |

Do not bend a project to fit an example, and do not add a feature to the library for one project's shape. `check.sh` is ordinary bash that calls `run_step`. If the repository has a second language, a build step, or packages in three places, write that in `check.sh`.

## Files in this skill

| Skill file                              | Project file                             | Edit it?                                                               |
| --------------------------------------- | ---------------------------------------- | ---------------------------------------------------------------------- |
| `assets/check_lib.sh`                   | `scripts/checks/check_lib.sh`            | Never. Options, step runner, status words and summary                  |
| `assets/check.sh`                       | `scripts/check.sh`                       | Yes. A skeleton to write the project's packages, checks and steps into |
| `assets/test_service.sh`                | `scripts/checks/test_service.sh`         | Settings block only. Only when tests need a server                     |
| `assets/checks/ratchet.sh`              | `scripts/checks/ratchet.sh`              | Never                                                                  |
| `assets/checks/tests/ratchet_test.sh`   | `scripts/checks/tests/ratchet_test.sh`   | Never                                                                  |
| `assets/checks/tests/check_lib_test.sh` | `scripts/checks/tests/check_lib_test.sh` | Never. Tests of the library                                            |
| `assets/checks/python/`                 | `scripts/checks/`                        | Never. Python projects only, see `references/python.md`                |
| `references/python.md`                  | none                                     | Read it for Python code                                                |
| `references/typescript.md`              | none                                     | Read it for TypeScript code                                            |

Copy these files with `cp`. Never retype them. The output format lives in `check_lib.sh`, and copying it unchanged is what makes every project's check print the same lines and summary. If the library has a bug or lacks a reporting tool every project would want, change it in this skill and copy it again, and tell the user.

The references hold commands, config, pitfalls and one worked example each. The example was run against a sample project. It shows one way to write `check.sh` for one layout. Adapt it to the project, and prefer the project's own tools and scripts over the example's.

## How to use this skill

1. **Read the project first.** Find the languages, the build tools, how packages or modules are laid out, which linters and test runners are already configured, and whether tests need a service such as a database. Reuse the tools and config the project already has. Do not add a tool the project hasn't chosen without asking.
2. **Pick the steps.** Use the step catalog below. Drop steps that don't apply, and say which ones you dropped and why.
3. **Copy the files** in the table above.
4. **Write `check.sh`.** Name the packages, write one function per check, and list the steps in `run_checks` (see "Writing check.sh"). Read the reference for each language in the repository.
5. **Add the test quality gates.** Follow "Test quality gates" below. Start the ratchet record with each language's markers, then run `bash scripts/checks/ratchet.sh --update` once to record today's counts.
6. **Verify the script** (see "Verify before handing over").
7. **Document it.** The `--help` text is the main documentation. Add one line to the scripts README or the contributing guide pointing to it, and list the gate files in `CODEOWNERS` (see "Protect the bar").

## Writing check.sh

`check.sh` sets its settings, sources the library, defines two functions and calls `check_main "$@"`.

```bash
declare_packages() {
    package_group python "packages/*/*/pyproject.toml"
    package_group site "site/package.json"
}

run_checks() {
    run_step lint "$narrowed_note" lint "${python_folders[@]}"
    run_step ratchet "$whole_note" suppression_ratchet
    if run_step tests "$narrowed_note" run_tests "${python_folders[@]}"; then
        run_step mutation "$diff_note" mutation_test "${python_folders[@]}"
    else
        skip_steps "needs a passing test run" "$diff_note" mutation
    fi
}
```

**Packages.** `package_group NAME GLOB...` makes every folder that holds a matching manifest a package of the group, named after its folder. `--packages` takes those names, from every group, and the library refuses a name it doesn't know or a name two packages share. A group is a set of packages that share tools, so a repository with Python packages and a website declares two. A project with nothing to scope leaves `declare_packages` out.

**Folders.** For each group, `run_checks` reads the array `NAME_folders`. In a full run it holds every folder of the group. In a scoped run it holds only the chosen ones, and it is empty when none of the group's packages was chosen. An empty array is how a step learns it has nothing to do, so print `SKIP` with the reason.

**Steps.** `run_step NAME NOTE COMMAND...` runs one step and returns its status. `skip_step` and `skip_steps` print steps that had nothing to do. `indent` prints detail lines under a step. Everything else is plain bash, such as an `if` that skips the steps after a failed install.

**Notes.** End the line of a step narrowed to the chosen packages with `narrowed_note`, a step that still covers everything with `whole_note`, and a step that judges changed code with `diff_note`. They are empty in a full run.

The library's header lists every tool and variable.

### Output format

Every line starts with a fixed-width status word, so a person can scan it and a tool can parse it.

```
PASS  lint  1.84 s
PASS  format  0.41 s
FAIL  types  12.07 s
      src/orders/service.py:41: error: Argument 1 has incompatible type "str"
      ...last 60 lines of the step's log...
PASS  smells  0.08 s
PASS  ratchet  0.12 s
PASS  service  3.10 s
      started postgres:16 on 127.0.0.1:49213, removed when the check ends
PASS  tests  48.22 s
      912 passed, 14 skipped in 47.90s
      12 skipped: data/samples is missing, run scripts/fetch-samples.sh
      2 skipped: needs a GPU
PASS  diff-coverage  0.31 s
PASS  mutation  41.70 s

Total  108.03 s
Logs: /tmp/proj-check.Xa81f2
Failed: types
```

Status words are `PASS`, `FAIL`, `SKIP` (a step that had nothing to do, with the reason) and `NOTE` (something the reader must know, such as tests skipping because no server is available). The script exits 0 when every step passed, 1 when any failed and 2 on a usage error, so exit 2 never looks like a failed check.

## Rules the script follows

The library follows the ones it can. The rest are for the steps written in `check.sh`.

**Check, never change.** Every step only reads. Use the formatter's check mode, never its write mode. Run the package manager in its locked or frozen mode so a check can never rewrite the lock file. Send tool output such as coverage data into `log_dir`, not the tree. Fixing is a separate command the developer runs on purpose.

**Run every step.** A failed step records its name and the script carries on. One run should show every problem, not one per run. Skip a step only when it can't mean anything, such as the steps after a failed install, and print `SKIP` with the reason.

**Keep full logs, show a tail.** Each step's full output goes to a fresh `mktemp -d` folder named at the end. The terminal shows only the tail of failed steps.

**Time everything.** Each step line ends with its seconds, and the summary gives the total. Slow steps get noticed and fixed.

**Make scoped runs impossible to mistake for full ones.** A `--packages a,b` option narrows the per-package steps to those packages, for fast iteration. Then

- every narrowed step line ends with `[packages: a, b]`,
- steps that only make sense on the whole repo (architecture rules, license audit, smells, ratchet) still run whole and say `(whole repository)`,
- the summary says "All checks in this scoped run passed", never "All checks passed",
- the last lines are a `SCOPED RUN, not a full check` banner with the covered and skipped packages, and what a scoped run never runs, from the `SCOPED_NOT_RUN` setting.
  `--help` states plainly that packages depending on the named ones are not added, so a change to a shared package can break a dependent the scoped run never checked.

**Fail a full run when a required service is missing.** A full check with the database tests silently skipped is a false pass. So a full run fails the service step when no server is available. A scoped run may go without it, and prints a `NOTE` saying the tests that need it will skip. Source `scripts/checks/test_service.sh` in `check.sh` and call `run_service_step` before the tests.

**Surface skip reasons.** After the tests, group the runner's skip messages by reason, count them, and print most-frequent first. A green run with 400 skips for "data folder missing" is not the same as a green run.

**Opt into parallelism.** A `--parallel` flag runs tests with one worker per CPU. Keep it opt-in, because parallel output is harder to read and some machines have one CPU. Group tests so expensive fixtures are built once per worker (for example by module).

**Provision services safely.** `test_service.sh` uses the URL in an environment variable when one is set. Otherwise it starts one throwaway container for the whole run, shared by every test worker, listening only on `127.0.0.1`, on a port Docker picks, with a random password, data on tmpfs, and durability settings off. It removes the container on exit, waits for readiness with a timeout set by an environment variable, prints the container's last log lines if it never comes up, and tags a built image by a hash of its build folder. It is written for PostgreSQL. For another server, change its settings block, `docker run` arguments and `service_is_ready`.

**Need bash 4.4 or newer.** The library exits 2 on an older bash and says so. macOS ships bash 3.2 as `/bin/bash`, so a macOS developer installs a current one, for example with `brew install bash`, and runs the script with it. Empty arrays expand safely under `set -u` from bash 4.4 on.

**Never call a local pass release evidence.** `--help` says so. Release evidence comes from controlled CI.

## Test quality gates

Tests written by the same author as the code, person or agent, tend to test what the author already knows passes. A suite can also grow by volume, with many trivial tests that raise the pass count and catch nothing. The check script therefore judges the tests as well as running them. Four steps do this, and none of them counts tests.

**`smells` fails tests that check nothing.** A test with no assertion, an assertion on a constant (`assert True`), a comparison of an expression with itself, or a `try` block that swallows every exception passes whatever the code does. Use the ecosystem's lint rules first, then a helper for what they miss. Report every finding with its file and line. Where the linter's rules cover all of it, as ESLint's do for TypeScript, `lint` reports these and there is no separate `smells` step.

**`ratchet` keeps suppressions from growing quietly.** `ratchet.sh` counts every marker that switches a check off, such as lint ignores, type ignores, coverage and mutation pragmas, and skipped or expected-to-fail tests. The counts live in `scripts/checks/ratchet.tsv`, one line per marker with the git pathspecs to search. A marker is an extended regular expression matched without regard to case, so one line counts every spelling the tool accepts (`# noqa`, `#noqa`, `# NOQA`). Before recording a marker, check which spellings its tool honors, and escape literal dots and brackets. The step fails when a count differs from the record in either direction. A rise needs a deliberate `--update`, which shows up in review. A fall must be recorded too, so the freed slack can't be spent later. The script is language-neutral, and only the record names the language's markers. One record covers every language in the repository.

| Language        | Markers to record                                 |
| --------------- | ------------------------------------------------- |
| Python          | see `references/python.md`                        |
| TypeScript / JS | see `references/typescript.md`                    |
| Go              | `// *nolint`, `t\.Skip\(`                         |
| Rust            | `#\[allow\(`, `#\[ignore\]`, `#\[mutants::skip\]` |

Record config-level suppressions too, such as a linter's per-file ignores or a type checker's per-module overrides, with a pathspec that names the config file. They switch off more than any comment does.

**`diff-coverage` sets a floor on changed lines.** Judge only the lines changed since the base branch, so old untested code doesn't block new work and new code can't hide behind a high project average. `diff-cover` reads whether a line ran, not which of its branches ran, so an `if` whose false side no test takes still passes here. The mutation step catches that. Coverage shows that code ran under a test, not that a test checked it, so this step is a floor and never the main signal.

**`mutation` checks that the tests catch bugs.** A mutation tool makes small changes to the code, such as flipping `<` to `<=`, replacing a return value or deleting a call, and runs the tests against each change. A change no test notices survives. The step fails when the share of killed mutants in the changed files falls below `MUTATION_SCORE_MIN`, and lists every survivor so the author knows exactly which behaviour is untested. A changed file is judged as a whole, old code included, because mutation tools report by function and not by diff line. So a small edit to a poorly tested file fails until that file's tests improve, and a weak new function can hide behind a well tested file, which is the reason to keep the floor high. This is the gate that tests written only to pass can't satisfy. It is the slowest step, so it runs last and only on changed files. Run it over the whole codebase on a schedule in CI as well. A mutant no correct test can kill (an equivalent mutant) is marked with the tool's pragma, and the ratchet counts those pragmas. Mutants that make the code crash count as killed even by a test with no assertion, which is why `smells` runs too.

**Set the floors from today's code.** Before turning the gates on in an existing project, run mutation testing over all of it once, with `CHECK_BASE_REF=no-such-ref`. Old code usually has survivors, and a floor it can't meet fails the first edit to any old file. Pick a floor the code meets now, and raise it as the suite improves.

**The base branch.** The diff-based steps compare against `origin/main`, or `CHECK_BASE_REF` when set. When it can't be resolved, as in a new repository or a shallow clone, they judge all code instead and say so on their step line. Coverage then applies the floor to the project's total, which a small untested file can hide in, so treat a run without a base branch as weaker on new code, and make sure CI has one. CI must fetch the base branch, for example with `fetch-depth: 0`.

**Run the gates only after passing tests.** Coverage and mutation results mean nothing on a failing suite. When the tests fail, print `SKIP` for both with the reason "needs a passing test run".

**Protect the bar.** An agent under pressure to pass will lower the gate if it can. So the floors, the ratchet record, the check script, its helpers and the tool config are owned code.

- List them in `CODEOWNERS` so a change needs an owner's review.
- Have CI run the check as defined on the base branch, or fail a pull request that changes the gate and the code it judges together.
- Raise the floors as the suite improves. Never lower one to make a change pass.

**What the gates can't catch.** A test can kill every mutant and still encode the wrong requirement. Two habits close most of that gap, and belong in the project's contributing guide or agent instructions rather than the script. Write tests before the code, from the requirement, in a separate step or by a separate agent. Have a reviewer with fresh context look for behaviour the tests don't pin down. For pure functions with invariants, prefer property-based tests (Hypothesis, fast-check, proptest), which are much harder to write so they merely pass.

## Step catalog

Language-neutral steps, in the order they usually run. Fast, static steps go first so they report quickly.

| Step            | Purpose                                                                       | Notes                                                                                |
| --------------- | ----------------------------------------------------------------------------- | ------------------------------------------------------------------------------------ |
| `lint`          | Static rules and bug patterns                                                 | Concise, one-line-per-finding output                                                 |
| `format`        | Formatting is already applied                                                 | Check mode only                                                                      |
| `types`         | Type checking                                                                 | Strict mode. Some ecosystems justify two checkers that catch different things        |
| `deps`          | Every import is a declared dependency and every declared dependency is used   | Run per package, against that package's own manifest                                 |
| `check-tools`   | Tests of the check's own tools                                                | Full runs only                                                                       |
| service         | Provide servers the tests need                                                | See above                                                                            |
| `imports`       | Architecture rules, such as layers that may only import downward              | Whole repo. Generate the rules from declared metadata rather than hand-writing them  |
| `licenses`      | Every shipped (runtime) dependency carries an allowed license                 | Whole repo. Allow-list in config, never a deny-list. Leave dev-only dependencies out |
| `smells`        | Tests that check nothing                                                      | Whole repo                                                                           |
| `ratchet`       | Suppression markers never grow quietly                                        | Whole repo                                                                           |
| `tests`         | The test suite, writing coverage                                              | Strict config, warnings as errors, report skip reasons                               |
| `diff-coverage` | Changed lines run under a test                                                | After passing tests. A floor, not proof                                              |
| `mutation`      | The tests fail when a changed file is broken                                  | After passing tests. Slowest, so last                                                |
| project rules   | Checks specific to this repository, such as "released files are never edited" | Put each in `scripts/checks/` with its own tests                                     |

Tools by ecosystem, as a starting point. Prefer what the project already uses.

| Step          | Python                                    | TypeScript / JS                                                                                            | Go                                                         | Rust                                      |
| ------------- | ----------------------------------------- | ---------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------- | ----------------------------------------- |
| lint          | `ruff check`                              | `eslint`                                                                                                   | `golangci-lint run`                                        | `cargo clippy -- -D warnings`             |
| format        | `ruff format --check`                     | `prettier --check`                                                                                         | `gofmt -l` (fail if output)                                | `cargo fmt --check`                       |
| types         | `mypy --strict`, `pyright` strict         | `tsc --noEmit`                                                                                             | built into build                                           | built into build                          |
| deps          | `deptry`                                  | `knip` or `depcheck`                                                                                       | `go mod tidy -diff`                                        | `cargo machete`                           |
| imports       | `import-linter`                           | `dependency-cruiser`                                                                                       | `go-arch-lint`                                             | crate boundaries, `cargo deny` bans       |
| licenses      | `uv export` piped to a checker            | `pnpm licenses list --prod`                                                                                | `go-licenses check`                                        | `cargo deny check licenses`               |
| smells        | ruff `PT`, `B` plus `find_test_smells.py` | `eslint-plugin-jest` or `@vitest/eslint-plugin` (`expect-expect`, `no-disabled-tests`, `no-focused-tests`) | golangci-lint `testifylint`, `thelper`                     | a helper in Rust                          |
| tests         | `pytest` (`-n auto` with xdist)           | `vitest run` / `jest`                                                                                      | `go test ./...` (`-p`)                                     | `cargo test` / `cargo nextest`            |
| diff coverage | `pytest-cov` plus `diff-cover`            | lcov from `vitest --coverage` plus `diff-cover`                                                            | `go test -coverprofile`, `gocover-cobertura`, `diff-cover` | `cargo llvm-cov --lcov` plus `diff-cover` |
| mutation      | `mutmut` via `mutation_gate.py`           | `stryker run --mutate <changed files>`                                                                     | `gremlins unleash --diff`                                  | `cargo mutants --in-diff`                 |
| locked mode   | `uv run --locked`                         | `npm ci` / `pnpm --frozen-lockfile`                                                                        | `-mod=readonly`                                            | `--locked`                                |

Only the Python and TypeScript columns have been run. Treat the others as leads to check.

Write a language's helper only for what its tools can't do, and write it in that language, so a Go or Rust repo never needs Python to run its check. The one exception is `diff-cover`, a Python tool, because no other common tool judges coverage of a diff and it reads every format above. If the project won't take a Python dependency, ask before adding it, and otherwise fall back to the coverage tool's own total threshold and say the step judges the project's total, not the diff. Before relying on a mutation tool's diff option or score threshold, run it once on the project and confirm it fails on a surviving mutant.

## Repositories with more than one language

Nothing in the library knows a language, so a second one is more steps in `check.sh`.

- **Give each set of packages its own group.** A website in `site/` beside Python packages is a group with one package. A frontend with its own packages is a group with a glob. Two languages in one folder are two groups whose globs match different manifests.
- **Prefix the second language's steps**, as in `site-lint` and `site-tests`, so every step name is unique. Step names are also log file names.
- **Give each language its own tests, coverage and mutation steps.** Each language's gates depend only on its own tests.
- **Skip what was not chosen.** When a scoped run names none of a group's packages, print `SKIP` for that group's steps, or leave them out when the banner already lists the group as skipped.
- **Mind a nested folder.** A tool that runs inside `site/` names files from there, and git names them from the repository root. Add the folder to a coverage report's paths before `diff-cover` reads it, and strip it from the changed files a mutation tool is given. `references/typescript.md` shows both.
- **Keep one ratchet record.** Add each language's markers to it.

## Verify before handing over

A check script is code that decides whether other code ships, so test it as such. At minimum, run these and show the output.

1. `bash -n scripts/check.sh` and `shellcheck -x scripts/check.sh` if available, from the repo root.
2. `--help` prints and exits 0.
3. A bad option, an empty `--packages`, and an unknown package name each exit 2 with a useful message.
4. A full run on a clean tree ends in "All checks passed" and exits 0, and leaves `git status` unchanged.
5. Break one thing on purpose (an unformatted line, a failing test) and confirm that step prints `FAIL` with its tail, the later steps still run, and the exit status is 1. Then undo the break.
6. A scoped run shows the `[packages: ...]` notes and the `SCOPED RUN` banner, and runs no narrowed step on a package that was not chosen.
7. If there is a service step, a full run without Docker or a URL fails that step, and a scoped run prints the `NOTE`.
8. If there is more than one group, a scoped run on each group alone runs that group's steps and skips the other's.

Then check the test quality gates the same way, undoing each break afterwards.

9. A test with no assertion makes `smells` fail and names the test, or `lint` where the linter carries those rules.
10. One new lint-ignore marker makes `ratchet` fail and names the file, in each spelling the tool accepts, such as `#noqa` and `# NOQA`.
11. A new function with a test that calls it but checks too little makes `mutation` fail and list the surviving mutant.
12. `CHECK_BASE_REF=no-such-ref` makes `diff-coverage` and `mutation` say they judged all code.
13. A failing test makes `diff-coverage` and `mutation` print `SKIP` rather than `PASS`.

Add tests for any helper logic you wrote, such as a license checker or a contract generator, in `scripts/checks/tests/`.
