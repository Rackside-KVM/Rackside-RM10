# Patches sobre o PiKVM

O Rackside OS usa o PiKVM original e guarda aqui só o que o Comet precisa e o PiKVM não tem. Cada pasta
tem o nome do projeto do PiKVM; cada patch diz em cima de qual commit foi feito.

## ustreamer

`0001-codificador-h264-mpp.patch`, sobre `pikvm/ustreamer` `922590b` (6.67, 2026-12-06).

Codificador H.264 pela MPP aberta da Rockchip (`rockchip-linux/mpp`), escolhido com
`--h264-m2m-device=mpp` e compilado com `MK_WITH_MPP=1`. Também acrescenta o formato de captura NV12,
que é o que a captura HDMI do Comet entrega. O quadro vai da captura para o codificador por DMA, sem
cópia.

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

Ainda falta:
- Resolução automática: o teste fixou `--resolution=3840x2160`; com `--dv-timings` a captura não entregou
  quadros. Se o computador controlado mudar de resolução, a captura precisa acompanhar.
- JPEG a partir de NV12, para o modo MJPEG e as capturas de tela (`/api/streamer/snapshot`).
- 1080p60.
- Enquanto o teste roda, a web do fabricante (443) fica sem vídeo: o `gl-pion` e o `kvmd-media` só leem
  a versão 8.
