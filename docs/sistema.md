# Sistema próprio (fase 2)

A base do sistema montada do fonte com o Buildroot, sem a imagem da GL.iNet por baixo. Rastreio #23.

## O que tem

| Parte | Origem |
| :--- | :--- |
| Buildroot | 2026.02.3 (LTS), compilador e glibc montados do fonte |
| Kernel | `rockchip-linux/kernel` `develop-6.1` com `patches/kernel` e `rackside.config` |
| Inicialização | systemd |
| Rede | `systemd-networkd` (cabo e Wi-Fi por DHCP), `systemd-resolved`, `wpa_supplicant` |
| Wi-Fi | driver público (`patches/aic8800`), firmware da camada OEM em `/lib/firmware/aic8800D80` |
| Divisor HDMI | `lt86102d` (`src/lt86102d`) |
| Acesso | OpenSSH, só com chave |
| Marca | `config/marca.env`: nome do aparelho na rede, `os-release` e mensagem de entrada |

Não tem nenhum programa da GL.iNet: nem `gl-hw-info` (rastreio #30), nem `repeater`, nem a web e a telinha
deles. O KVM (kvmd, vídeo, web) entra na fase 3.

## Decisões

- **systemd, e não o BusyBox init da GL.iNet.** O kvmd do PiKVM conta com o systemd (serviços do
  `kvmd-otg`, terminal na porta serial, registros). Com ele, os patches do kvmd que contornavam a falta do
  systemd deixam de ser necessários na fase 3.
- **MAC da partição de fábrica.** Um serviço lê o MAC base (partição 9, posição `0x0a`) antes do `udev` e
  escreve arquivos `.link` do systemd: o cabo fica com o MAC base e o Wi-Fi com o MAC base + 1, como no
  sistema da GL.iNet. As interfaces já nascem com o MAC certo, sem corrida com a rede.
- **O que persiste fica em `/userdata/system`**: chaves do SSH (`ssh/`), redes Wi-Fi (`wifi/`),
  registros de boots de teste (`logs/`). O resto do sistema volta ao estado da imagem a cada boot.
- **Saídas para a internet**: NTP em `pool.ntp.org` quando o DHCP não informa servidor (a placa não tem
  bateria de relógio). DNS só o que a rede entrega: o `systemd-resolved` vem sem os servidores públicos
  de reserva que ele traz por padrão.

## Boot de desenvolvimento

Enquanto a base é testada, nada do sistema da GL.iNet é sobrescrito:

1. A imagem de boot (`boot-dev.img`: kernel, device tree, um `resource` só com o device tree e um
   initramfs) vai para a partição `recovery`, como nos testes do kernel.
2. O sistema (`rootfs.squashfs`) vai para `/userdata/system/rootfs.squashfs`.
3. O `/init` do initramfs (`br2-external/package/initramfs-init`) monta a partição `userdata`, monta a
   imagem por loop com uma camada gravável na memória, e passa para o systemd. Em qualquer falha, reinicia.
4. Reinício para a `recovery`, uma vez só (o mesmo comando dos testes do kernel). Um reinício normal, uma
   pane do kernel (`CONFIG_PANIC_TIMEOUT=10`) ou o temporizador de 10 minutos (`dev-deadman`, desligado
   criando `/run/boot-ok`) voltam ao sistema da GL.iNet.

Só neste boot, para o aparelho de desenvolvimento ficar acessível sem rede, há um terminal de root na porta
serial pela USB do KVM (`overlay-dev`). No produto essa porta é opcional e vem desligada
([console-serial.md](console-serial.md)).

O `resource` da GL.iNet também traz as telas do U-Boot (`uboot_*.bmp`, guia do botão de recuperação).
Quando a fase terminar e a partição `boot` passar a ser a nossa, essas telas precisam vir da camada OEM ou
ser refeitas.

## No aparelho (2026-12-07)

Primeiro boot do sistema próprio no Comet de desenvolvimento, pela `recovery`:

| Medida | Resultado |
| :--- | :--- |
| Boot até o systemd pronto | cerca de 20 s; `systemctl is-system-running` = `running`, nenhum serviço com falha |
| Wi-Fi | conecta sozinho, MAC `…b8:88`, mesmo IP do sistema da GL.iNet (DHCP pelo MAC) |
| Cabo | MAC `…b8:87`, o da GL.iNet (sem cabo ligado no teste) |
| SSH | só chave, chaves do servidor em `/userdata/system/ssh` (mantidas entre boots) |
| Relógio | sincronizado por NTP |
| Divisor HDMI | `lt86102d` sobe sozinho; com o Mac acordado, 4K30 e captura de 10 quadros 3840x2160 |
| Memória em uso | 65 MB de 987 (o sistema da GL.iNet usa cerca de 395) |
| Imagem | `rootfs.squashfs` 25 MB, `boot-dev.img` 17 MB |

Ajustes que o teste mostrou: o OpenSSH do Buildroot não lê `sshd_config.d` (o post-build acrescenta o
`Include`); o `systemd-networkd` se identifica ao DHCP por DUID e recebia outro IP (`ClientIdentifier=mac`);
o padrão do systemd para `kernel.pid_max` não é aceito por este kernel (arquivo vazio no lugar).

## Como montar

Precisa do `podman`. A camada OEM sai da imagem oficial que cada pessoa baixa:

```sh
./build.sh oem glkvm-RM10-1.10.3-1122-1795347044.img oem/
scripts/sistema.sh oem/
```

O Buildroot, os downloads e a saída ficam no volume `rs-br` do podman; as imagens em `/b/out/images`.
