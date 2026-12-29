#!/bin/sh
# Run the browser checks on the same kvmd archive the image build uses.
set -eu
cd "$(dirname "$0")/../../.."
version=$(sed -n 's/^KVMD_VERSION = //p' os/package/kvmd/kvmd.mk)
file=kvmd-$version.tar.gz
sum=$(awk -v file="$file" '$1=="sha256" && $3==file {print $2}' os/package/kvmd/kvmd.hash)
test -n "$version" && test -n "$sum"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
if [ "$#" -gt 0 ]; then
    cp "$1" "$work/$file"
else
    curl -fsSL --retry 3 "https://codeload.github.com/pikvm/kvmd/tar.gz/$version" -o "$work/$file"
fi
(cd "$work" && echo "$sum  $file" | sha256sum -c -)
mkdir "$work/kvmd"
tar -xzf "$work/$file" --strip-components=1 -C "$work/kvmd"
for patch in patches/kvmd/*.patch; do
    git -C "$work/kvmd" apply "$PWD/$patch"
done
# Include the image's edits to the page and stream modules.
set -a
. ./config/brand.env
set +a
python3 -B os/board/rm10/web_brand.py "$work/kvmd/web"
echo '{"type":"module"}' > "$work/package.json"
node patches/kvmd/test/web.mjs "$work/kvmd"
