# Patches

O Rackside OS usa o PiKVM original e o kernel público da Rockchip, e guarda aqui só o que o Comet
precisa e eles não têm. Cada pasta tem o nome do projeto de origem; cada seção diz em cima de qual
commit os patches foram feitos.

## ustreamer

`0001-rockchip-mpp-nv12-subdev.patch`, sobre `pikvm/ustreamer` `922590b` (6.67, 2026-12-06). Faz três
coisas, que ainda podem virar patches separados (para a contribuição ao PiKVM, rastreio #15):

- **Codificador H.264 pela MPP** aberta da Rockchip (`rockchip-linux/mpp`), escolhido com
  `--h264-m2m-device=mpp` e compilado com `MK_WITH_MPP=1`. O quadro vai da captura para o codificador
  por DMA, sem cópia.
- **Formato NV12**, o que a captura HDMI do Comet entrega: na captura, no JPEG da CPU (capturas de tela e
  modo MJPEG) e no cálculo de alinhamento.
- **`--subdev`**: lê a resolução e a taxa do chip HDMI pelo formato do subdispositivo, para chips que não
  respondem a `QUERY_DV_TIMINGS` (o LT6911C do Comet), e confere o formato uma vez por segundo, porque o
  chip não avisa a troca e mantém o modo antigo enquanto está sem sinal.

Medido no aparelho em 2026-12-06, com o HDMI em 3840x2160 a 30 quadros:

| Medida | Resultado |
| :--- | :--- |
| Quadros | 300 em 10 s (30 por segundo) |
| Taxa | 20 Mbps, a pedida |
| Fluxo | H.264 Constrained Baseline, nível 5.1, válido no ffprobe |
| CPU | 44% de um núcleo (11% do total) |

Compilação usada no teste: container `debian:trixie-slim` arm64 (mesma glibc 2.41 do aparelho), com os
cabeçalhos de `rockchip-linux/mpp` e ligado à `librockchip_mpp` da própria imagem.

### Com o Janus, no navegador (2026-12-06)

O Janus e o `kvmd-media` da imagem do fabricante leem a memória compartilhada na versão 8 (`ustreamer`
6.37 do fabricante); o PiKVM 6.67 usa a versão 11. Para o teste, o plugin `janus/` do mesmo commit do
`ustreamer` foi compilado contra os cabeçalhos do Janus 1.3.1 (a versão do aparelho), sem mudança no
código, e o kvmd e o `kvmd-janus` do aparelho foram apontados para os binários novos pelo
`override.yaml`.

Resultado na web do PiKVM (porta 8888), modo WebRTC H.264: vídeo 4K30, `ustreamer` com 9% de um núcleo
e Janus com 10%. Com o padrão do kvmd, 2 Mbps, a imagem ficou mais comprimida e o atraso pareceu maior
que o da web do fabricante; com 20 Mbps (a taxa que o fabricante usa em 4K), o usuário avaliou os dois
como iguais ao do fabricante. O padrão do Rackside OS em 4K deve ser 20 Mbps.

### Troca de resolução e JPEG (2026-12-06)

Com `--dv-timings --subdev=/dev/v4l-subdev5`, trocando a saída do Mac ligado ao Comet entre 4K30 e
1080p60 de verdade (não a escala do macOS):

| Troca | Volta em | Depois |
| :--- | :--- | :--- |
| 4K30 → 1080p60 | cerca de 1 s | 60 quadros por segundo capturados e codificados em H.264 |
| 1080p60 → 4K30 | cerca de 2 s | 30 quadros por segundo em 4K |

Captura de tela (`/snapshot`) a partir de NV12: JPEG 3840x2160 com as cores certas, de 0,06 a 0,3 s.
Modo MJPEG em 4K: cerca de 12 quadros por segundo com 4 trabalhadores na CPU.

O caminho `/dev/v4l-subdev5` vem da ordem do device tree; o certo é achar o subdispositivo pelo nome
(`lt6911c`) quando o sistema for montado.

- Enquanto o teste roda, a web do fabricante (443) fica sem vídeo: o `gl-pion` e o `kvmd-media` só leem
  a versão 8.

## kvmd

Sobre `pikvm/kvmd` `8cde212d` (4.242, 2026-12-06), um patch por assunto, gerados com `git format-patch`:

| Patch | O que faz |
| :--- | :--- |
| `0001` | Usa o nome padrão da biblioteca (`libc.so.6`, `libxkbcommon.so.0`) quando `find_library()` falha: o Comet não tem `ldconfig`, `gcc` nem `ld` |
| `0002` | Aceita `kvmd/info/hw/vcgencmd_cmd: []`, porque o `vcgencmd` só existe no Raspberry Pi |
| `0003` | Lista os extras sem systemd; sem ele, um extra instalado é considerado ligado |
| `0004` | Reconecta a USB quando a imagem ligada é de outro tipo (CD ou pendrive): o computador só lê o tipo ao conectar |

O kvmd original pede Python 3.14 e usa recursos do 3.13 em diante: não roda no Python 3.12 da imagem do
fabricante. A montagem do sistema (fase 4) precisa de Python 3.14.

### No aparelho (2026-12-06)

Teste ao lado do sistema do fabricante, sem mexer nele: o kvmd 4.242 roda de `/userdata/rackside-test`
com um Python 3.14 independente (`python-build-standalone`) e as bibliotecas do kvmd, e a web original
sobe num nginx próprio na porta 8889. Os arquivos estão em [`teste/kvmd-original`](../teste/kvmd-original).
O kvmd do fabricante fica parado durante o teste.

Funcionou: login com a senha da web do fabricante (o mesmo `htpasswd`), vídeo WebRTC H.264 em 4K pelo
`ustreamer` com MPP, teclado e mouse USB (o gadget do fabricante tem os mesmos relatórios HID do
PiKVM com roda horizontal) e o terminal (extra `kvmd-webterm` 0.53, de `pikvm/packages`). O app Rackside,
entrando pela porta 443 do fabricante, também funcionou com vídeo, teclado e mouse, porque aquele nginx
repassa para os mesmos sockets: o app já fala com o kvmd original sem mudança.

Ainda não: mídia virtual (o PiKVM espera o gadget USB `kvmd` e o fabricante monta `rockchip`), ATX,
página de log (o PiKVM lê o journal do systemd; o teste usa um substituto que só avisa a falta).

**Segurança.** O kvmd original dá acesso sem senha a quem conecta como `root` pelo socket UNIX
(`kvmd/auth/usc/kvmd_users`). Se o nginx roda como `root`, como no sistema do fabricante, toda requisição
da web entra sem login. No teste isso aconteceu por alguns minutos na rede local, até ser visto e
desligado com `kvmd_users: []`. No sistema montado, o nginx precisa rodar com usuário próprio, como no
PiKVM, ou essa opção precisa ficar vazia.

## kernel

Sobre `rockchip-linux/kernel` `develop-6.1` `77168c8d5` (Linux 6.1.172), aplicados em ordem com
`git apply`, mais o fragmento `rm10.config` sobre o `rv1126bp_gl_rm10_defconfig`. Três patches vêm
do fork da GL.iNet (placa, divisor HDMI, USB), quatro são nossos (`0004`, `gpio-regulator`; `0005`, chip
HDMI pelo driver aberto da Rockchip; `0008`, toque da telinha; `0009`, reset do painel da telinha) e dois são do kernel do PiKVM (`0006`
e `0007`, mídia virtual; `pikvm/packages` `f8291808`, `packages/linux-rpi-pikvm`, sem mudança). O
`0008` é um driver novo e curto para o SPD2010: segue o protocolo I2C do driver da GL.iNet (GPL-2.0),
sem a carga de firmware, o acesso a registradores pelo usuário e os modos de teste dele. O
`0009` declara o reset do painel em nível baixo, como o hardware é: a GL.iNet declara nível alto e
inverte a lógica no `panel-simple.c` deles, e com o driver da Rockchip o painel e o toque (o mesmo
chip) ficavam presos em reset. O que cada um faz
e o teste no aparelho estão em [docs/kernel.md](../docs/kernel.md).

## aic8800

Driver do Wi-Fi (AIC8800D80 por SDIO), do fonte público da AICSemi: `radxa-pkg/aic8800`, commit
`5562c25`, pasta `src/SDIO/driver_fw/driver/aic8800`, versão 6.4.3.0 (a mesma que a GL.iNet usa, numa
revisão mais nova). Compilado fora da árvore do kernel com:

```sh
make -C <saída do kernel> M=<pasta do driver> CONFIG_PLATFORM_ROCKCHIP2=y CONFIG_PLATFORM_UBUNTU=n \
    CONFIG_AIC_WLAN_SUPPORT=m CONFIG_AIC8800_WLAN_SUPPORT=m CONFIG_AIC8800_BTLPM_SUPPORT=m modules
```

Os caminhos do patch partem da raiz do repositório de origem, como o Buildroot aplica
(`BR2_GLOBAL_PATCH_DIR` aponta para `patches/`). O pacote (`br2-external/package/aic8800`) compila com
`CONFIG_AIC_FW_PATH="/lib/firmware/aic8800D80"`.

`0001-linux-sem-android.patch` tira o `ANDROID_PLATFORM`, que escolhe a API do cfg80211 do Android e
não compila num kernel Linux comum (a GL.iNet fez o mesmo). A única outra mudança da cópia da GL.iNet,
ler o MAC de um arquivo criado pelo `gl-hw-info`, não entra: o MAC vem de
[scripts/aparelho/wifi-mac.sh](../scripts/aparelho/wifi-mac.sh), que lê a partição de fábrica. O
firmware do chip vem da camada OEM. Testado no aparelho em 2026-12-06 e 07 (conecta sozinho, MAC certo).

## janus-gateway

`0001-js-module-and-ice-servers.patch` é o `0001-js.patch` do pacote `janus-gateway-pikvm` do PiKVM
(`pikvm/packages`, commit `307448b`), sem mudança: o `janus.js` vira módulo ES (a web do kvmd o importa) e
aceita os servidores ICE como função. O pacote `br2-external/package/pikvm-janus` monta o Janus no mesmo
commit (`53b4173`, 1.4.2) e com as mesmas opções do PiKVM, e põe ao lado o `adapter.js` da versão 9.0.6
do `webrtcHacks/adapter` (o PiKVM baixa o `adapter-latest.js` sem versão fixa).

## buildroot

Correções no próprio Buildroot 2026.02.3, aplicadas pelo `scripts/sistema.sh` sobre a versão limpa antes de
cada montagem. Cada uma é a mudança que o Buildroot faria; sai daqui quando uma versão nova do 2026.02 a trouxer.

| Patch | O que faz |
| :--- | :--- |
| `0001` | nginx 1.30.2 para 1.30.8: a 1.30.2 tem seis avisos de segurança abertos no nginx.org (corrigidos na 1.30.7 e na 1.30.8). Assinatura do arquivo conferida com a chave de Sergey Kandaurov publicada no nginx.org |

## python-yarl e python-propcache

O backend de build das duas (aio-libs) copia o fonte para `/tmp/.tmp-<nome>-pep517-<aleatório>` e compila
lá, e o C gerado pelo Cython guarda esse caminho: duas montagens do mesmo commit davam binários diferentes
(a prova de reprodutibilidade achou só esses dois arquivos). O `0001` de cada uma compila no próprio
fonte, que o Buildroot sempre extrai limpo.
