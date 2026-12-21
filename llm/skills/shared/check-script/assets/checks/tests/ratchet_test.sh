#!/usr/bin/env bash
# Tests for scripts/checks/ratchet.sh. Each test builds a throwaway git repository.
set -uo pipefail

ratchet_source="$(cd "$(dirname "$0")/.." && pwd -P)/ratchet.sh"
work="$(mktemp -d "${TMPDIR:-/tmp}"/ratchet-test.XXXXXX)" || exit 1
trap 'rm -rf "$work"' EXIT
failures=0
output=""
status=0

# new_repo builds a repository with one marker in a nested file and one in an
# ignored file, and a record that matches it.
new_repo() {
    rm -rf "$work/repo"
    mkdir -p "$work/repo/src/app" "$work/repo/scripts/checks" "$work/repo/build"
    cd "$work/repo" || exit 1
    git init -q
    cp "$ratchet_source" scripts/checks/ratchet.sh
    printf 'build/\n' >.gitignore
    printf 'import os  # noqa: F401\n' >src/app/main.py
    printf 'import sys  # noqa: F401\n' >build/generated.py
    printf '# count\tpathspecs\tmarker\n1\t*.py\t# noqa\n' >scripts/checks/ratchet.tsv
    git add -A
}

run_ratchet() {
    output="$(bash scripts/checks/ratchet.sh "$@" 2>&1)"
    status=$?
}

expect() {
    local name="$1" wanted_status="$2" wanted_text="$3"
    if [[ "$status" != "$wanted_status" || "$output" != *"$wanted_text"* ]]; then
        echo "FAIL  $name: wanted status $wanted_status and \"$wanted_text\", got status $status"
        # shellcheck disable=SC2001
        echo "$output" | sed 's/^/      /'
        failures=$((failures + 1))
    else
        echo "PASS  $name"
    fi
}

new_repo
run_ratchet
expect "matching counts pass, ignoring ignored files" 0 "every marker count matches"

new_repo
printf 'x = 1  # noqa\ny = 2  # noqa\n' >src/app/new.py
run_ratchet
expect "an untracked file with new markers fails and is named" 1 "2  src/app/new.py"

new_repo
printf 'import os\n' >src/app/main.py
run_ratchet
expect "a removed marker fails until recorded" 1 "recorded 1, found 0"

new_repo
printf 'x = 1  # noqa\n' >>src/app/main.py
run_ratchet --update
expect "update records the counts found" 0 "updated"
run_ratchet
expect "the updated record passes" 0 "every marker count matches"

new_repo
printf 'z = 3  # noqa\n' >root.py
printf '2\t*.py\t# noqa\n' >scripts/checks/ratchet.tsv
run_ratchet
expect "pathspecs reach nested files, not only the shell's glob" 0 "every marker count matches"

new_repo
printf '1\t*.py\n' >scripts/checks/ratchet.tsv
run_ratchet
expect "a record line without a marker is a record error" 2 "line 1"

new_repo
run_ratchet --record missing.tsv
expect "a missing record is a usage error" 2 "does not exist"

new_repo
printf 'import re  #noqa\nimport ast  # NOQA: F401\nimport sys  # ruff: noqa\n' >src/app/new.py
printf '1\t*.py\t# *(ruff: *)?noqa\n' >scripts/checks/ratchet.tsv
run_ratchet
expect "every spelling of a marker counts" 1 "recorded 1, found 4"

new_repo
printf 'pytestXskip(1)\npytest.skip("later")\n' >src/app/new.py
printf '1\t*.py\tpytest\\.skip\\(\n' >scripts/checks/ratchet.tsv
run_ratchet
expect "an escaped dot matches only a dot" 0 "every marker count matches"

new_repo
printf 'x = 1  # noqa  # noqa\n' >src/app/new.py
run_ratchet
expect "the per-file count counts occurrences, not lines" 1 "2  src/app/new.py"

new_repo
printf '0\t*.py\tskip(\n' >scripts/checks/ratchet.tsv
run_ratchet
expect "a marker that is not a regular expression is a record error" 2 "not a valid regular expression"

if ((failures > 0)); then
    echo "$failures ratchet tests failed"
    exit 1
fi
echo "all ratchet tests passed"
