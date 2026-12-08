# Telinha

A tela de toque da frente do RM10 (180x456 em pé, usada deitada: 456x180) mostra o app
`rm10-screen` (`src/rm10-screen`), em C com LVGL 9.6. O desenho segue o canvas da telinha
(<https://claude.ai/artifact/2Fs9kL9dkcDt2DqF3tyRA3>), no design system do app do Rackside. O
`gl_kvm_gui` da GL.iNet não entra na imagem.

## O que já tem (2026-12-07)

| Tela | Mostra | De onde vem |
| :--- | :--- | :--- |
| Booting | etapas do boot: sistema, rede, vídeo, web | rota padrão com endereço, kvmd respondendo, porta 443 aberta |
| Main | host, data, hora, endereço, entrada HDMI, quem assiste | `gethostname`, relógio, `/proc/net/route`, chip HDMI, kvmd |
| Panel | menu em 8 blocos, LED de rede e de HDMI | os mesmos dados |
| Device | sistema e build, número de série, tempo ligado, endereço da web | `os-release` (`NAME`, `VERSION_ID`, `BUILD_ID`), device tree, `/proc/uptime` |
| Error | falha de hardware, segurar 1 s para reiniciar | texto pronto; ainda não há quem dispare a tela |

Faltam, nesta ordem: Network, Wi-Fi, HDMI input, Display (brilho, tempo para apagar, PIN), Serial e
Lock. Os blocos delas no menu ainda não abrem nada.

**Entrada HDMI.** Lida direto do chip de captura (`VIDIOC_SUBDEV_QUERY_DV_TIMINGS` no subdispositivo
do LT6911C, achado pelo nome). O chip responde mesmo sem ninguém assistindo, quando o kvmd está com o
vídeo parado.

**Quem assiste.** Do estado do streamer no kvmd: clientes MJPEG, mais um quando a saída H.264
(WebRTC pelo Janus) tem algum cliente. O kvmd não conta os clientes WebRTC um a um, então dois
navegadores pelo WebRTC aparecem como um.

**Hora.** Do relógio do sistema, acertado pela rede. O sistema ainda não tem fuso configurado, então
a tela mostra UTC.

**Build.** O `scripts/sistema.sh` grava o commit do repositório no `BUILD_ID` do `os-release`
(com `+` quando havia mudança não commitada). O sistema ainda não tem número de versão
(`VERSION_ID`); a tela mostra só o build até ele existir.

## Tela, toque e luz

- O app desenha numa área de 456x180 e gira um quarto para a esquerda ao copiar para o framebuffer
  (é o sentido das telas do U-Boot da GL.iNet, com o texto subindo).
- O toque vem do driver `0008` do kernel ([kernel.md](kernel.md)), pelo nome do dispositivo
  (`SPD2010 touchscreen`). O app procura de novo a cada 2 s se ele ainda não apareceu ou sumiu.
- Sem toque por 30 s, volta para o relógio; por 1 min, apaga a luz de fundo. O primeiro toque com a luz
  apagada só acende, não aperta nada.
- A tela apaga só pela luz de fundo. Desligar o painel (`blank`) reseta o toque, que é o mesmo chip, e
  ele não acordaria com um toque. A regra antiga do udev que apagava a telinha no boot saiu.

## Permissões

Usuário próprio, `rm10-screen`, nos grupos `video` (framebuffer e luz de fundo, por uma regra de udev),
`input` (toque), `kvmd` (chip HDMI) e `kvmd-selfauth` (o kvmd aceita pelo socket unix sem senha os
membros desse grupo). O `sudo` libera só `systemctl reboot`, para a tela de erro.

## Conferir contra o canvas

`make sim` gera `build/screen-sim`, que desenha cada tela com dados de exemplo em BMP:

```
make sim LVGL_DIR=<fonte do lvgl 9.6.0>
. ../../config/marca.env
SIM_NAME="$MARCA_NOME" SIM_HOST="$MARCA_HOST" build/screen-sim <pasta com space-grotesk/, jetbrains-mono/ e inter/> <pasta de saída>
```

`make test` roda os testes das funções puras (giro do toque e da imagem, formatos de texto). O
Buildroot roda os testes antes de compilar o app.

## Fontes

Space Grotesk (bold), JetBrains Mono (medium e semibold) e Inter (regular, medium e semibold), todas
SIL OFL, cada uma num pacote do Buildroot com download e hash fixos. O LVGL desenha direto dos TTF
(Tiny TTF). O relógio do canvas usa Space Grotesk 600; o pacote estático só tem 500 e 700, e o app usa
700.
