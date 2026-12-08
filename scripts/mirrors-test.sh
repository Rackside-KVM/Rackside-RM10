#!/bin/bash
# Tests scripts/mirrors.sh with local repositories: a source that moves forward, is rewritten and loses refs.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
fail() { echo "FAILED: $*"; exit 1; }
mkdir -p "$t/root/config" "$t/root/scripts"; cp "$root/scripts/mirrors.sh" "$t/root/scripts/"
git init -q -b main "$t/orig"; git init -q --bare "$t/dest/mir.git"
echo "$t/orig mir" > "$t/root/config/mirrors.txt"
c() { git -C "$t/orig" commit -q --allow-empty -m "$1"; git -C "$t/orig" rev-parse HEAD; }
run() { MIRRORS_TOKEN=x ORG=x DEST_BASE="$t/dest" GITHUB_STEP_SUMMARY=/dev/null "$t/root/scripts/mirrors.sh"; }
ref() { git -C "$t/dest/mir.git" rev-parse -q --verify "$1" || true; }

a=$(c a); git -C "$t/orig" tag v1; git -C "$t/orig" branch old
run >/dev/null
[ "$(ref refs/heads/main)" = "$a" ] || fail "initial copy"
[ -n "$(ref refs/tags/v1)" ] || fail "initial tag"

b=$(c b); out=$(run); echo "$out" | grep -q "1 updated" || fail "normal advance: $out"
[ "$(ref refs/heads/main)" = "$b" ] || fail "main did not advance"

git -C "$t/orig" reset -q --hard "$a"; x=$(c rewritten)
git -C "$t/orig" tag -f v1 "$x" >/dev/null; git -C "$t/orig" branch -D old >/dev/null
out=$(run); echo "$out" | grep -q "2 preserved" || fail "rewrite not preserved: $out"
[ "$(ref refs/heads/main)" = "$x" ] || fail "main did not follow the source"
day=$(date -u +%Y-%m-%d)
[ "$(ref refs/heads/preservado/$day/main)" = "$b" ] || fail "old main not preserved"
[ -n "$(ref refs/tags/preservado/$day/v1)" ] || fail "old tag not preserved"
[ -n "$(ref refs/heads/old)" ] || fail "branch deleted at the source vanished from the mirror"
out=$(run); echo "$out" | grep -q "0 new, 0 updated, 0 preserved" || fail "second pass is not neutral: $out"
run1() { MIRRORS_TOKEN=x ORG=x DEST_BASE="$t/dest" GITHUB_STEP_SUMMARY=/dev/null "$t/root/scripts/mirrors.sh" "$1"; }
out=$(run1 mir); echo "$out" | grep -q '^- `mir`' || fail "one mirror by name: $out"
if run1 nope >/dev/null 2>&1; then fail "an unknown mirror name was accepted"; fi
echo "ok: copy, advance, rewrite preserved, deletion kept, idempotent, one by name"
