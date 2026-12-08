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
Exceção conhecida: a webcam virtual sai com o `gl-pion` quando o sistema próprio entra e volta no fim do projeto.

## Fase 0: conhecer o aparelho (feita)

- Formato da imagem oficial (RKFW, RKAF, assinatura Ed25519 e MD5) documentado e reproduzido.
- Caminho de gravação: o `updateEngine` da Rockchip, o mesmo da atualização oficial.
- Caminho de recuperação: o modo web do U-Boot, que fica numa partição que este projeto não altera.

## Fase 1: imagem de transição

A imagem oficial sem os componentes de nuvem, gerada por script a partir do arquivo do fabricante. Serve
para tirar a nuvem dos aparelhos já, e para validar no aparelho a gravação e a recuperação que as fases
seguintes vão usar. O código fechado do fabricante que não fala com a nuvem continua presente.

## Ordem das fases seguintes

Revista em 2026-12-06. As fases 0 e 1 tiraram os riscos (gravação e recuperação, vídeo pela MPP aberta,
kvmd original no Comet). A partir daqui o sistema próprio vem primeiro, e cada fase termina numa imagem
gerada do fonte e gravada no Comet de desenvolvimento. Telinha e extras entram como pacotes desse sistema,
não como mudanças na imagem do fabricante. A imagem de transição da fase 1 continua para quem quer só
tirar a nuvem.

## Fase 2: base do sistema

Buildroot próprio (árvore `BR2_EXTERNAL` neste repositório) e kernel próprio a partir do fonte público da
Rockchip (`rockchip-linux/kernel`), não do fork da GL.iNet. Do fork entra só o que for revisado e
necessário: a descrição da placa RM10, o driver do chip HDMI (LT6911C) e o do Wi-Fi (AIC8800). Nenhum
módulo sem fonte (`rockit`, `kmpp`, `gl_hw_info`); o firmware binário do Wi-Fi vem da camada OEM. A
imagem liga com rede por cabo e Wi-Fi, SSH e o nome da marca vindo de `config/marca.env`. O carregador de
boot e a recuperação pelo U-Boot continuam os do aparelho.

## Fase 3: o KVM do PiKVM

Pacotes do PiKVM original sobre a base: kvmd e `ustreamer` com os patches de `patches/`, Janus, o
terminal (`kvmd-webterm`) e o nginx sem alteração, do fonte do nginx.org, rodando com usuário próprio. O
gadget USB passa a ser montado pelo `kvmd-otg`, com a mídia virtual. Python 3.14, que o kvmd pede.

## Fase 4: extras

Serviço e página de extras com o que hoje só a web do fabricante tem, na ordem da matriz de paridade
(`docs/paridade.md`): Wi-Fi e rede, atualização, identidade USB e EDID, VPNs compiladas do fonte oficial
de cada projeto, e o resto.

## Fase 5: telinha

Aplicativo próprio para a tela sensível ao toque, em C com LVGL, no lugar do `gl_kvm_gui`. Conversa com o
kvmd e com os extras e cobre as telas da original, menos as de nuvem.

## Fase 6: lançamento

Atualização assinada com chave do próprio projeto. O fonte e o build são publicados; a imagem pronta só
sem a camada OEM, que cada pessoa completa a partir do próprio arquivo do fabricante.

## Pendências conhecidas

- O que falta testar no aparelho, com o aparelho na mão: [testes.md](testes.md).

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
