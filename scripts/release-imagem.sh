#!/bin/sh
# Assina uma imagem montada e a anexa à release da sua versão no GitHub.
# Uso: scripts/release-imagem.sh <rootfs.squashfs> [--sem-enviar]
#   Lê nome, versão e build do os-release de dentro da imagem; a versão tem de ser de release (X.Y.Z, sem
#   -dev) e a tag vX.Y.Z tem de existir no GitHub. Gera, ao lado da imagem:
#     <arquivo>-X.Y.Z.squashfs  a imagem com o nome da versão
#     manifest.json             name, version, build, image, size, sha256
#     manifest.json.sig         assinatura ML-DSA-65 (pós-quântica, FIPS 204) do manifest, pela chave do projeto
#   e envia os três para a release (gh release upload, substituindo os que já estiverem lá).
#   --sem-enviar  só gera e confere, para testar.
# Chave privada: RELEASE_KEY ou ~/.config/rackside/release-key-ml-dsa-65.pem. A pública, que o aparelho usa para
# conferir, é config/release-key.pub.pem; a assinatura é conferida com ela antes de enviar.
set -eu

[ $# -ge 1 ] || { echo "uso: $0 <rootfs.squashfs> [--sem-enviar]" >&2; exit 2; }
repo=$(cd "$(dirname "$0")/.." && pwd)
imagem=$1
enviar=1
[ "${2:-}" = "--sem-enviar" ] && enviar=0
chave=${RELEASE_KEY:-$HOME/.config/rackside/release-key-ml-dsa-65.pem}
publica=$repo/config/release-key.pub.pem
. "$repo/config/marca.env"

[ -r "$imagem" ] || { echo "sem imagem: $imagem" >&2; exit 1; }
[ "$(head -c 4 "$imagem")" = hsqs ] || { echo "$imagem não é squashfs" >&2; exit 1; }
[ -r "$chave" ] || { echo "sem chave privada: $chave" >&2; exit 1; }

campo() { unsquashfs -cat "$imagem" usr/lib/os-release | sed -n "s/^$1=\"\{0,1\}\([^\"]*\)\"\{0,1\}$/\1/p"; }
nome=$(campo NAME)
versao=$(campo VERSION_ID)
build=$(campo BUILD_ID)
case "$versao" in
	*-*|'') echo "a imagem é $versao, não uma versão de release: monte no commit da tag" >&2; exit 1 ;;
esac
case "$build" in
	*+) echo "a imagem foi montada com mudança não commitada ($build)" >&2; exit 1 ;;
esac

saida=$(dirname "$imagem")
arquivo="$MARCA_ARQUIVO-$versao.squashfs"
cp "$imagem" "$saida/$arquivo"
tamanho=$(wc -c < "$saida/$arquivo" | tr -d ' ')
soma=$(shasum -a 256 "$saida/$arquivo" | cut -d' ' -f1)
python3 -c 'import json, sys; print(json.dumps(dict(zip(
	["name", "version", "build", "image", "size", "sha256"],
	sys.argv[1:4] + [sys.argv[4], int(sys.argv[5]), sys.argv[6]])), indent=1))' \
	"$nome" "$versao" "$build" "$arquivo" "$tamanho" "$soma" > "$saida/manifest.json"
openssl pkeyutl -sign -inkey "$chave" -rawin -in "$saida/manifest.json" -out "$saida/manifest.json.sig"
openssl pkeyutl -verify -pubin -inkey "$publica" -rawin -in "$saida/manifest.json" \
	-sigfile "$saida/manifest.json.sig" > /dev/null \
	|| { echo "a assinatura não confere com $publica: chave errada?" >&2; exit 1; }
echo "$nome $versao ($build): $arquivo, $tamanho bytes, assinado"

[ "$enviar" = 1 ] || exit 0
slug=$(echo "$MARCA_URL" | sed -n 's#^https://github.com/##p')
gh release view "v$versao" --repo "$slug" > /dev/null \
	|| { echo "não há release v$versao em $slug" >&2; exit 1; }
gh release upload "v$versao" --repo "$slug" --clobber \
	"$saida/$arquivo" "$saida/manifest.json" "$saida/manifest.json.sig"
echo "enviado para a release v$versao"
