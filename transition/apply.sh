#!/bin/sh
# Aplica as mudanças sobre um rootfs já desempacotado.
# Uso: aplicar.sh <raiz-do-rootfs> <pasta-do-repositorio>
# Para no primeiro problema: caminho ausente, texto que não bate, chave já presente.
set -eu

ROOT=$1
REPO=$2
. "$REPO/config/marca.env"
. "$REPO/config/base.env"
: "${SOURCE_DATE_EPOCH:?defina SOURCE_DATE_EPOCH para o build ser reproduzível}"

tocados=""
marcar() { tocados="$tocados $1"; }

# 1. Remoções da lista.
grep -v -e '^[[:space:]]*#' -e '^[[:space:]]*$' "$REPO/config/remover.txt" | while read -r p; do
    case "$p" in /*|*..*) echo "caminho inválido na lista: $p" >&2; exit 1;; esac
    if [ ! -e "$ROOT/$p" ] && [ ! -L "$ROOT/$p" ]; then
        echo "não existe na imagem base: $p" >&2
        exit 1
    fi
    rm -rf "$ROOT/$p"
    echo "removido: $p"
done
for p in $(grep -v -e '^[[:space:]]*#' -e '^[[:space:]]*$' "$REPO/config/remover.txt"); do
    marcar "$(dirname "$p")"
done

# 2. Scripts de inicialização que outros programas chamam viram stubs.
#    A telinha executa S99gl-cloud start|stop|restart e S99rtty stop.
for servico in S99gl-cloud S99rtty; do
    alvo="$ROOT/etc/init.d/$servico"
    [ -f "$alvo" ] || { echo "não existe: etc/init.d/$servico" >&2; exit 1; }
    cat > "$alvo" <<EOF
#!/bin/sh
# $servico foi removido deste firmware ($MARCA_NOME, $MARCA_URL).
# O script continua aqui, sem efeito, porque outros programas do sistema o chamam.
logger -t firmware "$servico \$1 ignorado: serviço removido" 2>/dev/null || true
exit 0
EOF
    chmod 0755 "$alvo"
    marcar "etc/init.d/$servico"
done

# 3. Nuvem desligada no padrão de fábrica, para a telinha mostrar o estado certo.
conf="$ROOT/etc/glinet/gl-cloud.conf"
[ "$(grep -c '"enable": true' "$conf")" = 1 ] || { echo "gl-cloud.conf não tem o formato esperado" >&2; exit 1; }
sed -i 's/"enable": true/"enable": false/' "$conf"
marcar etc/glinet/gl-cloud.conf

# 4. connman sem checagem de conectividade em servidor externo.
mc="$ROOT/etc/connman/main.conf"
grep -q '^\[General\]$' "$mc" || { echo "main.conf sem [General]" >&2; exit 1; }
if grep -q 'EnableOnlineCheck' "$mc"; then echo "main.conf já define EnableOnlineCheck" >&2; exit 1; fi
sed -i 's/^\[General\]$/[General]\nEnableOnlineCheck = false/' "$mc"
marcar etc/connman/main.conf

# 5. Divisor HDMI: o programa aberto (src/lt86102d, compilado por compilar.sh em /obj) no lugar do
#    lt86102sxe_setup fechado. O nome antigo fica como link, porque o init (S52lt86102_setup), o kvmd
#    (main.yaml) e o webrtc_client chamam o programa e mandam sinais a ele por esse nome.
bin=${OBJ:-/obj}/lt86102d
[ -x "$bin" ] || { echo "não achei $bin (o build.sh compila antes)" >&2; exit 1; }
[ -f "$ROOT/usr/sbin/lt86102sxe_setup" ] || { echo "não existe: usr/sbin/lt86102sxe_setup" >&2; exit 1; }
install -o 0 -g 0 -m 0755 "$bin" "$ROOT/usr/sbin/lt86102d"
rm "$ROOT/usr/sbin/lt86102sxe_setup"
ln -s lt86102d "$ROOT/usr/sbin/lt86102sxe_setup"
marcar usr/sbin/lt86102d
marcar usr/sbin/lt86102sxe_setup

# 6. Identificação do build no aparelho.
cat > "$ROOT/etc/firmware-build" <<EOF
NOME=$MARCA_NOME
URL=$MARCA_URL
BASE=$BASE_ARQUIVO
BASE_SHA256=$BASE_SHA256
EOF
chmod 0644 "$ROOT/etc/firmware-build"
marcar etc/firmware-build

# 7. Datas fixas em tudo o que foi criado ou mexido, para o resultado ser reproduzível.
for p in $tocados; do
    while [ -n "$p" ] && [ "$p" != "." ]; do
        [ -e "$ROOT/$p" ] && touch -h -d "@$SOURCE_DATE_EPOCH" "$ROOT/$p"
        p=$(dirname "$p")
    done
done
touch -h -d "@$SOURCE_DATE_EPOCH" "$ROOT"
echo "mudanças aplicadas"
