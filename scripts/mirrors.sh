#!/bin/bash
# Sincroniza os espelhos de config/espelhos.txt sem nunca apagar nada.
#   - branch ou tag novo na origem: copiado;
#   - branch que andou para a frente: atualizado;
#   - branch reescrito ou tag movida na origem: a versão antiga é guardada em
#     preservado/<data>/<nome> antes de atualizar;
#   - branch ou tag apagado na origem: continua no espelho.
# Uso: ESPELHOS_TOKEN=... ORG=<organização> scripts/espelhos.sh
set -euo pipefail
: "${ESPELHOS_TOKEN:?defina ESPELHOS_TOKEN}" "${ORG:?defina ORG}"
raiz=$(cd "$(dirname "$0")/.." && pwd)
data=$(date -u +%Y-%m-%d)
resumo=${GITHUB_STEP_SUMMARY:-/dev/stdout}
trabalho=$(mktemp -d)
trap 'rm -rf "$trabalho"' EXIT
# DESTINO_BASE existe para o teste local (scripts/espelhos-teste.sh); em produção fica vazio.
destino_url() { echo "${DESTINO_BASE:-https://x-access-token:${ESPELHOS_TOKEN}@github.com/${ORG}}/$1.git"; }

echo "## Espelhos ($data)" >> "$resumo"
grep -v -e '^\s*#' -e '^\s*$' "$raiz/config/espelhos.txt" | while read -r origem espelho; do
    g="$trabalho/$espelho.git"
    git init -q --bare "$g"
    git -C "$g" fetch -q "$(destino_url "$espelho")" '+refs/heads/*:refs/espelho/heads/*' '+refs/tags/*:refs/espelho/tags/*'
    git -C "$g" fetch -q "$origem" '+refs/heads/*:refs/origem/heads/*' '+refs/tags/*:refs/origem/tags/*'
    novos=0; atualizados=0; preservados=0; sumiram=0; refspecs=()
    while read -r sha ref; do
        nome=${ref#refs/origem/}                 # heads/main ou tags/v1
        antigo=$(git -C "$g" rev-parse -q --verify "refs/espelho/$nome" || true)
        if [ -z "$antigo" ]; then
            refspecs+=("$sha:refs/$nome"); novos=$((novos + 1))
        elif [ "$antigo" != "$sha" ]; then
            if [ "${nome%%/*}" = heads ] && git -C "$g" merge-base --is-ancestor "$antigo" "$sha"; then
                atualizados=$((atualizados + 1))
            else
                refspecs+=("$antigo:refs/${nome%%/*}/preservado/$data/${nome#*/}"); preservados=$((preservados + 1))
            fi
            refspecs+=("+$sha:refs/$nome")
        fi
    done < <(git -C "$g" for-each-ref --format='%(objectname) %(refname)' refs/origem/)
    while read -r ref; do
        nome=${ref#refs/espelho/}
        case "$nome" in */preservado/*) continue ;; esac
        git -C "$g" rev-parse -q --verify "refs/origem/$nome" >/dev/null || sumiram=$((sumiram + 1))
    done < <(git -C "$g" for-each-ref --format='%(refname)' refs/espelho/)
    if [ ${#refspecs[@]} -gt 0 ]; then
        git -C "$g" push -q "$(destino_url "$espelho")" "${refspecs[@]}"
    fi
    linha="- \`$espelho\`: $novos novos, $atualizados atualizados, $preservados preservados (origem reescrita), $sumiram que sumiram da origem e continuam aqui"
    echo "$linha" >> "$resumo"
    echo "$linha"
    if [ "$preservados" -gt 0 ] || [ "$sumiram" -gt 0 ]; then
        echo "::warning title=$espelho::a origem reescreveu ou apagou refs; ver o resumo do run"
    fi
done
