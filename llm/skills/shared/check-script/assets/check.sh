#!/usr/bin/env bash
# Run every check on the whole repository, or on chosen packages. Run with --help
# for usage.
#
# Skeleton. Set the settings, name the packages, write one function per check and
# list the steps in run_checks, then remove this paragraph. The options, the
# output format and the summary live in scripts/checks/check_lib.sh, which is
# never edited here. What runs, and in what order, is this file's to decide.
set -uo pipefail

# ---- settings ---------------------------------------------------------------
# Name used for the log folder.
readonly PROJECT="myproject"
# Floors for the test quality gates. Raise them as the suite improves. Lowering
# one needs an owner's review.
readonly DIFF_COVERAGE_MIN=90
readonly MUTATION_SCORE_MIN=80
# What a scoped run never runs, named in its closing banner.
readonly SCOPED_NOT_RUN="tests of scripts/checks"
# -----------------------------------------------------------------------------

cd "$(dirname "$0")/.." || exit 1
# shellcheck source=scripts/checks/check_lib.sh
source scripts/checks/check_lib.sh

# ---- packages ---------------------------------------------------------------
# FILL IN: one package_group line for each set of packages that share tools. Each
# package is a folder holding a manifest the glob matches, and --packages names it
# by that folder. run_checks reads a group's folders from NAME_folders.
declare_packages() {
    package_group main "packages/*/manifest"
}

# ---- checks -----------------------------------------------------------------
# FILL IN: one function per check, each taking the paths to check.

suppression_ratchet() { bash scripts/checks/ratchet.sh; }
check_tool_tests() {
    bash scripts/checks/tests/ratchet_test.sh && bash scripts/checks/tests/check_lib_test.sh
}

# ---- steps ------------------------------------------------------------------
# FILL IN: the steps, fast and static first, tests next, and the steps that judge
# the tests last, skipped unless the tests passed. End a narrowed step's line
# with narrowed_note and a whole-repository step's line with whole_note.
run_checks() {
    run_step fill-in "" not_filled_in
    if ((scoped == 0)); then
        run_step check-tools "" check_tool_tests
    fi
    run_step ratchet "$whole_note" suppression_ratchet
}

check_main "$@"
