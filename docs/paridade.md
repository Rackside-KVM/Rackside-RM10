# Matriz de paridade

O Rackside OS só substitui uma peça do fabricante quando a substituta faz tudo o que a original faz, menos
a nuvem. Esta matriz lista o que existe no firmware oficial 1.10.3, de onde dá para partir para refazer
cada parte e em que fase isso acontece. É a referência para as fases 2 a 4: cada linha vira item de teste.

Levantamento de 2026-12-06, a partir da imagem oficial e do aparelho rodando a imagem de transição.

## Backend: API do kvmd

O kvmd 1.10.3 expõe 219 rotas HTTP e websocket. Comparando o bytecode da 1.10.3 com o fonte publicado
da 1.10.0, **só uma rota é nova** (`/switch/gui_set_active`); o resto existe no fonte. O backend, portanto,
se refaz a partir do fonte publicado mais o kvmd original do PiKVM, e a diferença de comportamento entre
1.10.0 e 1.10.3 precisa ser conferida rota a rota no aparelho.

| Módulo | Rotas | O que faz | Base aberta | Fase |
| :--- | ---: | :--- | :--- | :--- |
| `hid` | 21 | Teclado, mouse, toque, atalhos, mapas de teclado, jiggler | PiKVM + fonte do fabricante | 4 |
| `msd` | 14 | Mídia virtual (ISO, partições) | PiKVM + fonte do fabricante | 4 |
| `atx` | 3 | Liga, desliga e reinicia o computador | PiKVM | 4 |
| `streamer` | 3 | Parâmetros de vídeo, EDID | PiKVM + fonte do fabricante | 4 |
| `recorder` | 3 | Gravação da tela | fonte do fabricante | 4 |
| `serial` | 3 | Console serial | fonte do fabricante | 4 |
| `switch` | 14 | Comutador KVM de várias portas | PiKVM + fonte do fabricante | 4 |
| `ugpio`, `redfish`, `export`, `log`, `info` | 10 | GPIO, Redfish, métricas Prometheus, log, informações | PiKVM | 4 |
| `auth`, `twofa` | 18 | Login, bloqueio por tentativas, aprovação em duas etapas, 2FA | PiKVM + fonte do fabricante | 4 |
| `system` | 23 | Nome, rede, firewall, hora, configurações gerais | fonte do fabricante | 4 |
| `upgrade` | 16 | Atualização de firmware | fonte do fabricante; troca de chave e de servidor na fase 4 | 4 |
| `repeater`, `ap`, `modem`, `rndis` | 22 | Wi-Fi cliente, ponto de acesso, modem 4G, rede pela USB | fonte do fabricante (API); o serviço `repeater` é fechado | 4 |
| `wol` | 5 | Wake on LAN | fonte do fabricante | 4 |
| `tailscale`, `zerotier`, `netbird`, `cloudflare` | 42 | VPNs e túnel que o usuário liga | fonte do fabricante + projetos oficiais | 4 |
| `custom_screen` | 7 | Papel de parede e tela personalizada da telinha | fonte do fabricante | 2 e 4 |
| `fingerbot` | 6 | Acessório que aperta botão físico | fonte do fabricante | 4 |
| `turn` | 1 | Servidor TURN para o WebRTC | fonte do fabricante | 4 |
| `init` | 2 | Primeira configuração | fonte do fabricante | 4 |
| `astrowarp` | 6 | Nuvem do fabricante | removida | não refaz |

## Interface web (`glweb`, fechada)

Aplicação em `/usr/share/kvmd/glweb`. Substituída na fase 3 por uma web própria a partir da web do PiKVM.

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

Ainda a detalhar: cada opção de cada tela, conferida no aparelho.

## Telinha (`gl_kvm_gui`, fechada)

Aplicativo LVGL com 14 telas. Substituído na fase 2.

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
| `gl-pion` | Envio do vídeo, áudio e HID por WebRTC | fechado | 4 (Janus do PiKVM ou reescrita) |
| `janus` | WebRTC do PiKVM | aberto | 4 |
| `kvmd-media` | Mídia (a detalhar) | fechado | 4 |
| `repeater` | Gerência do Wi-Fi sobre o connman | fechado (bytecode Lua) | 4 |
| `glmwan`, `kmwan` | Várias WANs | módulo de kernel aberto, programa fechado | 4 |
| `gl-route-monitor` | Acompanha rotas | fechado | 4 |
| `lt86102sxe_setup` | Saída HDMI de passagem | fechado, driver aberto | 4 |
| `rkipc` | Modo câmera USB | Rockchip, fechado | OEM |
| `connman`, `dnsmasq`, `nginx`, `dropbear`, `ttyd`, `bluetoothd` | Rede, DNS, web, SSH, terminal, Bluetooth | abertos | 4 |
