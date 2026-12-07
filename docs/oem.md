# Camada OEM

A camada OEM é o que não temos como refazer a partir de fonte publicado. A lista exata, com a categoria
de cada item, fica em [config/oem.txt](../config/oem.txt):

- `permanente`: hardware ou fornecedor do chip, que continua mesmo no sistema próprio (fase 2 em diante);
- `transitorio`: aplicativo do fabricante que as fases 2 a 4 vão substituir;
- `desenvolvimento`: ferramenta de teste sem fonte publicado. Não vai para a imagem do usuário, mas fica
  guardada para testar tela, toque, botão, vídeo e áudio no aparelho enquanto refazemos os aplicativos.

## Onde fica

- `./build.sh oem <imagem-oficial.img> <saída>` extrai a camada da imagem oficial, sem alterar nada, e
  gera `MANIFESTO.sha256`. Rodar de novo sobre a mesma imagem gera os mesmos arquivos.
- A extração da 1.10.3 está guardada num repositório privado, de uso pessoal do dono do aparelho, junto
  com a imagem oficial inteira (anexada a uma release). Este repositório não redistribui os binários.

Assim o aparelho continua recuperável, e o sistema continua montável, mesmo que o fabricante tire a
imagem do ar.

## O que foi medido (firmware 1.10.3, dezembro de 2026)

### O fonte publicado não é o que foi compilado

A imagem traz em `/etc/manifest` o commit interno usado em cada componente. Nenhum dos commits
principais está no fonte que o fabricante publicou:

| Componente | Commit da imagem | Está no fonte publicado? |
| :--- | :--- | :--- |
| kernel-6.1 | `ed492b125f04` (2026-09-10) | Não. O publicado é a 6.1.118, de 2026-09-02; o aparelho roda a 6.1.141 |
| buildroot | `771603ddb9` (2026-09-29) | Não |
| kvmd | `2d8a03fa` (2026-09-10) | Não. O publicado vai até a 1.10.0 |
| kvmd-bin | `f734fb6` (2026-11-21) | Não. São os `.pyc` da 1.10.3, sem fonte |

### Kernel

A descrição de hardware gravada na partição `boot` foi comparada nó a nó com as variantes do RM10 no
fonte publicado. A mais próxima é `rv1126bp-gl-rm10.dts`. O que muda:

- tabelas de frequência e tensão do processador (OPP, OTP, PVTPLL). Isso é do chip, e está no kernel
  público da Rockchip (`rockchip-linux/kernel`, ramo `develop-6.1`, versão 6.1.172);
- três detalhes da placa, que refazemos à mão: o nó `gl_hw/capability_data` (o modelo e os chips da
  placa) e a ativação de `hwspinlock@21210000` e `iommu@22002000`.

O kernel, portanto, se remonta com o fonte do fabricante para a placa, o kernel da Rockchip para o chip e
o kernel.org para as correções. A exceção são os módulos de vídeo `rockit` e `kmpp`, que não têm fonte e
entram na camada OEM.

### Quem usa as bibliotecas da Rockchip

Nenhum dos programas que rodam no uso normal (`gl-pion`, `kvmd-media`, `janus`, kvmd) carrega as
bibliotecas de vídeo da Rockchip. Elas são usadas por:

- `rkipc`, que o kvmd liga no modo câmera USB;
- `rkaiq_3A_server` e `rknn_server`, serviços do ISP e da NPU;
- os programas de teste e amostra, que o build tira da imagem do usuário (ver
  [removidos.md](removidos.md)) e a camada OEM guarda na categoria `desenvolvimento`.

Caminho do vídeo, medido com a transmissão ligada: o `ustreamer` lê `/dev/video0` (captura HDMI),
codifica em H.264 pelo módulo de kernel `kmpp` com o RGA e grava em memória compartilhada
(`/dev/shm/kvmd::ustreamer::h264`), de onde o `gl-pion` lê e envia ao navegador por WebRTC. O
`kvmd-media` não participa do vídeo. O `ustreamer` é o do PiKVM (GPL-3), na versão 2.46.1 compilada pelo
fabricante a partir de um commit interno não publicado; por isso entra como transitório.

A carga média fica em torno de 9 com o aparelho parado porque nove threads de kernel do Rockit (`venc`,
`vpss`, `vvi_thread`, `valloc` e outras) ficam sempre em estado D, que o Linux conta na carga. A CPU fica
mais de 90% ociosa mesmo transmitindo 4K; não é consumo real.

### Firmware de chips

- **Wi-Fi e Bluetooth (AICSemi AIC8800)**: o firmware roda dentro do chip, não no Linux. O driver, que é
  aberto, só o entrega ao chip quando liga. Como em qualquer distribuição Linux, ninguém reescreve isso.
- **Captura HDMI (Lontium LT6911C)**: o firmware também fica dentro do chip, e nós não mexemos nele.
  `lt6911c_upgrade` é a ferramenta de manutenção (firmware, EDID e chave HDCP); não roda no uso normal.
- **Saída HDMI de passagem (LT86102SXE)**: `lt86102sxe_setup` foi reescrito em código aberto
  ([src/lt86102d](../src/lt86102d)) e saiu da camada OEM (rastreio #28).

### Partição `oem`

Só tem mídia de teste de fábrica (vídeo, imagem, áudio, uma ROM e um padrão de teste). Não serve para o
KVM e não entra na camada OEM.

## Pendências

- O manifesto cita componentes que não foram achados no rootfs com esses nomes (`clip_match`,
  `ocr-service`, `remote-uvc`, `uMTP-Responder`, `recovery-led-display`, `gl-kvm-bluetooth`). Podem
  estar na partição `recovery` ou com outro nome; a imagem inteira guardada cobre isso até serem localizados.
