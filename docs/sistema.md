# Sistema próprio (fase 2)

A base do sistema montada do fonte com o Buildroot, sem a imagem da GL.iNet por baixo. Rastreio #23.

## O que tem

| Parte | Origem |
| :--- | :--- |
| Buildroot | 2026.02.3 (LTS), compilador e glibc montados do fonte |
| Kernel | `rockchip-linux/kernel` `develop-6.1` com `patches/kernel` e `rm10.config` |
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
- **Senha do root travada na imagem.** Até 2026-12-07 o campo da senha do `root` vinha vazio e havia
  terminal de login na serial interna da placa: quem abrisse a caixa entrava como root sem senha. Agora
  vem `*`, e a senha que o administrador definir persiste em `/userdata`
  ([console-serial.md](console-serial.md)).
- **O `wpa_supplicant` usa o arquivo de `/userdata` direto.** Ele salva escrevendo um arquivo novo e
  renomeando por cima; pelo link antigo em `/etc`, salvar trocava o link por um arquivo comum na memória,
  que sumia no reinício e ficava legível para todos (achado em 2026-12-07). O `network-state` cria o
  arquivo se faltar, deixa só para o root e libera o socket de controle para o grupo `netdev`.
- **Saídas para a internet**: NTP em `pool.ntp.org` quando o DHCP não informa servidor (a placa não tem
  bateria de relógio). DNS só o que a rede entrega: o `systemd-resolved` vem sem os servidores públicos
  de reserva que ele traz por padrão.
- **Reset de fábrica**: segurar o botão reset 10 s (`reset-button`, `factory-reset`). Apaga a senha da
  web, o TOTP, as senhas de IPMI e VNC, as configurações locais do kvmd, a privacidade da saída HDMI, o
  console serial, a identidade USB e EDID, a senha de root, a configuração e o PIN da telinha, as redes
  Wi-Fi, o cabo, o nome, o fuso e as chaves SSH autorizadas. Ficam o sistema, o certificado HTTPS, as
  chaves do host SSH e os logs. Depois a web pede senha nova com o código da telinha. A imagem de
  desenvolvimento guarda as chaves SSH autorizadas (`/usr/lib/rm10/factory-reset.conf`) e reinicia para a
  `recovery` (`reboot-self`), porque lá um reinício normal volta ao sistema da GL.iNet.
  `factory-reset --dry-run` lista o que sairia. A gravação do firmware em si continua com o modo de
  recuperação do U-Boot da GL.iNet.
- **Wi-Fi próprio para configurar pelo celular**: `rm10-ap.service` (o `wpa_supplicant` em modo de
  ponto de acesso, `BR2_PACKAGE_WPA_SUPPLICANT_AP_SUPPORT`, numa interface `ap0` que o `ap-iface` cria
  ao lado do `wlan0`), DHCP do `systemd-networkd` (`30-ap0.network`, 10.42.0.1/24) e o `ap-dns`, que
  responde todo nome com o aparelho. Nunca sobe no boot: o extras liga pelo `net-apply ap start` depois de
  um toque na telinha. Canal: o do Wi-Fi atual quando ele está em 2,4 GHz, senão o 6 (canal de 5 GHz pode
  exigir detecção de radar, que o ponto de acesso não faz). O nginx atende 10.42.0.1:80 só com a página
  e a API do celular, sem login.
- **Nome na rede local**: o `systemd-resolved` responde mDNS no cabo e no Wi-Fi (drop-in `50-mdns.conf`
  em `/usr/lib/systemd/network/<interface>.network.d`), então o aparelho atende por `<nome>.local`, com o
  nome da página Network. LLMNR continua desligado.

## Boot

Desde 2026-12-08, no Comet de desenvolvimento, a partição `boot` é nossa e o sistema da GL.iNet não liga
mais (a partição `rootfs` dele continua lá, sem uso; o U-Boot e a recuperação web dele não mudaram).

- **`boot.img`** (partição `boot`): kernel, device tree, um `resource` com o device tree e as telas do
  U-Boot (`uboot_*.bmp`, `resetting.bmp`, `upgrading.bmp`, tiradas da camada OEM; os logotipos da GL.iNet
  ficam de fora) e um initramfs.
- **Duas cópias do sistema** em `/userdata/system/os`: `a.squashfs` e `b.squashfs`. O `/init` do
  initramfs (`br2-external/package/initramfs-init`, compilado com `SLOTS`) lê `os/state`, monta a imagem
  escolhida por loop com uma camada gravável na memória, e passa para o systemd.
- **Atualização**: `os-slot install <imagem>` põe a imagem nova na cópia que não está rodando e marca
  como teste. No reinício seguinte ela liga uma vez; quando kvmd, nginx e extras sobem, o
  `os-commit.service` a confirma. Qualquer reinício antes disso (à mão, pelo `os-trial-guard` depois de
  10 minutos sem confirmação, por pane do kernel com `panic=10` ou pelo watchdog do chip, 30 s) volta à
  anterior e grava `failed=` no estado. Imagem que não monta é pulada na hora.
- **Watchdog**: o systemd alimenta o watchdog de hardware (`RuntimeWatchdogSec=30s`); kernel ou systemd
  travados reiniciam sozinhos.

Testado no aparelho em 2026-12-08: atualização normal (teste e confirmação), imagem que não monta, teste
que não confirmou (`tried=1`) e o guarda (com 3 s no lugar de 10 min, grava
`/userdata/system/logs/trial-failed.log` e reinicia); nos três casos o aparelho voltou à cópia anterior.

**Para instalar uma imagem nova no desenvolvimento**: copiar para `/userdata/system/next.squashfs`,
`os-slot install /userdata/system/next.squashfs` e reiniciar. Nunca gravar por cima da imagem que está
rodando (`os-slot status` diz qual é): o sistema em uso passa a ler a imagem nova no meio e quebra até
reiniciar. Aconteceu uma vez com o `rootfs.squashfs` do caminho de desenvolvimento.

## Boot de desenvolvimento (recovery)

O caminho anterior continua na partição `recovery`, como rede de segurança:

1. `boot-dev.img` (kernel, device tree, um `resource` só com o device tree e o initramfs sem slots).
2. O sistema em `/userdata/system/rootfs.squashfs`.
3. Reinício para a `recovery`, uma vez só (`systemctl reboot --reboot-argument=recovery`). Um reinício
   normal volta à partição `boot`; o temporizador de 10 minutos (`dev-deadman`, desligado criando
   `/run/boot-ok`) só vale neste caminho.

Também só no boot de desenvolvimento, o `dev-journal-save` grava o journal de cada boot em
`/userdata/system/logs/shutdown-NNNNNN.log` ao desligar (os 10 últimos), para uma falha rara sobreviver ao
reinício que a limpa. O nome é numerado porque a placa não tem bateria de relógio e um boot curto termina
antes do NTP acertar a hora.

Só neste boot, para o aparelho de desenvolvimento ficar acessível sem rede, há um terminal de root na porta
serial pela USB do KVM (`overlay-dev`, pela função serial do `kvmd-otg`). No produto essa porta é opcional e vem desligada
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

## KVM do PiKVM (fase 3, em andamento)

Pacotes no `br2-external/package`, todos do fonte e com hash:

| Pacote | O que é |
| :--- | :--- |
| `rockchip-mpp` | Biblioteca aberta do codificador de vídeo da Rockchip (`rockchip-linux/mpp`, `develop` de 2026-11-03) |
| `pikvm-ustreamer` | `pikvm/ustreamer` com `patches/ustreamer` (H.264 pela MPP, NV12, `--subdev`), o módulo Python e o plugin do Janus |
| `pikvm-janus` | Janus no commit e com as opções do pacote do PiKVM, com o patch dele em `patches/janus-gateway` |
| `kvmd` | `pikvm/kvmd` 4.242 com `patches/kvmd`; usuários do `sysusers.conf` criados na montagem |
| `python-libpass`, `python-pyotp`, `python-zstandard` | Bibliotecas que o kvmd usa e o Buildroot não tem |

A plataforma do Comet (o lugar do pacote `kvmd-platform-*` do PiKVM) fica em `board/rm10/rootfs-overlay`:
`/usr/lib/kvmd/main.yaml` (vídeo NV12 pelo `ustreamer` com MPP a 20 Mbps, HID e mídia virtual pelo `kvmd-otg`,
sem ATX por enquanto) e `99-kvmd.rules` (nomes fixos `/dev/kvmd-*` e acesso do grupo `video` ao
codificador). Só sobem `kvmd`, `kvmd-otg`, `kvmd-nginx`, `kvmd-media` e `kvmd-janus`; os outros serviços
do PiKVM são do hardware dele ou opcionais.

**O que persiste.** Senhas da web, segredo do TOTP, `override.yaml` e o certificado HTTPS ficam em
`/userdata/system/kvmd`, preparados pelo `kvmd-state` a cada boot. Não há senha padrão: até alguém rodar
`kvmd-htpasswd set <usuário>`, ninguém entra na web, a não ser pela página `/setup/`: com um código que só a
telinha mostra, ela cria a senha do `admin` uma vez (`src/rm10-extras/README.md`, First password). No Comet de desenvolvimento foi copiado o
`htpasswd` da web da GL.iNet.

**Saída para a internet.** O `kvmd-janus` pergunta o IP público ao STUN do Google
(`stun.l.google.com:19302`), padrão do PiKVM, para o WebRTC passar por NAT. Decidido em 2026-12-07: fica
assim, como no PiKVM.

**No aparelho (2026-12-07):** os serviços sobem sem falha (181 MB de memória em uso); `ustreamer` como
usuário `kvmd` captura 4K30 e codifica H.264 pela MPP a 20 Mbps com 9% da CPU; o Mac vê o teclado e o mouse
(`PiKVM Composite Device`); o Janus carrega o plugin. Ajustes que o teste pediu: o Python montado de forma
cruzada achava o `sem_getvalue` quebrado (`external.mk` corrige), e o Buildroot ligava todos os serviços
do kvmd (o preset desliga os que não usamos).

**Mídia virtual.** As imagens ficam na partição `media` do eMMC (exFAT, 27 GB), montada em
`/var/lib/kvmd/msd` só para leitura. Para gravar, o kvmd chama `kvmd-helper-otgmsd-remount` pelo `sudo`,
com a mesma regra única do PiKVM (`/etc/sudoers.d/kvmd`). O exFAT não tem dono de arquivo: `uid=kvmd` no
`fstab` entrega a partição ao kvmd. O `kvmd-otg` precisa de dois patches do kernel do PiKVM (`0006` e
`0007`, [kernel.md](kernel.md)). Teste no aparelho: imagem enviada pela API, ligada como CD, e o Mac
montou e leu o arquivo.

**macOS e troca de imagem** (rastreio #32, medido em 2026-12-07 com um kernel de teste que registrava cada
comando SCSI). O gadget está certo: o Mac pergunta pela mídia a cada segundo (`TEST UNIT READY`) e vê na
hora cada imagem posta e tirada (`UNIT ATTENTION`, mídia trocada). Ele trava a mídia, lê o disco, e quem
recusa é o próprio Mac: o `diskarbitrationd` sonda o sistema de arquivos com sucesso, um cliente de
aprovação nega a montagem (`0xF8DA0008`, não permitido) e pede a ejeção, que chega ao gadget como
`START STOP UNIT` com ejetar. Aconteceu com CD e com pendrive, com a tela do Mac bloqueada. Com a tela
desbloqueada o Mac monta os dois: a recusa era do bloqueio da tela. O tipo da unidade (CD ou pendrive) o
Mac só lê quando a USB conecta: por isso o patch `0004` do kvmd reconecta o gadget inteiro quando a imagem
ligada é de outro tipo que a anterior (teclado e mouse somem por uns segundos). Uma reconexão simples
(`UDC` vazio e de volta) basta neste controlador: a imagem continua ligada e o teclado volta. Recusar a
trava da mídia no gadget foi testado e piora: o Mac passa a ignorar o CD.

Com uma imagem montada, desligar pela web não tira o disco do Mac. Ele trava a mídia e deve parar de perguntar
por ela (causa provável, não medida), então o disco fica montado até ser ejetado no próprio Mac. O kvmd do firmware
original da GL.iNet (1.10.3, lido do bytecode) liga e desliga a imagem como o do PiKVM, sem reconectar
a USB em caso nenhum: lá a troca CD/pendrive também falha no Mac. Decisão (2026-12-07): ficar com a
reconexão só na troca de tipo, que já é melhor que o original, sem derrubar teclado e mouse a cada
troca de imagem do mesmo tipo.

**Privacidade da saída HDMI.** Os modos da GL.iNet, no arquivo `/userdata/system/kvmd/privacy` (criado
com `0` pelo `kvmd-state`, dono `kvmd`): `0` saída de passagem sempre ligada, `2` sempre desligada, `3`
desligada enquanto alguém assiste. Na GL.iNet o modo 3 dependia de um programa dela mandar `SIGUSR1` e
`SIGUSR2` ao controlador do divisor; aqui o `lt86102d -w` olha o socket do `ustreamer`, que o kvmd só
roda com alguém na web, e o kvmd não precisa sinalizar um processo de root. Testado no aparelho: a saída
desliga com o vídeo rodando e volta quando ele para. A chave na web está na página de extras Privacy (fase 4, `src/rm10-extras`).

**Wi-Fi e atraso.** O driver AIC8800 vem com o registro de depuração ligado (`aicwf_dbg_level` 1039), e
cada linha ia para o console serial a 1,5 Mbps dentro da recepção do Wi-Fi: milhares por minuto com o vídeo
passando (27 mil em 10 minutos no teste). `/usr/lib/modprobe.d/aic8800.conf` deixa só erros e avisos (3). O console serial também passa a receber só avisos e erros do
kernel (`/etc/sysctl.d/40-printk.conf`); o journal continua com tudo. No aparelho, um quadro leva cerca
de 62 ms da captura ao H.264 pronto: 35 ms para o quadro 4K chegar do chip (um quadro a 30 por segundo)
e 26 ms de codificação (medido com `ustreamer-dump --verbose`).

**Defeito intermitente:** uma vez, com o sinal HDMI chegando depois do boot, a captura não recebeu
quadros até reiniciar. Em quatro tentativas de repetir (Mac acordando 19 s e 50 s depois do boot,
`ustreamer` ou `v4l2-ctl` abrindo a captura primeiro, sinal cortado e devolvido pelo divisor com o
`ustreamer` rodando) a captura voltou sozinha. Rastreio #31.

## Como montar

Precisa do `podman`. A camada OEM sai da imagem oficial que cada pessoa baixa:

```sh
./build.sh oem glkvm-RM10-1.10.3-1122-1795347044.img oem/
scripts/sistema.sh oem/
```

O Buildroot, os downloads e a saída ficam no volume `rs-br` do podman; as imagens em `/b/out/images`.

**Reprodutível.** Duas montagens do zero do mesmo commit (`d4d976c`, 2026-12-07), na mesma pasta de saída,
deram `rootfs.squashfs` e `boot-dev.img` idênticos byte a byte. A primeira prova (`360765a`) só diferiu
no `python-yarl` e no `python-propcache`, corrigidos em `patches/` ([README](../patches/README.md)).
