# Roteiro

O objetivo é um sistema operacional próprio e aberto para o Comet Pro (GL-RM10): montado a partir do
fonte, sem nuvem, e com o mínimo possível de código fechado.

## Base: o PiKVM original

Decidido em 2026-12-06: o Rackside OS segue o PiKVM original (`pikvm/kvmd`, `pikvm/ustreamer` e Janus), e
não o fork do fabricante. Assim o projeto acompanha as versões do PiKVM em vez de depender de um fonte
que o fabricante publica com atraso.

- O que o Comet precisa e o PiKVM não tem vira um conjunto pequeno de patches nossos sobre o PiKVM,
  reaplicado a cada versão nova. O principal é o codificador de vídeo da Rockchip (`kmpp`) no `ustreamer`.
- O que é só do Comet (rede, VPNs, atualização, telinha, acessórios) fica separado do código do PiKVM: um
  serviço nosso com a sua API e uma página de extras na web, pelo mecanismo de extras que o PiKVM já tem
  (`/usr/share/kvmd/extras`). O fonte publicado do fabricante serve de referência para essas funções.
- O vídeo no navegador e no app vai pelo Janus, o caminho do PiKVM. O `gl-pion` sai junto com a web do
  fabricante. A comparação com ele está em [paridade.md](paridade.md).

## Camada OEM

Alguns binários do fabricante não têm como ser trocados: o que conversa direto com o hardware, como o
vídeo da Rockchip, o firmware do Wi-Fi e os utilitários dos chips HDMI. Eles formam a camada OEM, com
crédito à GL.iNet e à Rockchip.

Quem tem o aparelho tem licença para esses binários, mas o projeto não os redistribui: o build extrai a
camada OEM da imagem oficial que a própria pessoa baixou, como o LineageOS faz com os blobs de cada
celular. Tudo o que não der para refazer do nosso lado entra nela. A lista, o que foi medido e onde a
cópia fica guardada estão em [oem.md](oem.md).

Cada fase termina com algo que roda no aparelho e não remove nenhuma função que a anterior entregava.
Exceção conhecida: a webcam virtual sai na fase 3 com o `gl-pion` e volta no fim do projeto.

## Fase 0: conhecer o aparelho (feita)

- Formato da imagem oficial (RKFW, RKAF, assinatura Ed25519 e MD5) documentado e reproduzido.
- Caminho de gravação: o `updateEngine` da Rockchip, o mesmo da atualização oficial.
- Caminho de recuperação: o modo web do U-Boot, que fica numa partição que este projeto não altera.

## Fase 1: imagem de transição

A imagem oficial sem os componentes de nuvem, gerada por script a partir do arquivo do fabricante. Serve
para tirar a nuvem dos aparelhos já, e para validar no aparelho a gravação e a recuperação que as fases
seguintes vão usar. O código fechado do fabricante que não fala com a nuvem continua presente.

## Fase 2: telinha aberta

Um aplicativo próprio para a tela sensível ao toque, em C com LVGL (que já faz parte do Buildroot),
no lugar do `gl_kvm_gui`. Conversa com o kvmd pelo socket local e cobre as telas da original, menos as
de nuvem.

## Fase 3: interface web aberta

A web padrão passa a ser a do PiKVM, que já cobre vídeo, áudio, teclado e mouse, mídia virtual e ATX,
mais a página de extras com o que hoje só a web do fabricante tem (Wi-Fi, ponto de acesso, modem, VPNs,
WoL, atualização, tela personalizada, acessórios, primeira configuração). Saem a `glweb` e o `gl-pion`.

## Fase 4: o sistema completo

Buildroot, kernel, kvmd e `ustreamer` do PiKVM montados do fonte, com os nossos patches e o serviço de extras, com a telinha e a web das fases 2 e 3, mais a camada OEM
extraída da imagem oficial. As VPNs opcionais (Tailscale, NetBird, ZeroTier, Cloudflare Tunnel) passam a
ser compiladas do fonte oficial de cada projeto. O fonte e o script de build são publicados; a imagem
pronta só sem a camada OEM, que cada pessoa completa a partir do próprio arquivo do fabricante. A
atualização passa a ser assinada com chave do próprio projeto.

## Pendências conhecidas

- Fluxo para acompanhar as versões do PiKVM: onde os patches ficam, como são reaplicados e testados.
- Vídeo, o maior risco da base PiKVM: o `ustreamer` do fabricante codifica pelo Rockit (`RK_MPI_*`:
  captura, VPSS e VENC; `librockit` é fechada e está na camada OEM). Para o `ustreamer` do PiKVM há dois
  caminhos: um codificador sobre o Rockit, ou sobre a MPP, que é aberta (`rockchip-linux/mpp`) e também
  está na imagem (`librockchip_mpp`, compilada do pacote `rockchip-mpp-develop` do SDK).
  Primeiro teste (2026-12-06, `mpi_enc_test` da MPP rodando em `/tmp`): a MPP codifica H.264 no
  hardware do RV1126B pelos mesmos dispositivos do kernel que o Rockit usa (`/dev/kmpp_objs`,
  `/dev/rkvenc`), com CPU quase parada. Medido dividindo o codificador com o `ustreamer` do fabricante,
  que transmitia 4K30 a 20 Mbps ao mesmo tempo: sobraram cerca de 15 quadros por segundo em 4K e 32 em
  1080p, ou seja, o hardware aguenta mais que 4K30 sozinho. A captura HDMI entrega NV12, o formato que
  a MPP recebe direto, sem conversão.
  Segundo teste, no mesmo dia: o `ustreamer` do PiKVM com o nosso codificador MPP leu o HDMI em 4K30 e
  entregou H.264 válido a 20 Mbps, com 11% da CPU. O patch e as medidas estão em
  [patches/README.md](../patches/README.md). O vídeo da base PiKVM fica de pé sem o Rockit.
