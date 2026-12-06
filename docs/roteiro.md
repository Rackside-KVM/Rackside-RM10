# Roteiro

O objetivo é um sistema operacional próprio e aberto para o Comet Pro (GL-RM10): montado a partir do
fonte, sem nuvem, e com o mínimo possível de código fechado.

## Camada OEM

Alguns binários do fabricante não têm como ser trocados: o que conversa direto com o hardware, como o
vídeo da Rockchip, o firmware do Wi-Fi e os utilitários dos chips HDMI. Eles formam a camada OEM, com
crédito à GL.iNet e à Rockchip.

Quem tem o aparelho tem licença para esses binários, mas o projeto não os redistribui: o build extrai a
camada OEM da imagem oficial que a própria pessoa baixou, como o LineageOS faz com os blobs de cada
celular. Tudo o que não der para refazer do nosso lado entra nela. A lista, o que foi medido e onde a
cópia fica guardada estão em [oem.md](oem.md).

Cada fase termina com algo que roda no aparelho e não remove nenhuma função que a anterior entregava.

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

A partir da interface web do PiKVM, que é aberta e já cobre vídeo, teclado e mouse, mídia virtual e
ATX, acrescentando as telas que hoje só a web do fabricante tem (Wi-Fi, repetidor, WoL, 2FA,
atualização, tela personalizada, modem). O backend dessas telas já existe no kvmd aberto.

## Fase 4: o sistema completo

Buildroot, kernel e kvmd montados do fonte, com a telinha e a web das fases 2 e 3, mais a camada OEM
extraída da imagem oficial. As VPNs opcionais (Tailscale, NetBird, ZeroTier, Cloudflare Tunnel) passam a
ser compiladas do fonte oficial de cada projeto. O fonte e o script de build são publicados; a imagem
pronta só sem a camada OEM, que cada pessoa completa a partir do próprio arquivo do fabricante. A
atualização passa a ser assinada com chave do próprio projeto.

## Pendências conhecidas

- O fonte público do kvmd do fabricante vai até a 1.10.0; o que mudou até a 1.10.3 precisa ser
  levantado e refeito a partir do comportamento observado.
- O vídeo usa módulos "rockit" da Rockchip; falta confirmar se dá para montá-los do fonte ou se entram
  na camada OEM.
