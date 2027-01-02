#!/usr/bin/env bash
# Stop hook: run Ruff and all tests when Claude finishes, if a project file changed.
#
# Exit code 2 sends the problem to Claude, which gets one automatic chance to fix it. If the
# check then fails again, exit code 1 shows the problem to the user only, so it cannot loop.

cd "$CLAUDE_PROJECT_DIR" || exit 1
python="${HOOK_PYTHON:-.venv312/Scripts/python.exe}"
state_file=".claude/hooks/.last_checked"
processes=4 # the suite takes about 45 seconds in one process

event=$(cat)
problems=""

# Name, size and modified time of every file that git does not ignore. Markdown in the main
# folder (README.md, CLAUDE.md) is left out, because no test reads it.
state=$(git ls-files -z --cached --others --exclude-standard |
    xargs -0 stat -c '%n|%s|%y' 2>/dev/null | grep -v '^[^/]*\.md|' | sort | sha256sum)
[ "$state" = "$(cat "$state_file" 2>/dev/null)" ] && exit 0

output=$(mktemp -d)
trap 'rm -rf "$output"' EXIT

"$python" -m ruff check . >"$output/ruff" 2>&1 || problems="ruff"

# Run the test files in a few groups at the same time.
tests=(tests/test_*.py)
pids=()
for ((group = 0; group < processes; group++)); do
    files=()
    for ((i = group; i < ${#tests[@]}; i += processes)); do files+=("${tests[i]}"); done
    [ ${#files[@]} -eq 0 ] && continue
    "$python" -m pytest -q --tb=short -p no:cacheprovider "${files[@]}" >"$output/tests$group" 2>&1 &
    pids[group]=$!
done
for group in "${!pids[@]}"; do
    wait "${pids[group]}" || problems+=" tests$group"
done

if [ -n "$problems" ]; then
    echo "Ruff or the tests failed:" >&2
    for name in $problems; do tail -c 2000 "$output/$name" >&2; done
    grep -qE '"stop_hook_active": *true' <<<"$event" || exit 2 # not saved, so it is run again
fi
echo "$state" >"$state_file"
[ -z "$problems" ]
