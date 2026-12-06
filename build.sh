#!/bin/sh
# Monta a imagem a partir da imagem oficial, dentro de um container Linux.
# Uso: ./build.sh <imagem-oficial.img> [pasta-de-saída]
#      ./build.sh oem <imagem-oficial.img> <pasta-de-saída>   extrai só a camada OEM (config/oem.txt)
# Precisa de podman ou docker. A imagem do container é fixada pelo digest.
set -eu

CONTAINER="docker.io/library/debian:bookworm-slim@sha256:2c7d65beae867ab7d97e2dac88cd42dc17224fe1bc8e763c350bc2ce34962a1f"
PACOTES="squashfs-tools=1:4.5.1-1 python3-minimal"

script=remaster.sh
if [ "${1:-}" = oem ]; then script=oem.sh; shift; [ $# -ge 2 ] || { echo "uso: $0 oem <imagem-oficial.img> <pasta-de-saída>" >&2; exit 2; }; fi
[ $# -ge 1 ] || { echo "uso: $0 <imagem-oficial.img> [pasta-de-saída]" >&2; exit 2; }
repo=$(cd "$(dirname "$0")" && pwd)
base=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
saida=${2:-$repo/out}
mkdir -p "$saida"
saida=$(cd "$saida" && pwd)
[ -f "$base" ] || { echo "não achei $base" >&2; exit 2; }

if command -v podman >/dev/null 2>&1; then rt=podman
elif command -v docker >/dev/null 2>&1; then rt=docker
else echo "precisa de podman ou docker" >&2; exit 2
fi

exec "$rt" run --rm \
    -v "$repo:/repo:ro" \
    -v "$base:/in/base.img:ro" \
    -v "$saida:/out" \
    "$CONTAINER" \
    sh -c "apt-get -qq update && apt-get -qq install -y --no-install-recommends $PACOTES >/dev/null && sh /repo/scripts/$script"
