#!/bin/bash
# Testa scripts/espelhos.sh com repositórios locais: origem que anda, é reescrita e apaga refs.
set -euo pipefail
raiz=$(cd "$(dirname "$0")/.." && pwd)
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
falha() { echo "FALHOU: $*"; exit 1; }
mkdir -p "$t/raiz/config" "$t/raiz/scripts"; cp "$raiz/scripts/espelhos.sh" "$t/raiz/scripts/"
git init -q -b main "$t/orig"; git init -q --bare "$t/dest/esp.git"
echo "$t/orig esp" > "$t/raiz/config/espelhos.txt"
c() { git -C "$t/orig" commit -q --allow-empty -m "$1"; git -C "$t/orig" rev-parse HEAD; }
roda() { ESPELHOS_TOKEN=x ORG=x DESTINO_BASE="$t/dest" GITHUB_STEP_SUMMARY=/dev/null "$t/raiz/scripts/espelhos.sh"; }
ref() { git -C "$t/dest/esp.git" rev-parse -q --verify "$1" || true; }

a=$(c a); git -C "$t/orig" tag v1; git -C "$t/orig" branch velho
roda >/dev/null
[ "$(ref refs/heads/main)" = "$a" ] || falha "cópia inicial"
[ -n "$(ref refs/tags/v1)" ] || falha "tag inicial"

b=$(c b); saida=$(roda); echo "$saida" | grep -q "1 atualizados" || falha "avanço normal: $saida"
[ "$(ref refs/heads/main)" = "$b" ] || falha "main não avançou"

git -C "$t/orig" reset -q --hard "$a"; x=$(c reescrito)
git -C "$t/orig" tag -f v1 "$x" >/dev/null; git -C "$t/orig" branch -D velho >/dev/null
saida=$(roda); echo "$saida" | grep -q "2 preservados" || falha "reescrita não preservada: $saida"
[ "$(ref refs/heads/main)" = "$x" ] || falha "main não seguiu a origem"
dia=$(date -u +%Y-%m-%d)
[ "$(ref refs/heads/preservado/$dia/main)" = "$b" ] || falha "main antigo não preservado"
[ -n "$(ref refs/tags/preservado/$dia/v1)" ] || falha "tag antiga não preservada"
[ -n "$(ref refs/heads/velho)" ] || falha "branch apagado na origem sumiu do espelho"
saida=$(roda); echo "$saida" | grep -q "0 novos, 0 atualizados, 0 preservados" || falha "segunda passada não é neutra: $saida"
echo "ok: cópia, avanço, reescrita preservada, apagado mantido, idempotente"
