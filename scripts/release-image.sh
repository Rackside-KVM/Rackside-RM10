#!/bin/sh
# Signs a built image and attaches it to the GitHub release of its version.
# Usage: scripts/release-image.sh <rootfs.squashfs> <boot.img> <legal-info-folder> [--no-upload | --no-sign]
#        scripts/release-image.sh --sign <folder>
#   Reads the name, version and build from the os-release inside the image; the version must be a release
#   one (X.Y.Z, no -dev) and the tag vX.Y.Z must exist on GitHub. Writes, next to the image:
#     <file>-X.Y.Z.squashfs  the image, named after its version
#     <file>-X.Y.Z-boot.img  the boot image of the same build (kernel, device tree, /init), which the
#                            installer for GL.iNet's firmware writes (scripts/installer)
#     manifest.json          name, version, build, image, size, sha256, and boot: file, size, sha256
#     manifest.json.sig      ML-DSA-65 signature (post-quantum, FIPS 204) of the manifest by the project key
#     <file>-X.Y.Z-sources.tar  Buildroot's legal-info of the same build (the source, patches and licence
#                               of every package in the image) and this repository at the tag
#   and uploads them to the release (gh release upload, replacing any already there).
#   <legal-info-folder> is /b/out/legal-info of the build volume, copied out (see docs/dev/releases.md).
#   --no-upload  only writes and checks them, for a test.
#   --no-sign    writes them all but the signature, and needs no key. CI runs this in a job that has no
#                secret, because it reads the build's output, which is untrusted (.github/workflows/image.yml).
#   --sign <folder>  signs <folder>/manifest.json and checks the signature; reads nothing else there.
#                    CI checks the folder first (scripts/verify-release.py).
# Links are refused in every input (the image, boot.img, legal-info): one could point at the key file and
# carry it into the published sources archive.
# Private key: RELEASE_KEY, or ~/.config/rackside/release-key-ml-dsa-65.pem. The public key the device checks
# with is config/release-key.pub.pem; the signature is checked against it before the upload.
set -eu

usage() {
	echo "usage: $0 <rootfs.squashfs> <boot.img> <legal-info-folder> [--no-upload | --no-sign]" >&2
	echo "       $0 --sign <folder>" >&2
	exit 2
}
repo=$(cd "$(dirname "$0")/.." && pwd)
key=${RELEASE_KEY:-$HOME/.config/rackside/release-key-ml-dsa-65.pem}
public=$repo/config/release-key.pub.pem
. "$repo/config/brand.env"

# Signs <folder>/manifest.json, then checks the signature against the public key.
sign() {
	manifest=$1/manifest.json
	[ -f "$manifest" ] && [ ! -L "$manifest" ] || { echo "no manifest (or a link): $manifest" >&2; exit 1; }
	[ -r "$key" ] || { echo "no private key: $key" >&2; exit 1; }
	rm -f "$1/manifest.json.sig"
	openssl pkeyutl -sign -inkey "$key" -rawin -in "$manifest" -out "$1/manifest.json.sig"
	openssl pkeyutl -verify -pubin -inkey "$public" -rawin -in "$manifest" \
		-sigfile "$1/manifest.json.sig" > /dev/null \
		|| { echo "the signature does not match $public: wrong key?" >&2; exit 1; }
}

if [ "${1:-}" = --sign ]; then
	[ $# -eq 2 ] || usage
	sign "$2"
	echo "signed: $2/manifest.json"
	exit 0
fi

[ $# -ge 3 ] && [ $# -le 4 ] || usage
image=$1
bootimg=$2
legal=$3
mode=${4:-}
case "$mode" in
	''|--no-upload|--no-sign) ;;
	*) usage ;;
esac
[ "$mode" = --no-sign ] || [ -r "$key" ] || { echo "no private key: $key" >&2; exit 1; }

for f in "$image" "$bootimg" "$legal"; do
	[ ! -L "$f" ] || { echo "a link, refused: $f" >&2; exit 1; }
done
[ -r "$image" ] || { echo "no image: $image" >&2; exit 1; }
[ "$(head -c 4 "$image")" = hsqs ] || { echo "$image is not squashfs" >&2; exit 1; }
# boot.img is a FIT image (a device tree container): it starts with the device tree magic, d00dfeed.
[ "$(head -c 4 "$bootimg" | od -An -tx1 | tr -d ' \n')" = d00dfeed ] || { echo "$bootimg is not a FIT boot image" >&2; exit 1; }
[ -f "$legal/manifest.csv" ] || { echo "$legal is not a Buildroot legal-info folder" >&2; exit 1; }

# First matching line only: a second NAME= line cannot add anything.
field() { unsquashfs -cat "$image" usr/lib/os-release | sed -n "/^$1=/{s/^$1=\"\{0,1\}\([^\"]*\)\"\{0,1\}$/\1/p;q;}"; }
name=$(field NAME)
version=$(field VERSION_ID)
build=$(field BUILD_ID)
# The version goes into file names (rm, cp) and the tag name: only X.Y.Z, nothing else gets that far. The
# image is untrusted, so what is said about a refusal is not printed from it.
printf '%s\n' "$version" | grep -qxE '[0-9]+\.[0-9]+\.[0-9]+' \
	|| { echo "the image's VERSION_ID is not a release version (X.Y.Z): build it on the tag's commit" >&2; exit 1; }
# Name and build go to the job log, which is public: no control characters, and nothing that starts with
# "::" (a workflow command).
for v in "$name" "$build"; do
	[ -n "$v" ] || { echo "the image has no NAME or BUILD_ID in its os-release" >&2; exit 1; }
	case "$v" in
		::*) echo "NAME or BUILD_ID in the image's os-release starts with ::, refused" >&2; exit 1 ;;
	esac
	! printf '%s' "$v" | LC_ALL=C grep -q '[[:cntrl:]]' \
		|| { echo "NAME or BUILD_ID in the image's os-release has a control character, refused" >&2; exit 1; }
done
[ "$name" = "$BRAND_NAME" ] || { echo "the image's NAME is not $BRAND_NAME" >&2; exit 1; }
printf '%s\n' "$build" | grep -qxE '[0-9a-f]{7,40}' \
	|| { echo "the image's BUILD_ID is not a commit (built with uncommitted changes, or not from git)" >&2; exit 1; }
# Never the development image (DEV=1 scripts/build-os.sh): a root shell with no password on the USB serial
# port, and SSH keys that survive a factory reset. Checked by its marker and by every file of overlay-dev.
[ "$(field VARIANT_ID)" != dev ] || { echo "this is the development image (VARIANT_ID=dev)" >&2; exit 1; }
# Every file of overlay-dev, taken from the commit the image was built from (BUILD_ID, checked above to be a
# commit; a new file is covered with no edit here). Buildroot never removes an overlay file from the target, so
# a build without DEV=1 made after one with it, in the same output folder, would carry them all (scripts/build-os.sh
# cleans the target when the variant changes). A dev file that overrides one of the main overlay (reboot-self)
# is looked for by content: the image's copy must be the main one (post-build does not touch it), so a dev copy
# or any other content is refused. Everything fails closed.
guard=$(mktemp -d)
trap 'rm -rf "$guard"' EXIT
# The listing goes to a file first: sh has no pipefail, so a pipe would let an unsquashfs that dies midway
# leave a partial listing, which would look like an image with no dev files.
unsquashfs -l "$image" > "$guard/raw" || { echo "could not list the image" >&2; exit 1; }
sed -n 's#^squashfs-root##p' "$guard/raw" > "$guard/listing"
grep -qxF /usr/lib/os-release "$guard/listing" || { echo "could not list the image" >&2; exit 1; }
git -C "$repo" ls-tree -r --name-only "$build" -- os/board/rm10/overlay-dev > "$guard/dev" 2> /dev/null \
	|| { echo "could not read overlay-dev at commit $build (is it in this checkout?)" >&2; exit 1; }
[ -s "$guard/dev" ] || { echo "overlay-dev has no files at commit $build: nothing to check the image against" >&2; exit 1; }
! grep -q '^"' "$guard/dev" || { echo "overlay-dev has a file name git quotes, refused" >&2; exit 1; }
while IFS= read -r path; do
	f=${path#os/board/rm10/overlay-dev}
	grep -qxF "$f" "$guard/listing" || continue
	if git -C "$repo" cat-file -e "$build:os/board/rm10/rootfs-overlay$f" 2> /dev/null; then
		git -C "$repo" show "$build:$path" > "$guard/devcopy"
		git -C "$repo" show "$build:os/board/rm10/rootfs-overlay$f" > "$guard/maincopy"
		unsquashfs -cat "$image" "${f#/}" > "$guard/incopy" 2> /dev/null || { echo "could not read $f from the image" >&2; exit 1; }
		# The main overlay's own copy is what an image of any variant may have; anything else is refused.
		if cmp -s "$guard/incopy" "$guard/maincopy"; then continue; fi
	fi
	echo "the image carries a file of overlay-dev ($f): build it without DEV=1, from a clean target" >&2; exit 1
done < "$guard/dev"

dir=$(dirname "$image")
file="$BRAND_FILE-$version.squashfs"
boot="$BRAND_FILE-$version-boot.img"
sources="${file%.squashfs}-sources.tar"
# Replaced, never written through: a link already there with one of these names would lead elsewhere.
rm -f "$dir/$file" "$dir/$boot" "$dir/manifest.json" "$dir/manifest.json.sig" "$dir/$sources"
cp "$image" "$dir/$file"
size=$(wc -c < "$dir/$file" | tr -d ' ')
sum=$(shasum -a 256 "$dir/$file" | cut -d' ' -f1)
cp "$bootimg" "$dir/$boot"
boot_size=$(wc -c < "$dir/$boot" | tr -d ' ')
boot_sum=$(shasum -a 256 "$dir/$boot" | cut -d' ' -f1)
python3 -c 'import json, sys; a = sys.argv; print(json.dumps({
	"name": a[1], "version": a[2], "build": a[3], "image": a[4], "size": int(a[5]), "sha256": a[6],
	"boot": {"file": a[7], "size": int(a[8]), "sha256": a[9]}}, indent=1))' \
	"$name" "$version" "$build" "$file" "$size" "$sum" "$boot" "$boot_size" "$boot_sum" > "$dir/manifest.json"
echo "$name $version ($build): $file, $size bytes"
# What the image is made of, as the GPL asks of whoever ships binaries:
# - Buildroot's legal-info, without the host tools (host-*: they build the image but are not shipped, and
#   would double the size), except gcc, whose runtime libraries (libgcc_s, libstdc++) are in the image;
#   legal-info.sha256 lists only the files that are in the archive.
# - This repository at the release's tag (git archive): the kernel config, the brand, the board files and
#   our own sources the build reads, so the image can be built again.
# The commit checked out, not the tag by name (it could have moved since the build): the tag must name it.
[ "$(git -C "$repo" rev-parse -q --verify "refs/tags/v$version^{commit}")" = "$(git -C "$repo" rev-parse HEAD)" ] \
	|| { echo "the tag v$version does not point at the commit checked out" >&2; exit 1; }
repo_tar=$(mktemp)
git -C "$repo" archive --format=tar.gz --prefix="$BRAND_FILE-$version-repository/" HEAD > "$repo_tar"
python3 -I - "$legal" "$dir/$sources" "$repo_tar" "$BRAND_FILE-$version-repository.tar.gz" <<'PY'
import io, os, sys, tarfile
legal, out, repo_tar, repo_name = sys.argv[1:]
top = os.path.basename(os.path.normpath(legal))

def keep(rel):
    first = rel.split("/", 1)[0]
    return not first.startswith("host-") or "/gcc-final-" in "/" + rel

# Only plain files and folders: a link could lead out of legal-info, to the release key for one.
for root, dirs, files in os.walk(legal):
    for name in dirs + files:
        path = os.path.join(root, name)
        if os.path.islink(path) or not (os.path.isfile(path) or os.path.isdir(path)):
            sys.exit(f"legal-info holds a link or a special file, refused: {os.path.relpath(path, legal)}")

with tarfile.open(out, "w", format=tarfile.PAX_FORMAT) as tar:
    for root, dirs, files in os.walk(legal):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(root, name)
            rel = os.path.relpath(path, legal)
            if rel == "legal-info.sha256" or not keep(rel):
                continue
            tar.add(path, arcname=f"{top}/{rel}", recursive=False)
    sums = os.path.join(legal, "legal-info.sha256")
    if os.path.exists(sums):
        with os.fdopen(os.open(sums, os.O_RDONLY | os.O_NOFOLLOW), encoding="utf-8") as f:
            lines = [l for l in f.read().splitlines(keepends=True)
                     if len(l.split(None, 1)) < 2 or keep(l.split(None, 1)[1].strip())]
        data = "".join(lines).encode()
        info = tarfile.TarInfo(f"{top}/legal-info.sha256")
        info.size = len(data)
        info.mtime = int(os.path.getmtime(sums))
        tar.addfile(info, io.BytesIO(data))
    tar.add(repo_tar, arcname=f"{top}/{repo_name}")
PY
rm -f "$repo_tar"
echo "sources: $sources, $(du -h "$dir/$sources" | cut -f1)"

[ "$mode" != --no-sign ] || exit 0
sign "$dir"
echo "signed: manifest.json"
[ "$mode" != --no-upload ] || exit 0
slug=$(echo "$BRAND_URL" | sed -n 's#^https://github.com/##p')
gh release view "v$version" --repo "$slug" > /dev/null \
	|| { echo "there is no release v$version in $slug" >&2; exit 1; }
gh release upload "v$version" --repo "$slug" --clobber \
	"$dir/$file" "$dir/$boot" "$dir/manifest.json" "$dir/manifest.json.sig" "$dir/$sources"
echo "uploaded to release v$version"
