#!/bin/sh
# Monta o sistema próprio (fase 2) com o Buildroot, num container arm64.
# Uso: scripts/sistema.sh <pasta-oem> [alvos do make]
#   <pasta-oem>  saída de ./build.sh oem (traz o firmware do Wi-Fi)
# Buildroot, downloads e saída ficam no volume rs-br do podman (/b/buildroot, /b/dl, /b/out).
set -eu

BUILDROOT_VERSAO=2026.02.3
CONTAINER="docker.io/library/debian:trixie-slim"
PACOTES="build-essential file wget cpio unzip rsync bc python3 git ca-certificates perl"

[ $# -ge 1 ] || { echo "uso: $0 <pasta-oem> [alvos do make]" >&2; exit 2; }
repo=$(cd "$(dirname "$0")/.." && pwd)
oem=$(cd "$1" && pwd); shift
alvos=${*:-all}

exec podman run --rm --arch arm64 \
    -v rs-br:/b \
    -v "$repo:/repo:ro" \
    -v "$oem:/oem:ro" \
    -e OEM_DIR=/oem \
    -e BR2_DL_DIR=/b/dl \
    -e FORCE_UNSAFE_CONFIGURE=1 \
    "$CONTAINER" \
    bash -c "set -e
        apt-get -qq update && apt-get -qq install -y --no-install-recommends $PACOTES >/dev/null
        [ -d /b/buildroot ] || git clone -q --depth 1 -b $BUILDROOT_VERSAO https://gitlab.com/buildroot.org/buildroot.git /b/buildroot
        cd /b/buildroot
        [ \"\$(git describe --tags)\" = $BUILDROOT_VERSAO ] || { echo 'Buildroot fora da versão $BUILDROOT_VERSAO' >&2; exit 1; }
        [ -f /b/out/.config ] || make -s O=/b/out BR2_EXTERNAL=/repo/br2-external rm10_defconfig
        make O=/b/out $alvos"
