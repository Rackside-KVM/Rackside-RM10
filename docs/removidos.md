# O que sai da imagem oficial, e por quê

Base: `glkvm-RM10-1.10.3-1122-1795347044.img`, sha256
`6ef5d59f011440c3914713fa0bc0efee61ebd0d44567fc4eb157397876e889bd`.

Estado: aplicado pelo build da fase 1 e conferido arquivo por arquivo contra a imagem oficial; ainda não testado no aparelho.

Critério: sai o que fala com a infraestrutura do fabricante sem o usuário escolher, ou o que não
tem função para quem usa o KVM (testes de fábrica e de bancada). Fica tudo o que o próprio usuário
liga por escolha, mesmo que use serviço externo, e tudo o que é padrão oficial do PiKVM.

## Acesso remoto pela nuvem

| Componente | O que faz | Ação |
| :--- | :--- | :--- |
| `S99gl-cloud`, `gl-cloud`, `check_cloud_status.sh`, módulos Lua `cloud/*` e `gl/cloud.so` | Agente da nuvem GoodCloud; os módulos só são carregados por ele | Remover; o script de inicialização vira um stub que não faz nada, porque a telinha o chama |
| `gl_aw` | Monta o túnel `mptun` do AstroWarp com configuração vinda da nuvem | Remover |
| `gl-p2p-daemon` | Conexão P2P iniciada pelo agente da nuvem | Remover |
| `S99rtty`, `rtty`, `check_rtty_status.sh`, `/etc/glinet/rtty` | Terminal remoto por servidores da GL.iNet | Remover; stub no script, porque a telinha o chama |
| `S99gl_kvm_monitor`, `gl_kvm_monitor` | Acompanha o vínculo com a nuvem | Remover |

Além disso, `/etc/glinet/gl-cloud.conf` passa a vir com `"enable": false` (o oficial vem com `true`),
para a telinha mostrar a nuvem como desligada, e o build grava `/etc/firmware-build` com a origem da imagem.

**Limitação conhecida (testada no aparelho em 2026-12-06):** ao ligar a nuvem pelo menu da telinha, ela
grava `"enable": true`, chama o stub e mostra "Checking cloud service status..." até dar timeout, porque
pergunta o estado ao objeto `gl-cloud` do ubus, que era publicado pelo agente removido. Nada sai para a
rede. Desligar pelo mesmo menu volta o arquivo a `false`. Na web (Settings → Cloud) acontece o mesmo: o
interruptor grava `"enable": true`, o kvmd chama `S99gl-cloud restart` (o stub ignora) e a página mostra
"Not Bound"; desligar em "More Settings" volta a `false`. A telinha própria da fase 5 não terá esse menu;
quem quer a nuvem do fabricante usa o firmware oficial.

## Testes de fábrica

Só sobem com o arquivo-gatilho `/etc/glinet/enable_testing`, mas não têm uso fora da fábrica.

| Componente | O que faz | Ação |
| :--- | :--- | :--- |
| `S99test_cold_boot`, `test_cold_boot` | Envia MAC e IPs do aparelho a um webhook externo | Remover |
| `S99test_mqtt`, `test_mqtt` | Fala com um servidor MQTT da rede interna do fabricante | Remover |
| `S99test_plugin`, `test_plugin` | Teste de periféricos | Remover |
| `gl_modetest`, `gl_btntest`, `gl_tptest` | Testes de tela, botão e toque | Remover |

## Programas de teste e amostra da Rockchip

O kit da Rockchip traz 87 arquivos de exemplo e teste (`sample_*`, `simple_*`, `rk_mpi_*_test`,
`mpi_*_test`, `mpp_info_test`, `rknn_common_test`, `rkaiq_tool_server`, `simple_cmd.txt`,
`simple_test.sh`), cerca de 10 MB, feitos para quem desenvolve câmeras. Nenhum script, serviço ou
programa do sistema os chama: os que aparecem citados só são citados uns pelos outros. Ficam as
bibliotecas e os serviços que o sistema usa (`rkipc`, `rkaiq_3A_server`, `rknn_server`). A lista exata
está em `config/remover.txt`.

Saem da imagem do usuário, mas não se perdem: os que não têm fonte publicado ficam guardados na camada
OEM, categoria `desenvolvimento` (ver [oem.md](oem.md)), porque servem para testar tela, toque, vídeo e
áudio direto no aparelho enquanto os aplicativos são refeitos. Os testes do MPP (`mpi_*_test` e
`mpp_info_test`) têm fonte em `rockchip-linux/mpp` e são compilados quando precisarmos.

## Execução de código a partir da área gravável

Sem o `rtty`, a nuvem auto-hospedada do fabricante (`glkvm-cloud`) não funciona neste firmware: quem
quer a nuvem do fabricante usa o firmware oficial.

| Componente | O que faz | Ação |
| :--- | :--- | :--- |
| `S99custom` | Executa como root, a cada boot, qualquer `S??*` em `/etc/kvmd/user/scripts/` | Remover; não é do PiKVM, nenhuma interface usa, e o único uso publicado é o instalador da nuvem auto-hospedada do fabricante, que sobe o `rtty` por ele |
| `S99-auto-reboot` | Executa scripts de teste em `/userdata/rockchip-test/` se existirem | Remover; teste de bancada sem função para o usuário |

## Trocado por código aberto

| Componente | Substituto | Por quê |
| :--- | :--- | :--- |
| `lt86102sxe_setup` | `lt86102d` ([src/lt86102d](../src/lt86102d)), compilado no build | O programa fechado controlava o divisor HDMI e escolhia 1080p a cada início por um erro de estado (rastreio #28). O nome antigo fica como link para o novo, porque o init, o kvmd e o `webrtc_client` o chamam e mandam sinais a ele por esse nome |

## O que fica

| Componente | Por quê |
| :--- | :--- |
| `gl-pion` | Motor local de vídeo WebRTC e HID usado pela web (`/pion/ws`); fechado, sob observação |
| `gl_kvm_gui` | Telinha; fechado, a ser substituído numa fase posterior |
| `glweb` | Web; fechada, a ser substituída numa fase posterior |
| `kvmd`, `janus`, `ustreamer`, `nginx` | Núcleo do KVM |
| `repeater`, `glmwan` | Rede local (repetidor Wi-Fi, múltiplas WANs) |
| `gl-route-monitor` | Escuta mudanças de rota (netlink) em `wlan0` e `wwan0` e atualiza gateway e DNS; não contacta nenhum endereço |
| Tailscale, NetBird, ZeroTier, Cloudflare Tunnel | Só sobem se o usuário configurar pela web; os binários do fabricante serão trocados por builds do fonte oficial na fase de build completo |

## Saídas para a internet

| Origem | Destino | Proposta |
| :--- | :--- | :--- |
| connman | Checagem de conectividade em servidor externo | Desligada (`EnableOnlineCheck = false`); nada no sistema lê esse estado e o connman não é do PiKVM. Teste obrigatório no aparelho: Wi-Fi sozinho, troca de Wi-Fi pela telinha e pela web, cabo e Wi-Fi juntos |
| janus | STUN do Google, padrão do PiKVM, anunciado aos clientes WebRTC (web e app) | Mantém o padrão; documentar como desligar no `override.yaml` |
