#!/bin/sh
# Extrai a camada OEM (config/oem.txt) da imagem oficial. Roda dentro do container (ver build.sh).
#   /repo         repositório, só leitura
#   /in/base.img  imagem oficial, só leitura
#   /out          saída: particoes/, rootfs/, MANIFESTO.sha256 e LISTA.txt
set -eu

REPO=/repo
. "$REPO/config/base.env"
W=/work
mkdir -p "$W" /out

echo "== conferindo a imagem base"
echo "$BASE_SHA256  /in/base.img" | sha256sum -c -
rm -rf /out/particoes /out/rootfs
mkdir -p /out/particoes /out/rootfs

echo "== desempacotando o rootfs"
python3 "$REPO/scripts/rkfw.py" extract /in/base.img rootfs "$W/rootfs.sqfs"
unsquashfs -q -n -d "$W/root" "$W/rootfs.sqfs"

echo "== copiando a camada OEM"
: > /out/LISTA.txt
grep -v -e '^\s*#' -e '^\s*$' "$REPO/config/oem.txt" | while read -r cat caminho; do
    case "$caminho" in
        */../*|../*|/*) echo "caminho inválido: $caminho" >&2; exit 1 ;;
        parte:*)
            nome=${caminho#parte:}
            python3 "$REPO/scripts/rkfw.py" extract /in/base.img "$nome" "/out/particoes/$nome.img" >/dev/null
            echo "$cat particoes/$nome.img" >> /out/LISTA.txt ;;
        *)
            achou=0
            for p in $(cd "$W/root" && ls -d $caminho 2>/dev/null); do
                (cd "$W/root" && cp -a --parents "$p" /out/rootfs/)
                echo "$cat rootfs/$p" >> /out/LISTA.txt
                achou=1
            done
            [ "$achou" = 1 ] || { echo "não achei no rootfs: $caminho" >&2; exit 1; } ;;
    esac
done

echo "== manifesto"
cd /out
{ find particoes rootfs -type f | LC_ALL=C sort | xargs sha256sum
  find rootfs -type l | LC_ALL=C sort | while read -r l; do echo "link $l -> $(readlink "$l")"; done
} > MANIFESTO.sha256
echo "$BASE_ARQUIVO $BASE_SHA256" > ORIGEM.txt
echo "arquivos: $(grep -vc '^link ' MANIFESTO.sha256)  links: $(grep -c '^link ' MANIFESTO.sha256 || true)  tamanho: $(du -sh particoes rootfs | awk '{print $1}' | tr '\n' ' ')"
echo "== pronto"
