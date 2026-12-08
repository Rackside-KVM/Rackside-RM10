#!/bin/bash
# Syncs the mirrors listed in config/mirrors.txt without ever deleting anything.
#   - new branch or tag at the source: copied;
#   - branch that moved forward: updated;
#   - rewritten branch or moved tag at the source: the old version is kept in
#     preservado/<date>/<name> before updating (the folder name "preservado" is
#     kept for compatibility with the mirrors that already exist);
#   - branch or tag deleted at the source: stays in the mirror.
# Usage: MIRRORS_TOKEN=... ORG=<organization> scripts/mirrors.sh [mirror]
#   With a mirror name, syncs only that one (the workflow runs one job per mirror).
set -euo pipefail
: "${MIRRORS_TOKEN:?set MIRRORS_TOKEN}" "${ORG:?set ORG}"
root=$(cd "$(dirname "$0")/.." && pwd)
today=$(date -u +%Y-%m-%d)
summary=${GITHUB_STEP_SUMMARY:-/dev/stdout}
workdir=$(mktemp -d)
trap 'rm -rf "$workdir"' EXIT
# DEST_BASE exists for the local test (scripts/mirrors-test.sh); in production it is empty.
dest_url() { echo "${DEST_BASE:-https://x-access-token:${MIRRORS_TOKEN}@github.com/${ORG}}/$1.git"; }

echo "## Mirrors ($today)" >> "$summary"
only=${1:-}
list=$(grep -v -e '^\s*#' -e '^\s*$' "$root/config/mirrors.txt")
if [ -n "$only" ]; then
    list=$(echo "$list" | awk -v m="$only" '$2 == m')
    [ -n "$list" ] || { echo "no mirror named $only in config/mirrors.txt" >&2; exit 2; }
fi
echo "$list" | while read -r source mirror; do
    g="$workdir/$mirror.git"
    git init -q --bare "$g"
    git -C "$g" fetch -q "$(dest_url "$mirror")" '+refs/heads/*:refs/mirror/heads/*' '+refs/tags/*:refs/mirror/tags/*'
    git -C "$g" fetch -q "$source" '+refs/heads/*:refs/source/heads/*' '+refs/tags/*:refs/source/tags/*'
    added=0; updated=0; preserved=0; vanished=0; refspecs=()
    while read -r sha ref; do
        name=${ref#refs/source/}                 # heads/main or tags/v1
        old=$(git -C "$g" rev-parse -q --verify "refs/mirror/$name" || true)
        if [ -z "$old" ]; then
            refspecs+=("$sha:refs/$name"); added=$((added + 1))
        elif [ "$old" != "$sha" ]; then
            if [ "${name%%/*}" = heads ] && git -C "$g" merge-base --is-ancestor "$old" "$sha"; then
                updated=$((updated + 1))
            else
                refspecs+=("$old:refs/${name%%/*}/preservado/$today/${name#*/}"); preserved=$((preserved + 1))
            fi
            refspecs+=("+$sha:refs/$name")
        fi
    done < <(git -C "$g" for-each-ref --format='%(objectname) %(refname)' refs/source/)
    while read -r ref; do
        name=${ref#refs/mirror/}
        case "$name" in */preservado/*) continue ;; esac
        git -C "$g" rev-parse -q --verify "refs/source/$name" >/dev/null || vanished=$((vanished + 1))
    done < <(git -C "$g" for-each-ref --format='%(refname)' refs/mirror/)
    # In batches: GitHub answers 500 to one push carrying thousands of refs (kvmd has about 1800 tags).
    # Branches go first, so the first batch carries most of the objects.
    if [ ${#refspecs[@]} -gt 0 ]; then
        ordered=()
        while read -r spec; do ordered+=("$spec"); done < <(printf '%s\n' "${refspecs[@]}" | grep ':refs/heads/'; printf '%s\n' "${refspecs[@]}" | grep -v ':refs/heads/')
        refspecs=("${ordered[@]}")
        for ((i = 0; i < ${#refspecs[@]}; i += 300)); do
            git -C "$g" push -q "$(dest_url "$mirror")" "${refspecs[@]:i:300}"
        done
    fi
    line="- \`$mirror\`: $added new, $updated updated, $preserved preserved (source rewritten), $vanished gone from the source and kept here"
    echo "$line" >> "$summary"
    echo "$line"
    if [ "$preserved" -gt 0 ] || [ "$vanished" -gt 0 ]; then
        echo "::warning title=$mirror::the source rewrote or deleted refs; see the run summary"
    fi
done
