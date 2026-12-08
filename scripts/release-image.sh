#!/bin/sh
# Signs a built image and attaches it to the GitHub release of its version.
# Usage: scripts/release-image.sh <rootfs.squashfs> [--no-upload]
#   Reads the name, version and build from the os-release inside the image; the version must be a release
#   one (X.Y.Z, no -dev) and the tag vX.Y.Z must exist on GitHub. Writes, next to the image:
#     <file>-X.Y.Z.squashfs  the image, named after its version
#     manifest.json          name, version, build, image, size, sha256
#     manifest.json.sig      ML-DSA-65 signature (post-quantum, FIPS 204) of the manifest by the project key
#   and uploads the three to the release (gh release upload, replacing any already there).
#   --no-upload  only writes and checks them, for a test.
# Private key: RELEASE_KEY, or ~/.config/rackside/release-key-ml-dsa-65.pem. The public key the device checks
# with is config/release-key.pub.pem; the signature is checked against it before the upload.
set -eu

[ $# -ge 1 ] || { echo "usage: $0 <rootfs.squashfs> [--no-upload]" >&2; exit 2; }
repo=$(cd "$(dirname "$0")/.." && pwd)
image=$1
upload=1
[ "${2:-}" = "--no-upload" ] && upload=0
key=${RELEASE_KEY:-$HOME/.config/rackside/release-key-ml-dsa-65.pem}
public=$repo/config/release-key.pub.pem
. "$repo/config/brand.env"

[ -r "$image" ] || { echo "no image: $image" >&2; exit 1; }
[ "$(head -c 4 "$image")" = hsqs ] || { echo "$image is not squashfs" >&2; exit 1; }
[ -r "$key" ] || { echo "no private key: $key" >&2; exit 1; }

field() { unsquashfs -cat "$image" usr/lib/os-release | sed -n "s/^$1=\"\{0,1\}\([^\"]*\)\"\{0,1\}$/\1/p"; }
name=$(field NAME)
version=$(field VERSION_ID)
build=$(field BUILD_ID)
case "$version" in
	*-*|'') echo "the image is $version, not a release version: build it on the tag's commit" >&2; exit 1 ;;
esac
case "$build" in
	*+) echo "the image was built with uncommitted changes ($build)" >&2; exit 1 ;;
esac

dir=$(dirname "$image")
file="$BRAND_FILE-$version.squashfs"
cp "$image" "$dir/$file"
size=$(wc -c < "$dir/$file" | tr -d ' ')
sum=$(shasum -a 256 "$dir/$file" | cut -d' ' -f1)
python3 -c 'import json, sys; print(json.dumps(dict(zip(
	["name", "version", "build", "image", "size", "sha256"],
	sys.argv[1:4] + [sys.argv[4], int(sys.argv[5]), sys.argv[6]])), indent=1))' \
	"$name" "$version" "$build" "$file" "$size" "$sum" > "$dir/manifest.json"
openssl pkeyutl -sign -inkey "$key" -rawin -in "$dir/manifest.json" -out "$dir/manifest.json.sig"
openssl pkeyutl -verify -pubin -inkey "$public" -rawin -in "$dir/manifest.json" \
	-sigfile "$dir/manifest.json.sig" > /dev/null \
	|| { echo "the signature does not match $public: wrong key?" >&2; exit 1; }
echo "$name $version ($build): $file, $size bytes, signed"

[ "$upload" = 1 ] || exit 0
slug=$(echo "$BRAND_URL" | sed -n 's#^https://github.com/##p')
gh release view "v$version" --repo "$slug" > /dev/null \
	|| { echo "there is no release v$version in $slug" >&2; exit 1; }
gh release upload "v$version" --repo "$slug" --clobber \
	"$dir/$file" "$dir/manifest.json" "$dir/manifest.json.sig"
echo "uploaded to release v$version"
