# Patches sobre o PiKVM

O Rackside OS usa o PiKVM original e guarda aqui só o que o Comet precisa e o PiKVM não tem. Cada pasta
tem o nome do projeto do PiKVM; cada patch diz em cima de qual commit foi feito.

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
