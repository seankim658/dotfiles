#!/usr/bin/env bash
# Check that the count of each suppression marker matches its record.
#
# A suppression marker switches a check off, such as a lint ignore, a type ignore
# or a skipped test. Each line of the record names a count, the git pathspecs to
# search (separated by spaces) and the marker, separated by tabs.
#
#   3	*.py	# *noqa
#   0	*.ts *.tsx	@ts-ignore
#
# Lines starting with # are comments. A marker is an extended regular expression,
# matched without regard to case, so one line counts every spelling a tool
# accepts, such as "# noqa", "#noqa" and "# NOQA". Escape a literal dot or bracket,
# as in pytest\.skip\(. Every occurrence counts. Tracked and untracked files
# count, ignored files and the record itself do not.
#
# The check fails when any count differs from the record, in either direction. A
# rise must be recorded on purpose, so it shows in review. A fall must be recorded
# too, so the slack cannot be spent later. With --update the record is rewritten
# with the counts found, which only a developer runs. Exits 1 on a mismatch and 2
# on a usage or record error.
set -uo pipefail

usage() {
    echo "usage: bash scripts/checks/ratchet.sh [--update] [--record PATH]"
}

usage_error() {
    echo "ratchet.sh: $1" >&2
    usage >&2
    exit 2
}

record="$(dirname "$0")/ratchet.tsv"
update=0
while (($# > 0)); do
    case "$1" in
    -h | --help)
        usage
        exit 0
        ;;
    --update) update=1 ;;
    --record)
        (($# > 1)) || usage_error "--record needs a path."
        record="$2"
        shift
        ;;
    *) usage_error "unknown option $1." ;;
    esac
    shift
done

[[ -f "$record" ]] || usage_error "the record $record does not exist. Create it with one line per marker."
record="$(cd "$(dirname "$record")" && pwd -P)/${record##*/}"
root="$(git rev-parse --show-toplevel 2>/dev/null)" || usage_error "this is not a git repository."
cd "$root" || exit 2
root="$(pwd -P)"
record_in_repo="${record#"$root"/}"

# matching_files PATHSPECS... prints, one per line, the tracked and untracked files
# the pathspecs match, leaving out the record.
matching_files() {
    local file
    git ls-files --cached --others --exclude-standard -- "$@" | while IFS= read -r file; do
        [[ -f "$file" && "$file" != "$record_in_repo" ]] && echo "$file"
    done
}

# count_marker MARKER PATHSPECS... prints the number of times MARKER occurs.
count_marker() {
    local marker="$1"
    shift
    matching_files "$@" | while IFS= read -r file; do
        grep -o -i -E -e "$marker" -- "$file" || true
    done | wc -l | tr -d ' '
}

# files_with_marker MARKER PATHSPECS... prints "count file" for each file with MARKER.
files_with_marker() {
    local marker="$1" file found
    shift
    matching_files "$@" | while IFS= read -r file; do
        found="$(grep -o -i -E -e "$marker" -- "$file" | wc -l | tr -d ' ')"
        ((found > 0)) && echo "        $found  $file"
    done
}

tab="$(printf '\t')"
mismatches=0
line_number=0
updated=""
while IFS= read -r line || [[ -n "$line" ]]; do
    line_number=$((line_number + 1))
    if [[ -z "$line" || "$line" == \#* ]]; then
        updated+="$line"$'\n'
        continue
    fi
    IFS="$tab" read -r recorded pathspecs marker extra <<<"$line"
    if [[ ! "$recorded" =~ ^[0-9]+$ || -z "${pathspecs:-}" || -z "${marker:-}" || -n "${extra:-}" ]]; then
        usage_error "line $line_number of $record must be a count, pathspecs and a marker, separated by tabs."
    fi
    # grep exits 2 on an expression it cannot read, and 1 when nothing matches.
    grep -q -i -E -e "$marker" </dev/null 2>/dev/null
    if (($? == 2)); then
        usage_error "line $line_number of $record holds a marker that is not a valid regular expression: $marker"
    fi
    # Pathspecs such as *.py are for git, so the shell must not expand them.
    set -f
    # shellcheck disable=SC2086
    found="$(count_marker "$marker" $pathspecs)"
    set +f
    updated+="$found$tab$pathspecs$tab$marker"$'\n'
    ((found == recorded)) && continue
    mismatches=$((mismatches + 1))
    echo "$marker  recorded $recorded, found $found  ($pathspecs)"
    if ((found > recorded)); then
        set -f
        # shellcheck disable=SC2086
        files_with_marker "$marker" $pathspecs
        set +f
    fi
done <"$record"

if ((update == 1)); then
    printf '%s' "$updated" >"$record"
    echo "updated $record"
    exit 0
fi
if ((mismatches > 0)); then
    echo
    echo "$mismatches marker counts differ from $record."
    echo "Remove the new markers, or record the counts on purpose with"
    echo "bash scripts/checks/ratchet.sh --update, so the change shows in review."
    exit 1
fi
echo "every marker count matches $record"
