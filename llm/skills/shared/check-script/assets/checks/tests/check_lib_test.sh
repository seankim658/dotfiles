#!/usr/bin/env bash
# Tests for scripts/checks/check_lib.sh. Each test builds a throwaway repository
# whose check.sh has steps that pass, or fail when named in BREAK.
set -uo pipefail

library="$(cd "$(dirname "$0")/.." && pwd -P)/check_lib.sh"
work="$(mktemp -d "${TMPDIR:-/tmp}"/check-lib-test.XXXXXX)" || exit 1
trap 'rm -rf "$work"' EXIT
failures=0
output=""
status=0

# new_repo builds a repository with two groups. The group app holds the packages
# alpha and beta, and the group site holds the one package site.
new_repo() {
    rm -rf "$work/repo"
    mkdir -p "$work/repo/scripts/checks" "$work/repo/packages/alpha" "$work/repo/packages/beta" "$work/repo/site"
    cd "$work/repo" || exit 1
    git init -q
    cp "$library" scripts/checks/check_lib.sh
    touch packages/alpha/manifest packages/beta/manifest site/manifest
    cat >scripts/check.sh <<'EOF'
set -uo pipefail
readonly PROJECT="demo"
readonly SCOPED_NOT_RUN="tests of the tools"
cd "$(dirname "$0")/.." || exit 1
source scripts/checks/check_lib.sh
step() {
    echo "ran $*"
    [[ " ${BREAK:-} " != *" $1 "* ]]
}
declare_packages() {
    package_group app "packages/*/manifest"
    package_group site "site/manifest"
}
run_checks() {
    if ((${#app_folders[@]} > 0)); then
        run_step lint "$narrowed_note" step lint "${app_folders[@]}"
    else
        skip_step lint "no app package was chosen" "$narrowed_note"
    fi
    run_step ratchet "$whole_note" step ratchet
    if run_step tests "$narrowed_note" step tests; then
        echo "3 passed" | indent
        run_step mutation "$diff_note" step mutation
    else
        skip_steps "needs a passing test run" "$diff_note" diff-coverage mutation
    fi
    if ((${#site_folders[@]} > 0)); then
        run_step site-lint "$narrowed_note" step site-lint "${site_folders[@]}"
    fi
}
check_main "$@"
EOF
}

run_check() {
    output="$(bash scripts/check.sh "$@" 2>&1)"
    status=$?
}

# expect NAME STATUS TEXT... passes when the status matches and every TEXT appears.
expect() {
    local name="$1" wanted_status="$2" text missing=""
    shift 2
    for text in "$@"; do
        [[ "$output" == *"$text"* ]] || missing="$text"
    done
    if [[ "$status" != "$wanted_status" || -n "$missing" ]]; then
        echo "FAIL  $name: wanted status $wanted_status and \"$missing\", got status $status"
        # shellcheck disable=SC2001
        echo "$output" | sed 's/^/      /'
        failures=$((failures + 1))
    else
        echo "PASS  $name"
    fi
}

# refuse NAME TEXT passes when TEXT does not appear.
refuse() {
    if [[ "$output" == *"$2"* ]]; then
        echo "FAIL  $1: did not want \"$2\""
        failures=$((failures + 1))
    else
        echo "PASS  $1"
    fi
}

new_repo
run_check
expect "a full run passes every step and gives every folder" 0 \
    "PASS  lint" "PASS  ratchet" "PASS  tests" "      3 passed" "PASS  mutation" \
    "PASS  site-lint" "All checks passed"
refuse "a full run prints no scoped banner" "SCOPED RUN"
refuse "a full run prints no scoped note" "[packages:"

new_repo
run_check
expect "a full run logs each step's output" 0 "Logs: "
log_dir="$(sed -n 's/^Logs: //p' <<<"$output")"
output="$(cat "$log_dir/lint.log" "$log_dir/site-lint.log")"
expect "a group's folders reach its steps" 0 "ran lint packages/alpha packages/beta" "ran site-lint site"

new_repo
BREAK="lint" run_check
expect "a failed step fails the run, and later steps still run" 1 "FAIL  lint" \
    "      ran lint" "PASS  site-lint" "Failed: lint"

new_repo
BREAK="tests" run_check
expect "skip_steps skips each step with its reason" 1 "FAIL  tests" \
    "SKIP  diff-coverage  needs a passing test run" "SKIP  mutation  needs a passing test run"

new_repo
run_check --packages alpha
expect "a scoped run marks its steps and ends with the banner" 0 \
    "PASS  lint  " "[packages: alpha]" "(whole repository)" \
    "All checks in this scoped run passed" "SCOPED RUN, not a full check" \
    "Covered: alpha" "Skipped: beta, site" "Not run: tests of the tools"
refuse "a scoped run leaves an unchosen group's folders empty" "site-lint"

new_repo
run_check --packages site,site
expect "a scoped run on one group empties the other, and drops repeats" 0 \
    "SKIP  lint  no app package was chosen" "PASS  site-lint" "Covered: site" \
    "Skipped: alpha, beta"

new_repo
CHECK_BASE_REF=no-such-ref run_check
expect "a missing base branch is named on diff steps" 0 "PASS  mutation" "(no no-such-ref, so all code)"

new_repo
run_check --help
expect "help prints and exits 0" 0 "usage: bash scripts/check.sh"

new_repo
run_check --packages nope
expect "an unknown package is a usage error" 2 "nope is not a package" "Packages: alpha, beta, site"

new_repo
run_check --packages=
expect "an empty package list is a usage error" 2 "--packages needs at least one package"

new_repo
run_check --packages alpha --packages beta
expect "a repeated option is a usage error" 2 "--packages is given twice"

new_repo
run_check --bogus
expect "an unknown option is a usage error" 2 "unknown option --bogus"

new_repo
mkdir -p packages/site && touch packages/site/manifest
run_check
expect "two packages with one name are refused" 2 "two packages are named site"

new_repo
rm site/manifest
run_check
expect "a group whose glob matches nothing is refused" 2 "no package manifest matches site/manifest"

new_repo
sed -i.bak 's/package_group site /package_group app /' scripts/check.sh
run_check
expect "a group declared twice is refused" 2 "the package group app is declared twice"

new_repo
sed -i.bak '/^declare_packages() {$/,/^}$/d' scripts/check.sh
sed -i.bak 's/app_folders\[@\]/app_folders[@]:-/g; s/site_folders\[@\]/site_folders[@]:-/g' scripts/check.sh
run_check --packages alpha
expect "a project without packages refuses --packages" 2 "this project names no packages"

if ((failures > 0)); then
    echo "$failures check library tests failed"
    exit 1
fi
echo "all check library tests passed"
