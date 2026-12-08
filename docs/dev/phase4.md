# Fase 4: extras

O que só a web da GL.iNet tem, refeito em cima do PiKVM original. Rastreio #25. A lista do que entra está
em [paridade.md](paridade.md); aqui fica como montar.

## Como o PiKVM já faz

O kvmd tem um mecanismo de extras: cada um é uma pasta em `/usr/share/kvmd/extras/<nome>` com um
`manifest.yaml` (nome, ícone, caminho, serviço, ordem no menu) e, se precisar, um trecho de configuração do
nginx. A web do PiKVM lista os extras no menu, e o nginx protege tudo com o login do kvmd
(`auth_request /auth_check`): um extra não precisa de login próprio. VNC e IPMI entram assim.

## Como fica (decidido em 2026-12-07)

- **Um serviço só para os extras**, em Python com `aiohttp`, como o kvmd: o Python e as bibliotecas já estão
  na imagem, e o código segue o estilo do PiKVM. Roda com usuário próprio; o que precisa de root (rede,
  atualização) passa por ajudantes pequenos chamados pelo `sudo`, cada um com uma regra, como o
  `kvmd-helper-otgmsd-remount`.
- **Páginas como extras do kvmd**, no menu da web do PiKVM, atrás do mesmo login. O visual das páginas
  nasce no quadro antes do código.
- **Configuração em `/userdata/system`**, como o resto do que persiste.

## Ordem

| # | Extra | Base |
| :--- | :--- | :--- |
| 1 | Wi-Fi e rede: buscar e salvar redes, cabo com DHCP ou IP fixo, nome do aparelho | `wpa_supplicant` e `systemd-networkd`, que já estão na imagem |
| 2 | Atualização | Base pronta: duas cópias do sistema com volta automática (`os-slot`, [sistema.md](sistema.md)); falta a página e a assinatura com a chave do projeto (fase 6) |
| 3 | Identidade USB e EDID | O kvmd já aceita fabricante, produto, VID, PID e série em `override.yaml`; falta a página |
| 4 | Chaves de privacidade da saída HDMI e do console serial | Arquivos que o `lt86102d` e o `kvmd-otg` já leem |
| 5 | VPNs: Tailscale, ZeroTier, NetBird, Cloudflare Tunnel | Fica para depois (decisão do usuário, 2026-12-07) |
| 6 | ATX pela placa da GL.iNet | Plugin do kvmd ([teste/atx](../teste/atx/README.md)); precisa da placa |

## Andamento

- **Wi-Fi e rede**: o serviço, a página e o Wi-Fi (buscar, entrar, esquecer, ordem, volta sozinho se a rede
  nova não conectar) estão em [src/rm10-extras](../src/rm10-extras/README.md); quadro no artefato
  "Extras: Wi-Fi e rede". Cabo com IP fixo e nome do aparelho pelo ajudante de root `net-apply`.
- **Privacidade e portas**: chaves da saída HDMI e do console serial (entra o root, com a senha dele),
  prontas e testadas no aparelho.
- **Identidade**: página pronta e testada, com a parte USB e a da tela (nome, fabricante, código e série
  do EDID, escritos pelo `lt86102d`; as resoluções não mudam).
- **Sistema**: página System com as duas cópias do firmware (voltar à anterior), servidores de hora,
  logs para baixar, reiniciar e restaurar padrão de fábrica.
- **Telinha**: apagada até a fase 5.

## Decisões

- Serviço em Python, como o kvmd.
- Páginas no visual do PiKVM, dentro do menu dele; o quadro vem antes do código.
- O STUN do Google no Janus fica, como no PiKVM.
- nginx: a versão estável do nginx.org (hoje 1.30.8), não a mainline.
- VPNs ficam para depois.
