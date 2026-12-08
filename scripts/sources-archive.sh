#!/bin/bash
# Keeps a copy of every file the build downloads (Buildroot's download folder: the source of each
# package, the pinned kernel tarball, the toolchain and the host tools), so the image can be rebuilt
# even if an upstream site or repository disappears. Git mirrors (scripts/mirrors.sh) keep history for
# rebasing patches; this keeps the exact files a build uses, including upstreams too big to mirror.
#
# The copy lives as assets of the release "dl" in a private repository ($SOURCES_REPO, owner/name).
# Asset names are <package>__<file> (two packages can ship a file of the same name). SHA256SUMS lists
# every asset. Nothing is ever deleted: a new version of a package adds a file.
#
# Usage:
#   SOURCES_REPO=org/repo scripts/sources-archive.sh upload    # sends the files the archive lacks
#   SOURCES_REPO=org/repo scripts/sources-archive.sh restore   # fills the build's download folder
# Both work on the podman volume rs-br (/b/dl), as scripts/build-os.sh does. Needs gh, logged in.
set -euo pipefail
: "${SOURCES_REPO:?set SOURCES_REPO (owner/repository of the sources archive)}"
tag=dl
image=docker.io/library/debian:trixie-slim
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

ensure_release() {
    gh release view "$tag" -R "$SOURCES_REPO" >/dev/null 2>&1 \
        || gh release create "$tag" -R "$SOURCES_REPO" --title "Build downloads" \
            --notes "Every file the build downloaded, as <package>__<file>. See SHA256SUMS." >/dev/null
}

case "${1:-}" in
upload)
    ensure_release
    mkdir "$work/files"
    # Files right under dl/<package>/ only: dl/<package>/git and br-cargo-home are caches, not downloads.
    podman run --rm -v rs-br:/b:z -v "$work/files:/o" "$image" sh -c '
        cd /b/dl && find . -mindepth 2 -maxdepth 2 -type f ! -name "*.lock" ! -path "./br-cargo-home/*" |
        while read -r f; do f=${f#./}; cp "$f" "/o/${f%%/*}__${f#*/}"; done'
    gh release view "$tag" -R "$SOURCES_REPO" --json assets --jq '.assets[].name' | sort > "$work/have"
    gh release download "$tag" -R "$SOURCES_REPO" -p SHA256SUMS -D "$work" 2>/dev/null || : > "$work/SHA256SUMS"
    new=()
    for f in "$work/files"/*; do
        name=${f##*/}
        grep -qxF "$name" "$work/have" && continue
        new+=("$f")
        (cd "$work/files" && shasum -a 256 "$name") >> "$work/SHA256SUMS"
    done
    total=$(( $(wc -l < "$work/have") + ${#new[@]} ))
    [ "$total" -lt 1000 ] || { echo "a release holds at most 1000 assets; start a new release tag" >&2; exit 1; }
    if [ ${#new[@]} -gt 0 ]; then
        gh release upload "$tag" -R "$SOURCES_REPO" "${new[@]}"
        sort -k2 -u "$work/SHA256SUMS" -o "$work/SHA256SUMS"
        gh release upload "$tag" -R "$SOURCES_REPO" --clobber "$work/SHA256SUMS"
    fi
    echo "sources archive: ${#new[@]} new, $(wc -l < "$work/have" | tr -d ' ') already there"
    ;;
restore)
    mkdir "$work/files"
    gh release download "$tag" -R "$SOURCES_REPO" -D "$work/files"
    (cd "$work/files" && shasum -a 256 -c --quiet SHA256SUMS)
    rm "$work/files/SHA256SUMS"
    podman run --rm -v rs-br:/b:z -v "$work/files:/i:ro" "$image" sh -c '
        for f in /i/*; do n=${f##*/}; p=${n%%__*}; mkdir -p "/b/dl/$p"
            [ -e "/b/dl/$p/${n#*__}" ] || cp "$f" "/b/dl/$p/${n#*__}"; done'
    echo "restored $(ls "$work/files" | wc -l | tr -d ' ') files into the build's download folder"
    ;;
*)
    echo "usage: SOURCES_REPO=owner/repo $0 upload|restore" >&2
    exit 2
    ;;
esac
