# O que sai da imagem oficial, e por quê

Base: `glkvm-RM10-1.10.3-1122-1795347044.img`, sha256
`6ef5d59f011440c3914713fa0bc0efee61ebd0d44567fc4eb157397876e889bd`.

Estado: inventário da fase 1, ainda não aplicado nem testado no aparelho.

## Acesso remoto pela nuvem

| Componente | O que faz | Ação |
| :--- | :--- | :--- |
| `S99gl-cloud`, `gl-cloud`, `check_cloud_status.sh` | Agente da nuvem GoodCloud | Remover; o script de inicialização vira um stub que não faz nada, porque a telinha o chama |
| `gl_aw` | Monta o túnel `mptun` do AstroWarp com configuração vinda da nuvem | Remover |
| `gl-p2p-daemon` | Conexão P2P iniciada pelo agente da nuvem | Remover |
| `S99rtty`, `rtty`, `check_rtty_status.sh`, `/etc/glinet/rtty` | Terminal remoto por servidores da GL.iNet | Remover; stub no script, porque a telinha o chama |
| `S99gl_kvm_monitor`, `gl_kvm_monitor` | Acompanha o vínculo com a nuvem | Remover |
| `S99cloudflare`, `cloudflared` | Túnel Cloudflare | Remover |
| `S99netbird`, `S99tailscale`, `S99zerotier` e seus binários | VPNs de terceiros embutidas | Remover |

## Testes de fábrica

Só sobem com o arquivo-gatilho `/etc/glinet/enable_testing`, mas não têm uso fora da fábrica.

| Componente | O que faz | Ação |
| :--- | :--- | :--- |
| `S99test_cold_boot`, `test_cold_boot` | Envia MAC e IPs do aparelho a um webhook externo | Remover |
| `S99test_mqtt`, `test_mqtt` | Fala com um servidor MQTT da rede interna do fabricante | Remover |
| `S99test_plugin`, `test_plugin` | Teste de periféricos | Remover |

## Execução de código a partir da área gravável

| Componente | O que faz | Ação |
| :--- | :--- | :--- |
| `S99custom` | Executa como root, a cada boot, qualquer `S??*` em `/etc/kvmd/user/scripts/` | Remover; essa pasta sobrevive à atualização que mantém a configuração |
| `S99-auto-reboot` | Executa scripts de teste em `/userdata/rockchip-test/` se existirem | Remover |

## O que fica

| Componente | Por quê |
| :--- | :--- |
| `gl-pion` | Motor local de vídeo WebRTC e HID usado pela web (`/pion/ws`); fechado, sob observação |
| `gl_kvm_gui` | Telinha; fechado, a ser substituído numa fase posterior |
| `glweb` | Web; fechada, a ser substituída numa fase posterior |
| `kvmd`, `janus`, `ustreamer`, `nginx` | Núcleo do KVM |
| `repeater`, `glmwan`, `gl-route-monitor` | Rede local (repetidor Wi-Fi, múltiplas WANs, rotas) |

## Saídas para a internet ainda em aberto

| Origem | Destino | Proposta |
| :--- | :--- | :--- |
| connman | Checagem de conectividade em servidor externo | Desligar a checagem |
| janus | STUN do Google | Tirar o STUN; uso em rede local não precisa |
| `gl-route-monitor` | A verificar | Ler antes de decidir |
