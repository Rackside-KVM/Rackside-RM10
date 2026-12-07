# Matriz de paridade

O Rackside OS só substitui uma peça do fabricante quando a substituta faz tudo o que a original faz, menos
a nuvem. Esta matriz lista o que existe no firmware oficial 1.10.3, de onde dá para partir para refazer
cada parte e em que fase isso acontece. É a referência para as fases 2 a 4: cada linha vira item de teste.

Levantamento de 2026-12-06, a partir da imagem oficial e do aparelho rodando a imagem de transição.

A base do Rackside OS é o PiKVM original (ver [roteiro.md](roteiro.md)). Nas tabelas, "PiKVM" quer dizer
que a função vem pronta dele; "extras" quer dizer que é do Comet e entra no nosso serviço de extras, com
o fonte do fabricante como referência.

## Backend: API do kvmd

O kvmd 1.10.3 expõe 219 rotas HTTP e websocket. Comparando o bytecode da 1.10.3 com o fonte publicado
da 1.10.0, **só uma rota é nova** (`/switch/gui_set_active`); o resto existe no fonte. O fonte publicado serve de
referência para as funções que entram nos extras; a diferença de comportamento entre 1.10.0 e 1.10.3
precisa ser conferida no aparelho para cada uma delas.

| Módulo | Rotas | O que faz | Base aberta | Fase |
| :--- | ---: | :--- | :--- | :--- |
| `hid` | 21 | Teclado, mouse, toque, atalhos, mapas de teclado, jiggler | PiKVM | 4 |
| `msd` | 14 | Mídia virtual (ISO, partições) | PiKVM; partições do Comet nos extras | 4 |
| `atx` | 3 | Liga, desliga e reinicia o computador | PiKVM | 4 |
| `streamer` | 3 | Parâmetros de vídeo, EDID | PiKVM, com o patch do `kmpp` | 4 |
| `recorder` | 3 | Gravação da tela | extras | 4 |
| `serial` | 3 | Console serial | extras | 4 |
| `switch` | 14 | Comutador KVM de várias portas | PiKVM | 4 |
| `ugpio`, `redfish`, `export`, `log`, `info` | 10 | GPIO, Redfish, métricas Prometheus, log, informações | PiKVM | 4 |
| `auth`, `twofa` | 18 | Login, bloqueio por tentativas, aprovação em duas etapas, 2FA | PiKVM (login e 2FA); bloqueio e aprovação nos extras | 4 |
| `system` | 23 | Nome, rede, firewall, hora, configurações gerais | extras | 3 e 4 |
| `upgrade` | 16 | Atualização de firmware | extras, com chave e servidor do projeto | 4 |
| `repeater`, `ap`, `modem`, `rndis` | 22 | Wi-Fi cliente, ponto de acesso, modem 4G, rede pela USB | extras; o serviço `repeater` é fechado e é refeito | 3 e 4 |
| `wol` | 5 | Wake on LAN | extras | 3 e 4 |
| `tailscale`, `zerotier`, `netbird`, `cloudflare` | 42 | VPNs e túnel que o usuário liga | extras, com os binários oficiais de cada projeto | 3 e 4 |
| `custom_screen` | 7 | Papel de parede e tela personalizada da telinha | extras | 2 e 3 |
| `fingerbot` | 6 | Acessório que aperta botão físico | extras | 3 e 4 |
| `turn` | 1 | Servidor TURN para o WebRTC | PiKVM (configuração do Janus) | 4 |
| `init` | 2 | Primeira configuração | extras | 3 |
| `astrowarp` | 6 | Nuvem do fabricante | removida | não refaz |

### Comparação com o kvmd original

Das 219 rotas do kvmd do fabricante, 164 não existem no kvmd original do PiKVM (4.242). Tirando a nuvem
(`astrowarp`) e o Redfish (o PiKVM tem o seu, mais completo), o resto é a API do serviço de extras:

| Grupo | Módulos | Rotas |
| :--- | :--- | ---: |
| Rede | `repeater`, `ap`, `modem`, `rndis`, parte de `system` | cerca de 40 |
| VPNs e túnel | `tailscale`, `zerotier`, `netbird`, `cloudflare` | 42 |
| Sistema e atualização | `system`, `upgrade`, `init` | cerca de 35 |
| Segurança | `auth` (bloqueio por tentativas, aprovação em duas etapas), `twofa` | 15 |
| Telinha | `custom_screen` | 7 |
| Dispositivos | `msd` (partições, armazenamento externo), `hid` (toque, horário do jiggler), `serial`, `recorder`, `wol` (lista de aparelhos e busca na rede), `fingerbot` | 29 |
| Outros | `turn`, `switch/gui_set_active` | 2 |

No sentido contrário, o PiKVM tem `/alerts` e `/hid/inactivity`, que o fork não tem.

## Interface web (`glweb`, fechada)

Aplicação em `/usr/share/kvmd/glweb`, em React, sem fonte. Na fase 3 a web padrão passa a ser a do PiKVM,
e o que só esta tem vai para a página de extras. A web do PiKVM é só em inglês; a do fabricante tem
vários idiomas.

| Tela | Conteúdo |
| :--- | :--- |
| Primeira configuração | Senha e configuração inicial (a detalhar) |
| Login e 2FA | Login, segundo fator, aprovação em duas etapas |
| Principal | Vídeo, barra de estado (codec, resolução, taxa), atalhos |
| Session | Vídeo (transferência, modo, latência, qualidade, orientação, EDID, visualização, privacidade), áudio e câmera |
| Toolbox | Ferramentas (teclado virtual, atalhos, colar texto e outras, a detalhar) |
| Accessories | Fingerbot, comutador KVM, serial (a detalhar) |
| Virtual Media | Envio de ISO e imagens, partições, ejetar |
| Apps Center | VPNs e túnel (Tailscale, ZeroTier, NetBird, Cloudflare) |
| Settings | USB Devices, Preferences, Network (Wi-Fi, AP, modem, cabo), Security (senha, 2FA, bloqueios), Cloud (removida), System (atualização, hora, reinício, restauração) |
| Terminal web | `webterm`, via `ttyd` |
| Estatísticas WebRTC | Taxa, perdas, atraso |

### Opção por opção: o que o PiKVM já tem e o que vai para os extras

Levantado dos 1.161 textos em inglês da `glweb` e comparado com a web do PiKVM original (`pikvm/kvmd`
4.242, 2026-12-06).

**Já está na web do PiKVM:**
- Vídeo: qualidade, FPS, taxa e GOP do H.264, resolução, orientação, tela cheia.
- Áudio do HDMI e microfone.
- Teclado: teclado virtual, colar texto como teclas, mapas de teclado, trocar Cmd e Ctrl.
- Mouse: absoluto ou relativo, juntar movimentos relativos, rolagem invertida e velocidade, cursor local,
  jiggler.
- OCR de um trecho da tela, gravação da tela.
- Mídia virtual: envio de imagem, imagem por URL, CD-ROM ou pendrive.
- ATX, Wake on LAN, comutador KVM, terminal web.

**Vai para os extras (só a web do fabricante tem):**

| Grupo | Funções |
| :--- | :--- |
| Rede | Wi-Fi cliente (busca, redes salvas, rede oculta; rede corporativa não suportada), ponto de acesso, cabo (DHCP ou IP fixo, DNS, MTU), nome do aparelho |
| Modem 4G | SIM e PIN, APN, comandos AT, firewall da rede celular |
| Segurança | Senha do admin, ativar 2FA, endereços confiáveis (com padrão de redes privadas), certificado TLS próprio |
| Sistema | Data, hora, fuso e sincronização; reiniciar; restaurar padrão de fábrica; exportar logs; atualização de firmware (pela internet e por arquivo) |
| USB | Identidade USB (fabricante, produto, VID, PID, série, nomes da câmera, do microfone, do pendrive e do CD-ROM), escolha dos dispositivos emulados dentro do limite de endpoints, EDID próprio sincronizado com a identidade |
| Vídeo e áudio | Privacidade da tela (desliga a saída HDMI de passagem), microfone com tecla de falar |
| Armazenamento | Pendrive de leitura e escrita para trocar arquivos com o computador controlado, armazenamento externo no lugar do interno |
| Telinha | Papel de parede, relógio, relógio mundial, formato de data e hora, bloqueio |
| Apps | Tailscale, ZeroTier, NetBird, Cloudflare Tunnel |
| Acessórios | Fingerbot |
| Interface | Primeira configuração, idiomas (a do PiKVM é só em inglês), estatísticas de conexão |

**Não volta:** nuvem do fabricante (login por região, cadastro, vínculo), canal de versões de teste do
fabricante, central de ajuda com links do fabricante, opções que só existem no `gl-pion` (FEC, modo de
link ruim) e a webcam virtual até o fim do projeto.

## Telinha (`gl_kvm_gui`, fechada)

Aplicativo LVGL com 14 telas. Substituído na fase 5.

| Tela | Conteúdo |
| :--- | :--- |
| `booting`, `welcom` | Inicialização e boas-vindas |
| `home`, `hiboard` | Tela inicial e painel de atalhos |
| `lock`, `screen_lock` | Bloqueio com senha e bloqueio automático |
| `wifi` | Lista de redes, conectar, desconectar |
| `net_info` | Endereços, cabo, Wi-Fi |
| `dev_info`, `info` | Modelo, versão, número de série |
| `display_setup` | Brilho, orientação, sempre ligada, idioma |
| `hdmi_in` | Estado da entrada HDMI |
| `vpn` | Estado das VPNs |
| `hardware_err` | Aviso de falha de hardware |
| `cloud_service` | Nuvem do fabricante: não refaz |

A telinha conversa com o kvmd pela API local, com o `repeater` pelo ubus (`update_wifi_info`, lista de
redes salvas) e lê `/etc/glinet/*.conf`.

## Serviços do sistema

| Serviço | Função | Situação | Fase |
| :--- | :--- | :--- | :--- |
| `ustreamer` | Captura e codificação do vídeo | PiKVM (aberto) adaptado pelo fabricante para o `kmpp`, sem fonte | 4 |
| `gl-pion` | Envio do vídeo, áudio e HID por WebRTC | fechado; sai com a `glweb` | 3 |
| `janus` | WebRTC do PiKVM; é o que o app Rackside usa | aberto | já roda |
| `kvmd-media` | Vídeo H.264 direto por websocket (`/api/media/ws`), usado pelo modo Direto do app | compilado pelo fabricante; o original é Python no kvmd do PiKVM | 4 |
| `repeater` | Gerência do Wi-Fi sobre o connman | fechado (bytecode Lua) | 4 |
| `glmwan`, `kmwan` | Várias WANs | módulo de kernel aberto, programa fechado | 4 |
| `gl-route-monitor` | Acompanha rotas | fechado | 4 |
| `lt86102sxe_setup` | Divisor HDMI (captura e saída de passagem) | trocado pelo `lt86102d`, aberto ([src/lt86102d](../src/lt86102d)) | 1 |
| `rkipc` | Modo câmera USB | Rockchip, fechado | OEM |
| `connman`, `dnsmasq`, `nginx`, `dropbear`, `ttyd`, `bluetoothd` | Rede, DNS, web, SSH, terminal, Bluetooth | abertos | 4 |

## Janus ou gl-pion

Os dois rodam no aparelho e leem o mesmo H.264 do `ustreamer`. Medido em 2026-12-06 no fonte, na
configuração do aparelho e no JavaScript da web.

| | Janus (PiKVM) | `gl-pion` (fabricante) |
| :--- | :--- | :--- |
| Código | Aberto | Fechado, sobre a biblioteca aberta Pion |
| Perda de pacote no vídeo | Reenvio (NACK) | Reenvio e correção de erro (FEC) |
| Taxa do vídeo | Fixa, igual para todos | Ajustada por cliente conforme a rede |
| Som do HDMI e microfone | Sim, Opus | Sim, Opus |
| Webcam virtual (câmera do navegador vira webcam USB no computador controlado) | Não | Sim: recebe a câmera e entrega ao `rkipc` |
| Teclado e mouse | Websocket do kvmd | Canal de dados do WebRTC, com o websocket de reserva |
| Quem usa | Web do PiKVM e o app Rackside | Só a web do fabricante |

A webcam virtual é a única função que só o `gl-pion` tem. Caminho medido: o navegador manda a câmera em
H.264, o `gl-pion` (módulo `vplay`) grava os quadros numa memória compartilhada própria ("V3 SHM"), e o
`rkipc` (programa da Rockchip modificado pelo fabricante, fechado, na camada OEM) lê dali e se apresenta
como webcam USB (UVC). O `rkipc` só roda com a câmera ligada. O microfone virtual o Janus já faz: o plugin
do `ustreamer` toca o áudio do navegador na placa de som USB (`aplay`, `multi_uac_output`).

Decisão: Janus. Se a qualidade no Wi-Fi ficar ruim, o caminho é um servidor nosso sobre a Pion,
compatível com o mesmo protocolo, que está todo no JavaScript aberto (`pion_*.js`). A webcam virtual precisa
de uma peça nossa de qualquer jeito: um serviço pequeno sobre a Pion que receba a câmera do navegador e a
entregue ao `rkipc` no formato da memória compartilhada dele, ou direto a um gadget UVC aberto do Linux.
Fica para o final do projeto, junto do HDR. O `gl-pion` sai na fase 3 com a web do fabricante, e a webcam
virtual fica fora até lá.

O `kvmd-janus` consulta um servidor STUN a cada 10 segundos para descobrir o IP externo (padrão do
PiKVM, Google). No fork do fabricante, com o país configurado como China, ele troca para
`stun.gl-inet.cn`. Os dois se ajustam no `override.yaml`.
