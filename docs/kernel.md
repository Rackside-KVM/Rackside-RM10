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
não ligou `CONFIG_ROCKCHIP_MPP_SERVICE`. O nosso kernel liga. Falta confirmar no aparelho que a MPP e o
`ustreamer` funcionam com o driver aberto (primeiro marco da fase 2).
