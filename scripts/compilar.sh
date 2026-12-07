#!/bin/sh
# Roda dentro do container arm64 (ver build.sh): compila os programas nossos que entram na imagem
# e roda os testes deles. Saída em $1.
#   /repo  repositório, só leitura
set -eu

REPO=/repo
OUT=$1
T=$(mktemp -d)
CFLAGS="-O2 -Wall -Wextra -Werror -ffile-prefix-map=$REPO=."

echo "== lt86102d (divisor HDMI)"
# O teste inclui o programa inteiro e usa só parte dele: sem aviso de função não usada.
gcc-12 $CFLAGS -Wno-unused-function -o "$T/edid_test" "$REPO/src/lt86102d/test/edid_test.c"
d=$REPO/src/lt86102d/test
"$T/edid_test" "$d/edid-captura.hex" "$d/edid-monitor-4k.hex" "$d/edid-4k-esperado.hex" > "$T/edid_test.log" ||
    { cat "$T/edid_test.log"; echo "teste do EDID falhou" >&2; exit 1; }
tail -1 "$T/edid_test.log"
gcc-12 $CFLAGS -o "$OUT/lt86102d" "$REPO/src/lt86102d/lt86102d.c"
strip "$OUT/lt86102d"
sha256sum "$OUT/lt86102d"
