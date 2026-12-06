#!/bin/sh
# Roda dentro do container Linux (ver build.sh). Precisa de root no container para
# preservar dono, grupo e permissões dos arquivos do rootfs.
#   /repo         repositório, só leitura
#   /in/base.img  imagem oficial, só leitura
#   /out          saída
set -eu

REPO=/repo
. "$REPO/config/marca.env"
. "$REPO/config/base.env"
W=/work
mkdir -p "$W" /out

echo "== conferindo a imagem base"
echo "$BASE_SHA256  /in/base.img" | sha256sum -c -
python3 "$REPO/scripts/rkfw.py" info /in/base.img

echo "== desempacotando o rootfs"
python3 "$REPO/scripts/rkfw.py" extract /in/base.img rootfs "$W/rootfs.orig"
SOURCE_DATE_EPOCH=$(unsquashfs -fstime "$W/rootfs.orig")
export SOURCE_DATE_EPOCH
unsquashfs -q -n -d "$W/root" "$W/rootfs.orig"
unsquashfs -lln "$W/rootfs.orig" | sed 's#^\(\S*\s*\S*\s*\S*\s*\S*\s*\S*\s*\)squashfs-root#\1#' > "$W/lista.orig"

echo "== aplicando as mudanças"
sh "$REPO/scripts/aplicar.sh" "$W/root" "$REPO"

echo "== reempacotando o rootfs (gzip, blocos de 128 KiB, como o original)"
# Sem SOURCE_DATE_EPOCH no ambiente: com ela o mksquashfs carimbaria a mesma data em todos
# os arquivos. As datas originais ficam; só a data do sistema de arquivos é fixada.
env -u SOURCE_DATE_EPOCH mksquashfs "$W/root" "$W/rootfs.novo" -comp gzip -b 131072 \
    -noappend -no-xattrs -mkfs-time "$SOURCE_DATE_EPOCH" -quiet
unsquashfs -lln "$W/rootfs.novo" | sed 's#^\(\S*\s*\S*\s*\S*\s*\S*\s*\S*\s*\)squashfs-root#\1#' > "$W/lista.novo"

saida="$MARCA_ARQUIVO-base-$BASE_VERSAO"
echo "== montando $saida.img"
python3 "$REPO/scripts/rkfw.py" pack --base /in/base.img --replace "rootfs=$W/rootfs.novo" --out "/out/$saida.img"
python3 "$REPO/scripts/rkfw.py" info "/out/$saida.img"

# Lista do que mudou no rootfs, para revisão humana antes de gravar.
diff -u "$W/lista.orig" "$W/lista.novo" > "/out/$saida.diff" || true
cd /out
sha256sum "$saida.img" > "$saida.img.sha256"
echo "== pronto"
cat "$saida.img.sha256"
echo "linhas no diff de arquivos: $(grep -c '^[-+][^-+]' "$saida.diff" || true)"
