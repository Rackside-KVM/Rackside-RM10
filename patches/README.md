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

Ainda não testado: o Janus. O Janus e o `kvmd-media` da imagem do fabricante leem a memória
compartilhada na versão 8 (`ustreamer` 6.37 do fabricante); o PiKVM atual usa a versão 11. Eles entram
juntos, do PiKVM, na fase 4.
