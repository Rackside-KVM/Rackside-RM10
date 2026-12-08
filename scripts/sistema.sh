#!/bin/sh
# Monta o sistema próprio (fase 2) com o Buildroot, num container arm64.
# Uso: scripts/sistema.sh <pasta-oem> [alvos do make]
#   <pasta-oem>  saída de ./build.sh oem (traz o firmware do Wi-Fi)
# Buildroot, downloads e saída ficam no volume rs-br do podman (/b/buildroot, /b/dl, /b/out).
# O Buildroot recebe os patches de patches/buildroot antes de montar.
# SAIDA=/b/<pasta> monta em outra pasta do volume (para comparar duas montagens do zero).
set -eu

BUILDROOT_VERSAO=2026.02.3
# debian:trixie-slim, fixado pelo digest do índice multiarquitetura.
CONTAINER="docker.io/library/debian@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0"
PACOTES="build-essential file wget cpio unzip rsync bc python3 git ca-certificates perl"

[ $# -ge 1 ] || { echo "uso: $0 <pasta-oem> [alvos do make]" >&2; exit 2; }
repo=$(cd "$(dirname "$0")/.." && pwd)
oem=$(cd "$1" && pwd); shift
alvos=${*:-all}
saida=${SAIDA:-/b/out}
# Build do sistema no os-release: o commit do repositório, com "+" se havia mudança não commitada.
build=$(git -C "$repo" rev-parse --short HEAD)
[ -z "$(git -C "$repo" status --porcelain)" ] || build="$build+"
# Versão: a tag da release (v1.2.3 vira 1.2.3) quando o commit é o da tag; depois dela, 1.2.3-dev.N
# (N commits a mais). Sem tag nenhuma, 0.0.0-dev.
versao=$(git -C "$repo" describe --tags --match 'v[0-9]*' 2>/dev/null || true)
case $versao in
"") versao=0.0.0-dev ;;
*-*-g*) versao=$(echo "$versao" | sed 's/^v\(.*\)-\([0-9]*\)-g[0-9a-f]*$/\1-dev.\2/') ;;
*) versao=${versao#v} ;;
esac

exec podman run --rm --arch arm64 \
    -v rs-br:/b:z \
    -v "$repo:/repo:ro" \
    -v "$oem:/oem:ro" \
    -e OEM_DIR=/oem \
    -e BR2_DL_DIR=/b/dl \
    -e FORCE_UNSAFE_CONFIGURE=1 \
    -e SISTEMA_BUILD="$build" \
    -e SISTEMA_VERSAO="$versao" \
    "$CONTAINER" \
    bash -c "set -e
        apt-get -qq update && apt-get -qq install -y --no-install-recommends $PACOTES >/dev/null
        [ -d /b/buildroot ] || git clone -q --depth 1 -b $BUILDROOT_VERSAO https://gitlab.com/buildroot.org/buildroot.git /b/buildroot
        cd /b/buildroot
        [ \"\$(git describe --tags)\" = $BUILDROOT_VERSAO ] || { echo 'Buildroot fora da versão $BUILDROOT_VERSAO' >&2; exit 1; }
        # Correções nossas no próprio Buildroot (patches/buildroot), aplicadas sobre a versão limpa a cada montagem.
        git checkout -q -- .
        for p in /repo/patches/buildroot/*.patch; do git apply \"\$p\"; done
        # Sempre a partir do defconfig do repositório: uma mudança nele vale na próxima montagem.
        make -s O=$saida BR2_EXTERNAL=/repo/br2-external rm10_defconfig
        make O=$saida $alvos"
