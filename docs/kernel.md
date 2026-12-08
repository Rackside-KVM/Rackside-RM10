# Kernel

Decisão (2026-12-06): o Rackside OS compila o próprio kernel a partir do fonte público da Rockchip
(`rockchip-linux/kernel`, ramo `develop-6.1`) e traz do fork da GL.iNet só o que for revisado e
necessário. Nenhum módulo sem fonte entra na imagem.

## O fonte publicado pela GL.iNet não é o kernel do aparelho

O espelho `Rackside-KVM/gl-inet-kernel-6.1` tem dois commits ("first commit" e "sync kernel source") e
é o Linux 6.1.118. O aparelho roda o 6.1.141. O kernel gravado no Comet não pode ser auditado a partir do
fonte publicado.

## O que a GL.iNet mudou

A árvore deles é o `develop-6.1` da Rockchip no commit `d2b4477a` (2025-06-20), o mais próximo entre os
1410 commits com o Linux 6.1.118, mais 304 arquivos (258 novos, 46 alterados). Revisão feita com
`git diff --no-renames d2b4477a gl/main`:

| Grupo | Arquivos | O que é | No Rackside OS |
| :--- | :--- | :--- | :--- |
| Wi-Fi AIC8800 | 138 | Driver do fabricante do chip, inteiro | Vem do fonte público do fabricante do chip, não desta cópia |
| Placa RM10 e configurações | 19 | Device tree (`rv1126bp-gl-rm10*`) e `defconfig` | Entra, revisado; sem os nós `*_token` (identidade de nuvem lida da partição 9) |
| Chip HDMI | 9 | Driver `lt6911uxc` reescrito (cerca de 4 mil linhas), divisor `lt86102sxe`, `gsv1127x` | Só o `lt86102sxe` entra; o chip HDMI usa o driver aberto da Rockchip (abaixo) e o `gsv1127x` não existe no RM10 |
| Telinha | 27 | Touchscreen, painel MIPI DSI, ajustes de DRM/VOP | Entra na fase 5 |
| USB gadget | 5 | HID acorda o computador ao escrever (`wakeup_on_write`, dwc2), CD-ROM virtual acima de 700 MB | Entra: útil ao KVM |
| Roteamento com vários gateways | 18 | Patches conhecidos de rotas e gateway morto (`RTNH_F_SUSPECT`, `ip_nat_route_input`) e o módulo `kmwan` | Fica de fora até a fase 4 (rede com cabo, Wi-Fi e modem) |
| Logos e scripts de imagem | 58 | Logos de boot da GL.iNet, `mkimg`, `resource_tool` | Logos saem; scripts só se o empacotamento precisar |

Procurei nas linhas novas endereços IP, domínios, URLs, senhas, chamadas de programas do espaço do usuário,
abertura de sockets e leitura de arquivos pelo kernel. Não encontrei nada fora do esperado: o Wi-Fi abre
os próprios arquivos de firmware e de MAC e tem um invólucro de `call_usermodehelper` que nunca é chamado.
Os nós `device_token`, `dev_token` e `custom_token` do device tree apontam para a partição 9, de onde o
`gl_hw_info` lê a identidade de nuvem do aparelho.

## Codificador de vídeo

No kernel da GL.iNet, o driver do codificador (`mpp_service` e `mpp_rkvenc2`) fica dentro do `kmpp.ko`,
fora da árvore e sem fonte. Sem ele, a MPP não inicia (testado em 2026-12-06). O kernel público tem o
mesmo driver aberto, em `drivers/video/rockchip/mpp`, com `rockchip,rkv-encoder-rv1126b`; a GL.iNet só
não ligou `CONFIG_ROCKCHIP_MPP_SERVICE`. O nosso kernel liga, e funciona no aparelho (abaixo).

## Primeiro kernel próprio no aparelho (2026-12-06)

Kernel `develop-6.1` da Rockchip em `77168c8d5` (Linux 6.1.172) com os patches de
[`patches/kernel`](../patches/kernel) e o fragmento [`rm10.config`](../patches/kernel/rm10.config).
Os arquivos do teste estão em [`teste/kernel-proprio`](../teste/kernel-proprio).

| Patch | Origem | O que faz |
| :--- | :--- | :--- |
| `0001` | GL.iNet | Placa RM10: device trees, `defconfig` e os limites de tensão e pinos da GL.iNet no `rv1126b.dtsi` (nos 3 conflitos com a Rockchip atual, fica a tabela da Rockchip) |
| `0002` | GL.iNet | Divisor HDMI `lt86102sxe` (alimentação e detecção do cabo; o serviço fechado que controla o divisor depende dele, rastreio #28) |
| `0003` | GL.iNet | USB gadget: HID acorda o computador. A mudança do CD-ROM acima de 700 MB saiu: só mudava o teste do tamanho e ainda cortava a imagem em 700 MB; o `0007` do PiKVM resolve |
| `0004` | nosso | `gpio-regulator`: regulador só com GPIO de habilitação falhava com `-ENOMEM` (a contagem de GPIOs negativa virava um pedido de memória gigante), e isso derrubava o chip HDMI |
| `0005` | nosso | Chip HDMI pelo driver aberto da Rockchip (`lt6911c.c`), com o que o RM10 precisa (abaixo) |
| `0006` | PiKVM | Mídia virtual: identificação separada para pendrive e CD-ROM (`inquiry_string_cdrom`), que o `kvmd-otg` grava; sem ela o gadget USB não sobe (`pikvm/packages`, `linux-rpi-pikvm/1101`) |
| `0007` | PiKVM | Mídia virtual: imagem maior que um CD vira DVD (`linux-rpi-pikvm/1102`) |

O fragmento liga o driver aberto do codificador (`ROCKCHIP_MPP_SERVICE`, `RKVENC2`, `JPGENC`) e a trava de
hardware (`HWSPINLOCK_ROCKCHIP`). Sem a trava, o leitor do OTP espera até o prazo de 10 s do kernel, o
relógio `pvtpll` liga com o bloco de energia já desligado e o chip trava (`SError`): foi a pane dos dois
primeiros boots. O kernel do aparelho tem a trava; o fonte publicado pela GL.iNet não liga.

**Como o teste roda sem risco.** O kernel de teste vai na partição `recovery` (a original está guardada
fora do aparelho) e o Comet reinicia nela uma vez só, pelo modo de reinício `recovery`. Qualquer
reinício seguinte volta ao kernel da GL.iNet. `panic=10` reinicia em caso de pane; um temporizador no boot
guarda o log em `/userdata` e reinicia em 10 minutos se ninguém confirmar o teste. O U-Boot do aparelho não
exige assinatura: não tem chave pública no device tree dele.

**Resultado.** Com o sistema da GL.iNet inteiro por cima, subiram Wi-Fi (MAC certo), SSH, kvmd, Janus,
nginx, `gl-pion` e o chip HDMI; nenhum dispositivo ficou esperando dependência. O `kmpp.ko` fechado não
carrega (versão de kernel diferente) e não faz falta.

**Vídeo, medido igual nos dois kernels** (2026-12-06, [`ab.sh`](../teste/kernel-proprio/ab.sh)): cinco
sessões seguidas de `ustreamer` com H.264 pela MPP, cada uma como o kvmd abre (acorda o divisor HDMI,
abre, fecha), 8 s de intervalo, Mac em 3840x2160 a 30 quadros:

| Medida | Kernel da GL.iNet (6.1.141) | Nosso kernel (6.1.172) |
| :--- | :--- | :--- |
| Sessões que recebem vídeo | 1 de 5 (as outras ficam sem quadro, com o formato certo detectado) | 5 de 5 |
| Primeiro quadro | 0,2 a 0,3 s | 0,3 a 0,45 s |
| Quadros por segundo | 30 | 30 |
| CPU do `ustreamer` | 37 a 38% de um núcleo | 8 a 10% de um núcleo |

No nosso, 10 s gravados dão 300 quadros H.264 4K válidos (Constrained Baseline, nível 5.1, um quadro I a
cada 60). A falha de reabrir a captura é do kernel da GL.iNet; no nosso, o driver de captura atual da
Rockchip não tem o problema.

Ainda não é o kernel final:

- Telinha apagada: os drivers dela (painel DSI, toque) entram na fase 5.
- Para este teste, ficaram como no aparelho: o Wi-Fi da cópia da GL.iNet, o `gl-hw-info` e os nós
  `*_token` do device tree. Depois (2026-12-06 e 07) o Wi-Fi passou para o fonte público, com o MAC lido
  da partição de fábrica, e os cinco nós de token saíram do device tree: nenhum programa da imagem lê
  `/proc/gl-hw-info/*_token` (eram a identidade da nuvem). O `gl-hw-info` fica até a fase 2 (rastreio
  #30), com `device_cert`, que o `S40aic8800` da GL.iNet só confere se existe.
- `kmwan` não compila sem os patches de roteamento (fica para a fase 4).

**Achado no caminho.** No kernel da GL.iNet, abrir `/dev/video0` com o `v4l2-ctl` sem passar pelo
`ustreamer` derruba o aparelho (ponteiro nulo em `rkcif_queue_setup`). O driver da Rockchip atual já tem a
correção (`afd39d5`, "rkcif fix crash due to illegal pointer").

O RM10 não tem ventoinha: o nó `gl-fan` está comentado no device tree da GL.iNet, e o driver que eles
ligam no `defconfig` carrega sem dispositivo. O resfriamento é passivo; sob calor, o kernel só baixa a
frequência da memória (`devfreq-dmc`) e do codificador (`rkvenc`). O driver não entra no nosso kernel.

## O kernel do aparelho comparado ao nosso (2026-12-06)

O fonte do 6.1.141 não foi publicado e a imagem não traz a configuração embutida (`IKCONFIG`). A
comparação usa os nomes de função: `/proc/kallsyms` do aparelho contra o `System.map` do nosso, com cada
função mapeada para a opção de configuração que a compila.

- **Configuração.** O kernel do aparelho liga bem mais que o `defconfig` publicado: zram, firewall IPv6,
  `ipset`, filas de rede (`tc`), adaptadores serial USB, modem USB, áudio USB. O `rm10.config` liga
  esses grupos, porque o sistema usa (zram no boot, `ip6tables`, VPNs) ou porque servem ao KVM (console
  serial de servidores, modem). Ficam de fora os drivers de placas de som de estúdio, o caminho de vídeo
  das câmeras (`DVBM`, ISP), LEDs (o RM10 não tem LED; o serviço de LED da GL.iNet só roda no RM1) e o
  motor de criptografia (sem nó no device tree do RM10).
- **Driver do chip HDMI.** O do aparelho é o publicado pela GL.iNet com duas funções a mais
  (`lt6911c_set_nocable` e `plugin_detect_irq_handler`, tratamento de cabo desligado). A reescrita da
  GL.iNet (`lt6911uxc.c`) deriva do driver aberto da Rockchip para o mesmo chip
  (`drivers/media/i2c/lt6911c.c`, compatível `lontium,lt6911c`). Nenhum dos dois mexe no chip ao iniciar
  ou parar o vídeo.
- **`/dev/crypto`.** O `defconfig` da GL.iNet liga o `cryptodev`, que cria `/dev/crypto` com permissão
  para qualquer usuário (`crw-rw-rw-`). Nenhum programa nem biblioteca da imagem abre o dispositivo. O
  nosso kernel desliga `CONFIG_CRYPTO_DEV_ROCKCHIP_DEV` e mantém o motor de criptografia só para o
  próprio kernel (2026-12-07).

Com a configuração completa, no aparelho: zram ativo, `ip6tables` e `tc` funcionando, nenhum dispositivo
esperando dependência, e vídeo 1080p a 60 quadros em três sessões seguidas, primeiro quadro em até 0,3 s
e `ustreamer` com 8% de um núcleo (36% no kernel da GL.iNet, na mesma resolução).

## Driver do chip HDMI: o aberto da Rockchip, sem código da GL.iNet (2026-12-06)

O chip HDMI (LT6911C) usa o `drivers/media/i2c/lt6911c.c` da Rockchip, com o patch `0005`. A reescrita da
GL.iNet (`lt6911uxc.c`, derivada dele) sai da imagem.

| | Rockchip original | Com o `0005` |
| :--- | :--- | :--- |
| Resolução | lista fixa até 1920x1080 | qualquer tamanho de 640x480 a 3840x2160 (4K30 é o limite do chip, HDMI 1.4) |
| Alimentações do chip (`avdd`, `dovdd`, `dvdd`) | não liga | liga no probe |
| Entrada medida (`0xD283`) | `0x10`: no RM10 os totais vêm errados e a interrupção de troca de resolução não chega | `0x11`, a entrada HDMI |
| Sinal já presente no boot | só lê depois de uma interrupção | lê uma vez no fim do probe |
| Consulta de resolução sem sinal | devolve a última | `-ENOLINK` |
| Intervalo de quadro | o do modo da lista | o do sinal medido |

O device tree do chip também é nosso: interrupção em `gpio4 PA3`, reset em `gpio4 PA2`. O pino de detecção do
cabo (`gpio4 PA6`) fica com o nó do divisor, então o driver considera o cabo sempre presente.

Testado no aparelho: no boot leu 1080p60; reconectando o cabo, respondeu "sem sinal" durante a troca e
depois 3840x2160 a 30 quadros, com totais (4400x2250) e relógio de pixel (297 MHz) certos. Com o
`ustreamer`, três sessões seguidas em 4K30, primeiro quadro em 0,3 s e nenhuma falha.

A série de patches aplicada do zero sobre `77168c8d5` gera o mesmo driver e device tree; o kernel dela
subiu no aparelho e capturou 1080p60 em três sessões seguidas.

Com o driver da Rockchip, a consulta padrão de resolução (`VIDIOC_SUBDEV_QUERY_DV_TIMINGS`) funciona no
subdispositivo do chip. O `/dev/video0` (`rkcif`) não a repassa, então o `ustreamer` continua indo ao
subdispositivo (`--subdev`); agora ele pode usar a consulta padrão em vez do formato.

O script de HDMI da GL.iNet (`S23hdmi`) reconhece o chip pelo nome `lt6911`; com o driver da Rockchip o nome é
`lt6911c`, o script cai em "aparelho desconhecido" e não tenta regravar o firmware do chip.

## Toque da telinha (2026-12-07)

O painel da telinha e o toque são o mesmo chip, um SPD2010 da Solomon Systech: imagem por DSI, toque
por I2C (`5-0053`). Dois patches nossos:

- **`0008`, driver novo e curto.** Só lê toques (até 5 dedos, protocolo multitoque B). O protocolo I2C
  segue o driver da GL.iNet (GPL-2.0, perto de 6.000 linhas), sem o que ele tem a mais: carga de
  firmware, dispositivo de acesso a registradores pelo usuário, modos de teste e arquivos lidos do
  disco. Como o toque só responde com o painel ligado, e o painel liga depois do probe, o driver
  tenta de novo em segundo plano a cada meio segundo (5 s depois de 20 tentativas). Ele só reseta o
  chip quando o chip responde.
- **`0009`, reset do painel em nível baixo.** A GL.iNet declara o reset do painel como ativo em nível
  alto e inverte a lógica no `panel-simple.c` do kernel dela. O driver da Rockchip segue o device tree,
  e o painel (com o toque junto) ficava preso em reset. Corrigido no device tree, que passa a dizer o
  que o hardware é.

Medido no aparelho: o toque sobe sozinho no boot, cerca de 0,9 s depois do painel (`event2`, área
180x454, em pé como o painel). Desligar o painel (`fb0/blank`) reseta o toque junto. Por isso a tela
só deve apagar pela luz de fundo, para continuar acordando com um toque.
