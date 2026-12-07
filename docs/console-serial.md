# Console serial pela USB do KVM

Uma porta serial pelo mesmo cabo USB que leva teclado e mouse ao computador controlado. Serve para
entrar no Comet quando a rede falha. **Vem desligada e só liga por escolha de quem administra o
aparelho.** Rastreio #29.

## O risco

Com a porta ligada, o computador ligado à USB do KVM passa a ter uma entrada para o próprio KVM. Com o
terminal de login ligado, qualquer pessoa ou programa naquele computador pode tentar entrar no Comet sem
passar pela rede. Só ligue se confiar no computador controlado, e troque antes as senhas padrão. O
PiKVM dá o mesmo aviso.

## Como funciona (sistema próprio, fases 2 e 3)

Segue o PiKVM ([Serial-over-USB connection](https://docs.pikvm.org/usb_serial/)), em dois passos
independentes, os dois desligados por padrão:

1. **A porta.** Em `/etc/kvmd/override.yaml`:

   ```yaml
   otg:
       devices:
           serial:
               enabled: true
   ```

   O `kvmd-otg` acrescenta uma função ACM ao gadget USB, e o computador controlado passa a ver uma porta
   serial (`/dev/ttyACM0` no Linux, `/dev/cu.usbmodem…` no macOS). Sem o passo 2, a porta não dá acesso a
   nada: serve para trocar dados com programas que a abram de propósito.

2. **O terminal de login.** O serviço `kvmd-otg-getty@ttyGS0` põe um `getty` na porta, pedindo usuário e
   senha. O `root` só entra por ali se `ttyGS0` estiver em `/etc/securetty`.

O kernel tem suporte à função (`CONFIG_USB_CONFIGFS_ACM=y` em `patches/kernel/rackside.config`), mas
nada a cria sem o passo 1. A imagem não traz nenhum dos dois passos ligados, e a atualização não os liga.

## Fase 1

A imagem de transição usa o kernel e o gadget USB da GL.iNet e não oferece a porta.

## No aparelho de desenvolvimento

A imagem de desenvolvimento do sistema próprio (`br2-external/board/rm10/overlay-dev`) liga os dois passos
do jeito do PiKVM, para o Comet de desenvolvimento ficar acessível sem rede: a porta por
`/etc/kvmd/override.d/90-dev-serial.yaml` e o `kvmd-otg-getty@ttyGS0` com entrada automática de root, sem
senha. Isso só existe nessa imagem; a imagem do produto não leva o `overlay-dev`.

O teste do kernel próprio (`teste/kernel-proprio/deadman.sh`) fazia o mesmo com um gadget só de porta
serial, só no kernel de teste.

## A fazer

- Uma chave na página de extras e na telinha, com o aviso acima, que liga e desliga os dois passos.
- Confirmar, no Comet, que a função ACM cabe no gadget junto com teclado, mouse e mídia virtual: o PiKVM
  avisa que os endpoints USB são poucos.
