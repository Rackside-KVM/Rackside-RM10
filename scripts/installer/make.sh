#!/bin/sh
# Writes the installer that runs on GL.iNet's firmware (install-from-stock.sh.in) with the name,
# repository, website and release key of config/: the website publishes the result as install.sh.
# Usage: scripts/installer/make.sh <output file>
set -eu
repo=$(cd "$(dirname "$0")/../.." && pwd)
. "$repo/config/brand.env"
[ $# = 1 ] || { echo "usage: $0 <output file>" >&2; exit 2; }
slug=$(echo "$BRAND_URL" | sed -n 's#^https://github.com/##p')
[ -n "$slug" ] || { echo "BRAND_URL is not a GitHub repository: $BRAND_URL" >&2; exit 1; }
python3 - "$repo/scripts/installer/install-from-stock.sh.in" "$1" "$BRAND_NAME" "$slug" "$BRAND_FILE" \
	"$BRAND_SITE" "$repo/config/release-key.pub.pem" <<'PY'
import sys
src, out, name, slug, prefix, site, key = sys.argv[1:]
text = open(src).read()
for (mark, value) in (("@NAME@", name), ("@REPO@", slug), ("@FILE@", prefix), ("@SITE@", site),
                      ("@KEY@", open(key).read().strip())):
    assert mark in text, mark
    text = text.replace(mark, value)
assert "@" not in "".join(l for l in text.splitlines() if l.count("@") >= 2 and "@openssh" not in l), "a mark is left"
open(out, "w").write(text)
PY
chmod 0755 "$1"
