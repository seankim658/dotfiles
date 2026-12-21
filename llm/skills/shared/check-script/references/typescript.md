# TypeScript projects

The checks a TypeScript project runs, the config that makes each one strict, the pitfalls, and one worked example of `check.sh`. The commands assume pnpm, Vitest and tests in `*.test.ts` files beside the code. Every command here was run against a sample project, and each gate was broken on purpose to confirm it fails. Adapt them to the project's own tools, scripts and layout.

## Steps and commands

| Step | Full run | Scoped run | Why |
| --- | --- | --- | --- |
| `install` | `pnpm install --frozen-lockfile` | whole workspace | Fails when `pnpm-lock.yaml` does not match the manifests, and never rewrites it |
| `lint` | `eslint .` | same, on package folders | Type-aware strict rules, plus the rules for tests that check nothing |
| `format` | `prettier --check .` | same, on package folders | Check mode only |
| `types` | `tsc --noEmit --project .` | `tsc --noEmit --project <folder>` | Strict mode |
| `deps` | `knip` | `knip --workspace <folder>` | Unlisted and unused dependencies, unused files and unused exports |
| `imports` | `depcruise --config .dependency-cruiser.mjs packages` | whole workspace | No cycles, and no reaching into another package's folder |
| `licenses` | `pnpm licenses list --prod --json`, judged against an allow-list | whole workspace | Shipped dependencies only |
| `ratchet` | `bash scripts/checks/ratchet.sh` | whole workspace | Suppression counts match the record |
| `tests` | `vitest run --reporter=verbose --coverage` | same, on folders with tests | The verbose reporter prints each skipped test with its reason |
| `diff-coverage` | `diff-cover lcov.info --compare-branch <base>` | same, on package folders | Coverage of changed lines |
| `mutation` | `stryker run --mutate <changed files>` | same, chosen packages only | Stryker on changed files |

Notes on specific steps.

- **No `smells` step.** ESLint already runs the test rules, so `lint` reports a test that checks nothing. Vitest's `expect: { requireAssertions: true }` does the same at run time, and catches a test whose assertions sit on a path that never runs, so set it too. The rules catch a test with no `expect`, an `expect` with no matcher, an `expect` on a constant, an `expect` inside `try`, and a focused test. They can't see `expect(result).toBe(result)`. That test kills no mutant, so the mutation step fails it.
- **`install`** replaces the per-command locked mode other ecosystems have, since `pnpm exec` does not look at the lock file. With npm, use `npm ci`.
- **`types`** needs a `tsconfig.json` in every package, so a scoped run can check one package. The root `tsconfig.json` includes them all.
- **knip** flags a dev tool that only `check.sh` runs as unused, because it can't read shell. List those tools in `knip.json`.
- **Licenses.** `pnpm licenses` groups packages by license, and a small inline script refuses any group outside `ALLOWED_LICENSES`. An expression such as `(MIT OR Apache-2.0)` must be allowed as written. `license-checker` finds no packages in a pnpm workspace root, so it is not used.
- **Skip reasons.** Vitest shows a reason only for `context.skip("reason")`. `test.skip` and `test.skipIf` carry none and are grouped as "no reason given". Tests that need data or a service should skip through the context, with a reason that says how to get it.
- **Parallelism.** Vitest runs test files in parallel by default, so the check passes `--no-file-parallelism` unless `--parallel` is given.
- **diff-cover** is a Python tool, run at a pinned version with `uvx`, so the project takes no Python dependency but the machine needs `uv`. If that is not wanted, ask, and fall back to judging the total, which `total_coverage` in the example already does when there is no base branch.
- **Stryker** judges each changed file as a whole. It writes its sandbox to `.stryker-tmp/`, so add that to `.gitignore` and `.prettierignore`. Mark an equivalent mutant with `// Stryker disable next-line <Mutator>: reason`, which the ratchet counts.
- **typescript-eslint** supports a range of TypeScript versions. Check its peer range before upgrading TypeScript, since a newer major can install cleanly and then fail to lint.

## Tool config

Put strictness in config files, not in command-line flags, so editors and the script agree.

`tsconfig.base.json`

```json
{
  "compilerOptions": {
    "target": "ES2023",
    "module": "NodeNext",
    "moduleResolution": "NodeNext",
    "strict": true,
    "noUncheckedIndexedAccess": true,
    "exactOptionalPropertyTypes": true,
    "noImplicitOverride": true,
    "noFallthroughCasesInSwitch": true,
    "noPropertyAccessFromIndexSignature": true,
    "verbatimModuleSyntax": true,
    "allowImportingTsExtensions": false,
    "noEmit": true,
    "skipLibCheck": true
  }
}
```

`tsconfig.json` at the root

```json
{
  "extends": "./tsconfig.base.json",
  "include": ["packages/*/src", "*.ts"]
}
```

`tsconfig.json` in each package

```json
{
  "extends": "../../tsconfig.base.json",
  "include": ["src"]
}
```

`eslint.config.mjs`

```js
import js from "@eslint/js";
import vitest from "@vitest/eslint-plugin";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["**/node_modules", ".stryker-tmp"] },
  js.configs.recommended,
  ...tseslint.configs.strictTypeChecked,
  ...tseslint.configs.stylisticTypeChecked,
  {
    languageOptions: { parserOptions: { projectService: true } },
    linterOptions: { reportUnusedDisableDirectives: "error" },
  },
  // Tool config files are plain JavaScript that no tsconfig.json includes.
  { files: ["*.mjs"], ...tseslint.configs.disableTypeChecked },
  { files: ["*.mjs"], languageOptions: { globals: { process: "readonly" } } },
  {
    files: ["**/*.test.ts"],
    plugins: { vitest },
    rules: {
      ...vitest.configs.recommended.rules,
      "vitest/expect-expect": "error",
      "vitest/no-conditional-expect": "error",
      "vitest/no-focused-tests": "error",
      "vitest/no-standalone-expect": "error",
      "vitest/valid-expect": "error",
      "no-restricted-syntax": [
        "error",
        {
          selector:
            "CallExpression[callee.name='expect'][arguments.0.type='Literal']",
          message:
            "expect() on a constant always gives the same result, so it checks nothing.",
        },
        {
          selector:
            "TryStatement > BlockStatement.block CallExpression[callee.name='expect']",
          message:
            "A failed expect() inside try is caught with the error, so it checks nothing.",
        },
      ],
    },
  },
);
```

`vitest.config.ts`

```ts
import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    include: ["packages/*/src/**/*.test.ts"],
    passWithNoTests: false,
    expect: { requireAssertions: true },
    coverage: {
      provider: "v8",
      include: ["packages/*/src/**/*.ts"],
      exclude: ["**/*.test.ts"],
    },
  },
});
```

`stryker.config.mjs`

```js
// The floor comes from scripts/check.sh, so the gate has one place to read.
const minimum = Number(process.env.MUTATION_SCORE_MIN ?? 80);

export default {
  testRunner: "vitest",
  plugins: ["@stryker-mutator/vitest-runner"],
  mutate: ["packages/*/src/**/*.ts", "!**/*.test.ts"],
  coverageAnalysis: "perTest",
  reporters: ["clear-text"],
  thresholds: { high: minimum, low: minimum, break: minimum },
};
```

`knip.json`

```json
{
  "$schema": "https://unpkg.com/knip@6/schema.json",
  "ignoreDependencies": ["prettier", "dependency-cruiser"],
  "ignoreBinaries": ["depcruise"]
}
```

`.dependency-cruiser.mjs`

```js
/** @type {import('dependency-cruiser').IConfiguration} */
export default {
  forbidden: [
    {
      name: "no-circular",
      severity: "error",
      from: {},
      to: { circular: true },
    },
    {
      name: "no-reaching-into-another-package",
      comment:
        "Import another package by its name, never by a relative path into its folder.",
      severity: "error",
      from: { path: "^packages/([^/]+)/" },
      to: { path: "^packages/([^/]+)/", pathNot: "^packages/$1/" },
    },
    {
      name: "no-test-code-in-shipped-code",
      severity: "error",
      from: { pathNot: "\\.test\\.ts$" },
      to: { path: "\\.test\\.ts$" },
    },
  ],
  options: {
    doNotFollow: { path: "node_modules" },
    tsPreCompilationDeps: true,
    tsConfig: { fileName: "tsconfig.json" },
  },
};
```

Why these settings.

- `strictTypeChecked` bans `any`, non-null assertions, floating promises and unsafe member access, which are the usual ways generated code gets past `tsc`.
- `reportUnusedDisableDirectives` makes a stale `eslint-disable` an error, so the ratchet count can fall.
- The compiler options past `strict` catch what `strict` leaves, such as an unchecked array index.
- `coverage.include` counts files no test imports, so an untested new module has coverage data and fails.
- `passWithNoTests: false` makes a run that finds no test fail.
- `requireAssertions` fails a test that finishes without one assertion having run.
- The dependency-cruiser rules are a starting point. Add layer rules for the project's own architecture.

Dev tools (typescript, eslint, @eslint/js, typescript-eslint, @vitest/eslint-plugin, prettier, knip, vitest, @vitest/coverage-v8, @stryker-mutator/core, @stryker-mutator/vitest-runner, dependency-cruiser) go in the root `devDependencies`, never in a shipped package's dependencies.

## Frameworks and nested folders

The commands above are for plain TypeScript. A project built on a framework already has its own, and those win.

- **Use the project's scripts.** If `package.json` has `lint`, `check` and `test` scripts, run them with `pnpm run`. A Svelte project checks types with `svelte-check`, which reads `.svelte` files and `tsc` does not.
- **Gate what has tests.** Where only the TypeScript modules have tests and components have none, limit `coverage.include` and Stryker's `mutate` to those modules, and say so in a comment. A changed component is then outside the coverage and mutation gates.
- **Name tool config files so the linter can read them.** A type-aware ESLint config rejects a file no `tsconfig.json` includes. Either add `stryker.config.js` to the `include` list, or turn type-aware rules off for config files as the config above does.
- **Static mutants are slow.** A mutant in module-level code, such as a table of constants, runs every test. Stryker's `ignoreStatic` skips them, at the cost of not judging that code.

When the project sits in a folder of its own, such as `site/` in a Python repository, declare it as a group of its own (`package_group site "site/package.json"`), prefix its steps with `site-`, and mind three things.

```bash
# The tools run from inside the folder.
in_site() { (cd "$SITE_DIR" && pnpm "$@"); }

site_run_test_command() { in_site exec vitest run "$@"; }

# vitest names files from inside the site, and git names them from the repository
# root, so the report's paths gain the site's folder before diff-cover reads them.
site_diff_coverage() {
    local report="$log_dir/site-lcov.info"
    sed "s|^SF:|SF:$SITE_DIR/|" "$log_dir/site-coverage/lcov.info" >"$report" || return 1
    "${DIFF_COVER[@]}" "$report" --compare-branch "$base_commit" --include-untracked \
        --fail-under "$DIFF_COVERAGE_MIN" --include "$SITE_DIR/**"
}

# Stryker takes paths from inside the folder too.
site_changed_sources() {
    {
        git diff --name-only --diff-filter=d "$base_commit" -- "$SITE_DIR/src"
        git ls-files --others --exclude-standard -- "$SITE_DIR/src"
    } | grep -E '\.ts$' | grep -v -E '\.(test|spec|d)\.ts$' |
        sed "s|^$SITE_DIR/||" | sort -u | paste -s -d , -
}
```

In a Python repository, run diff-cover through the project's own environment (`uv run --locked diff-cover`) in place of `uvx`.

## Ratchet record

Start `scripts/checks/ratchet.tsv` with these markers, then run `bash scripts/checks/ratchet.sh --update` once to record today's counts.

```
# count	pathspecs	marker
0	*.ts *.tsx *.mts *.cts *.js *.mjs *.cjs	eslint-disable
0	*.ts *.tsx *.mts *.cts	@ts-(ignore|expect-error|nocheck)
0	*.ts *.tsx *.mts *.cts	(v8|c8|istanbul) +ignore
0	*.ts *.tsx *.mts *.cts	Stryker +disable
0	*.test.ts *.test.tsx	\.(skip|todo|only|fails|runIf)
0	*eslint.config.*	['"]off['"]
0	*tsconfig*.json	: *false
```

The fields are separated by tabs.

- The test marker line searches only test files, since shipped code may call a method named `skip`. It also counts `skipIf` and `context.skip(`.
- The last two lines count config-level suppressions, which are a rule set to `"off"` in the ESLint config and a compiler option set to `false`. The first update records the options the base config sets to `false` on purpose.

## Worked example

This is the `check.sh` of a sample pnpm workspace with packages in `packages/<name>`. It was run and each gate was broken on purpose. It is one way to write the file, not a template. A project with other tools, scripts or steps writes its own.

Two settings join the settings block.

```bash
# Licenses a runtime dependency may carry, separated by semicolons.
readonly ALLOWED_LICENSES="MIT;ISC;Apache-2.0;BSD-2-Clause;BSD-3-Clause"
# diff-cover is a Python tool, run at a pinned version without installing it.
readonly DIFF_COVER=(uvx diff-cover@12.0.0)
```

The rest of the file, from `declare_packages` down.

```bash
# ---- packages ---------------------------------------------------------------
declare_packages() {
    package_group ts "packages/*/package.json"
}

# ---- checks -----------------------------------------------------------------
# Fails when pnpm-lock.yaml does not match the manifests, and never rewrites it.
install() { pnpm install --frozen-lockfile --prefer-offline; }

lint() { pnpm exec eslint "$@"; }
format_check() { pnpm exec prettier --check "$@"; }

# A full run passes ".", which checks the root tsconfig.json. It includes every
# package, and each package's own tsconfig.json narrows a scoped run to it.
type_check() {
    local status=0 project
    for project in "$@"; do
        pnpm exec tsc --noEmit --project "$project" || status=1
    done
    return "$status"
}

# knip reads every package.json itself, so a full run needs no folders.
dependency_check() {
    local status=0 package
    if ((scoped == 0)); then
        pnpm exec knip --no-progress
        return
    fi
    for package in "$@"; do
        echo "== $package"
        pnpm exec knip --no-progress --workspace "$package" || status=1
    done
    return "$status"
}

import_contracts() { pnpm exec depcruise --config .dependency-cruiser.mjs packages; }

# Only runtime dependencies ship, so --prod leaves devDependencies out. A license
# expression such as "(MIT OR Apache-2.0)" must be allowed as written.
licenses() {
    local report="$log_dir/licenses.json"
    pnpm licenses list --prod --json >"$report" || return 1
    node -e '
        const text = require("node:fs").readFileSync(process.argv[1], "utf8");
        const found = text.trim().startsWith("{") ? JSON.parse(text) : {};
        const allowed = new Set(process.argv[2].split(";"));
        let refused = 0;
        for (const [license, packages] of Object.entries(found)) {
            if (allowed.has(license)) continue;
            for (const item of packages) {
                console.log(`${item.name}@${item.versions.join(",")}: ${license} is not an allowed license`);
                refused += 1;
            }
        }
        console.log(`${refused} runtime dependencies carry a license outside ${[...allowed].join(", ")}`);
        process.exit(refused === 0 ? 0 : 1);
    ' "$report" "$ALLOWED_LICENSES"
}

suppression_ratchet() { bash scripts/checks/ratchet.sh; }
check_tool_tests() {
    bash scripts/checks/tests/ratchet_test.sh && bash scripts/checks/tests/check_lib_test.sh
}

has_test_files() {
    [[ -n "$(find "$1" -name '*.test.ts' -not -path '*/node_modules/*' | head -n 1)" ]]
}

run_test_command() { pnpm exec vitest run "$@"; }

# vitest ends with a block of lines, and the test counts are on the "Tests" one.
test_summary() { grep -E '^ +Tests +[0-9]' "$1" | tail -n 1 | sed 's/^ *Tests *//'; }

# Reads the verbose reporter's lines for skipped tests, such as
# " ↓ path > name [reason]". A reason comes from context.skip("reason").
skip_reasons() {
    awk '/^ +↓ / {
        reason = "no reason given, pass one to context.skip()"
        if (match($0, /\[[^]]*\]$/)) reason = substr($0, RSTART + 1, RLENGTH - 2)
        count[reason] += 1
    }
    /^ +□ / { count["todo test with no body"] += 1 }
    END { for (reason in count) printf "%d\t%s\n", count[reason], reason }' "$1" |
        sort -t "$(printf '\t')" -k1,1nr -k2 |
        awk -F '\t' '{ printf "      %d skipped: %s\n", $1, $2 }'
}

# A full run judges all changed code. A scoped run judges only the chosen
# packages. Without a base commit every line counts, so the total must reach the
# floor.
diff_coverage() {
    local report="$log_dir/coverage/lcov.info" folder globs=() prefixes=""
    for folder in "$@"; do
        ((scoped == 1)) || continue
        globs+=("$folder/**")
        prefixes+="${prefixes:+|}$folder/"
    done
    if [[ -z "$base_commit" ]]; then
        total_coverage "$report" "$prefixes"
        return
    fi
    if ((${#globs[@]} > 0)); then
        globs=(--include "${globs[@]}")
    fi
    "${DIFF_COVER[@]}" "$report" --compare-branch "$base_commit" --include-untracked \
        --fail-under "$DIFF_COVERAGE_MIN" "${globs[@]}"
}

# total_coverage REPORT PREFIXES judges the line coverage of every file whose path
# starts with one of PREFIXES, separated by |, or of every file when it is empty.
total_coverage() {
    awk -F '[:,]' -v prefixes="$2" -v minimum="$DIFF_COVERAGE_MIN" '
        $1 == "SF" { counted = (prefixes == "" || $2 ~ "^(" prefixes ")") }
        $1 == "DA" && counted { lines += 1; hit += ($3 > 0) }
        END {
            percent = (lines == 0) ? 100 : 100 * hit / lines
            printf "line coverage %.1f%% (%d of %d lines), minimum %d%%\n", percent, hit, lines, minimum
            exit (percent >= minimum) ? 0 : 1
        }' "$1"
}

# Prints the source files changed since base_commit in the folders given,
# separated by commas, leaving out tests and type declarations.
changed_sources() {
    {
        git diff --name-only --diff-filter=d "$base_commit" -- "$@"
        git ls-files --others --exclude-standard -- "$@"
    } | grep -E '\.tsx?$' | grep -v -E '\.(test|d)\.tsx?$' | sort -u | paste -s -d , -
}

# Stryker fails below thresholds.break, which stryker.config.mjs reads from
# MUTATION_SCORE_MIN, and its clear-text report lists every survivor.
mutation_test() {
    local files=""
    if [[ -n "$base_commit" ]]; then
        files="$(changed_sources "$@")"
        if [[ -z "$files" ]]; then
            echo "no changed source files, nothing to mutate"
            return 0
        fi
    elif ((scoped == 1)); then
        files="$(printf '%s/src/**/*.ts,' "$@")!**/*.test.ts"
    fi
    export MUTATION_SCORE_MIN
    if [[ -n "$files" ]]; then
        pnpm exec stryker run --mutate "$files"
    else
        pnpm exec stryker run
    fi
}

# ---- steps ------------------------------------------------------------------
# The tests, then the steps that judge them, which mean nothing unless the tests
# passed. A scoped run tests only the chosen packages that have tests.
run_test_steps() {
    local options=(--reporter=verbose --coverage --coverage.reporter=lcov) paths=() folder
    # Coverage data stays in the log folder, so a check never writes into the tree.
    options+=("--coverage.reportsDirectory=$log_dir/coverage")
    # vitest runs test files in parallel unless told not to.
    ((parallel == 1)) || options+=(--no-file-parallelism)
    for folder in "${ts_folders[@]}"; do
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
    test_summary "$log_dir/tests.log" | indent
    skip_reasons "$log_dir/tests.log"
    run_step diff-coverage "$diff_note" diff_coverage "${ts_folders[@]}"
    run_step mutation "$diff_note" mutation_test "${ts_folders[@]}"
}

run_checks() {
    # Tools that take paths get "." in a full run and the chosen folders in a scoped one.
    local paths=(.)
    ((scoped == 0)) || paths=("${ts_folders[@]}")
    run_step install "$whole_note" install
    run_step lint "$narrowed_note" lint "${paths[@]}"
    run_step format "$narrowed_note" format_check "${paths[@]}"
    run_step types "$narrowed_note" type_check "${paths[@]}"
    run_step deps "$narrowed_note" dependency_check "${ts_folders[@]}"
    # The tests of the check tools run only in a full check.
    if ((scoped == 0)); then
        run_step check-tools "" check_tool_tests
    fi
    run_step imports "$whole_note" import_contracts
    run_step licenses "$whole_note" licenses
    run_step ratchet "$whole_note" suppression_ratchet
    run_test_steps
}
```
