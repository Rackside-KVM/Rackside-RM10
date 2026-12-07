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
| Chip HDMI | 9 | Driver `lt6911uxc` reescrito (cerca de 4 mil linhas) | Entra, revisado |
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
[`patches/kernel`](../patches/kernel) e o fragmento [`rackside.config`](../patches/kernel/rackside.config).
Os arquivos do teste estão em [`teste/kernel-proprio`](../teste/kernel-proprio).

| Patch | Origem | O que faz |
| :--- | :--- | :--- |
| `0001` | GL.iNet | Placa RM10: device trees, `defconfig` e os limites de tensão e pinos da GL.iNet no `rv1126b.dtsi` (nos 3 conflitos com a Rockchip atual, fica a tabela da Rockchip) |
| `0002` | GL.iNet | Chip HDMI: `lt6911uxc` reescrito, `lt86102sxe` (divisor HDMI) e `gsv1127x` |
| `0003` | GL.iNet | USB gadget: HID acorda o computador, CD-ROM virtual acima de 700 MB |
| `0004` | nosso | `gpio-regulator`: regulador só com GPIO de habilitação falhava com `-ENOMEM` (a contagem de GPIOs negativa virava um pedido de memória gigante), e isso derrubava o chip HDMI |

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
  `*_token` do device tree. O kernel final usa o Wi-Fi do fonte público (que precisa receber o MAC do
  aparelho: o `connman` guarda a rede pelo MAC) e tira os nós de token.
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
  `ipset`, filas de rede (`tc`), adaptadores serial USB, modem USB, áudio USB. O `rackside.config` liga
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
  para qualquer usuário, no kernel original e no nosso. Fica para revisão de segurança.

Com a configuração completa, no aparelho: zram ativo, `ip6tables` e `tc` funcionando, nenhum dispositivo
esperando dependência, e vídeo 1080p a 60 quadros em três sessões seguidas, primeiro quadro em até 0,3 s
e `ustreamer` com 8% de um núcleo (36% no kernel da GL.iNet, na mesma resolução).

## Driver do chip HDMI: o da Rockchip não substitui o da GL.iNet (2026-12-06)

| | Rockchip (`lt6911c.c`) | GL.iNet (`lt6911uxc.c`) |
| :--- | :--- | :--- |
| Resolução máxima | 1920x1080 (lista fixa de modos) | 3840x2160 |
| Alimentações do chip (`avdd`, `dvdd`) | não liga | liga |
| Consulta de resolução (`query_dv_timings`) e aviso de troca | tem | não tem |
| `name`, `version` e `reset` no sysfs (usados pelos scripts de HDMI) | não tem | tem |

Os dois leem os mesmos registradores do chip. O da Rockchip não serve ao RM10 sem trazer 4K e as
alimentações, que é o que a reescrita da GL.iNet já faz; ela fica.

A consulta de resolução no driver do chip ajudaria pouco: o driver de captura (`rkcif`) não a repassa
pelo `/dev/video0`, então o `ustreamer` continua falando com o subdispositivo do chip (`--subdev`). O que
ela traria é o "sem sinal": hoje o chip mantém o último modo quando o cabo sai. Fica como melhoria
possível, um patch pequeno sobre o da GL.iNet (`query_dv_timings` respondendo `-ENOLINK` sem sinal).
