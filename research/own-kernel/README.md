# Teste do kernel próprio

Como o primeiro kernel próprio foi montado e testado no Comet de desenvolvimento em 2026-12-06. O
resultado está em [docs/kernel.md](../../docs/kernel.md).

## Montagem

Em container `debian:trixie-slim` arm64:

1. `rockchip-linux/kernel`, ramo `develop-6.1`, commit `77168c8d5`, com `patches/kernel/0*.patch`.
2. Wi-Fi: o driver público da AICSemi para o AIC8800 SDIO (`radxa-pkg/aic8800`, commit `5562c25`,
   pasta `src/SDIO/driver_fw/driver/aic8800`, versão 6.4.3.0, a mesma que a GL.iNet usa, só que mais
   nova), com `patches/aic8800/0001-linux-sem-android.patch` (tira o `ANDROID_PLATFORM`, que escolhe a API errada do cfg80211
   num kernel Linux comum; a GL.iNet fez o mesmo). O firmware continua o de `/vendor/etc/firmware`.
   O MAC vem do `scripts/aparelho/wifi-mac.sh` (abaixo). O `gl-hw-info` da GL.iNet continua até a fase 2 (rastreio #30),
   porque o `repeater` da GL.iNet precisa dele para conectar (seção no fim).
3. `build.sh` compila kernel, módulos e device tree, acrescenta `panic=10` aos `bootargs`, troca o
   `rk-kernel.dtb` dentro da imagem `resource` da GL.iNet (`repack-resource.py`) e gera a imagem FIT
   (`rackside-test.its`, `mkimage -E -p 0x800`, sem assinatura).
4. Os módulos vão para `/lib/modules/6.1.172` **sem índice** (`modules.*`): com índice, o udev carrega o
   Wi-Fi antes do `gl-hw-info` entregar o MAC, e o aparelho troca de MAC e de IP.

## No aparelho

- `deadman.sh` é chamado pelo `S09re-mountall.sh` e só age no kernel de teste: guarda `dmesg` e estado
  em `/userdata/rackside-test/kernel/logs` e reinicia em 10 minutos, a menos que exista
  `/tmp/rs-kernel-ok`.
- `wifi-mac.sh` (cópia de `scripts/aparelho/wifi-mac.sh` com uma linha a mais no início, que sai se o
  kernel não for o 6.1.172) é chamado pelo `S40aic8800` logo depois do `insmod` e só age no kernel de teste: lê o
  MAC base da partição de fábrica (`/dev/mmcblk0p9`, posição `0x0a`) e dá ao `wlan0` o MAC base + 1,
  o mesmo que o driver da GL.iNet usava.
- No kernel de teste, o `deadman.sh` também abre um terminal de root numa porta serial pela USB do KVM
  (`/dev/cu.usbmodem…` no computador ligado ao KVM), para o aparelho ficar acessível sem rede. Isso é
  só do teste no aparelho de desenvolvimento; no produto a porta será opcional e desligada por padrão
  (rastreio #29).
- Trocar o driver de Wi-Fi com o aparelho ligado não funciona: depois do `rmmod` do `aic8800_bsp` o
  chip some do barramento e nenhum driver o acha de novo até reiniciar. A troca é sempre pelo boot.
- A imagem vai para a partição `recovery` (`/dev/mmcblk0p4`), conferida por sha256 depois de gravada.
- Reinício para ela, uma vez só:
  `python3 -c 'import ctypes,os; os.sync(); ctypes.CDLL(None).syscall(142, 0xfee1dead, 672274793, 0xA1B2C3D4, b"recovery")'`.
  O `reboot` do BusyBox não aceita o argumento.
- Pane fica em `/sys/fs/pstore` (ramoops) e aparece no boot seguinte, já no kernel da GL.iNet.
- Captura de vídeo: antes de abrir o `/dev/video0`, acordar o divisor HDMI como o kvmd faz
  (`kill -USR1 $(cat /var/run/lt86102sxe_setup.pid)`; `-USR2` ao terminar).

## Wi-Fi sem `gl-hw-info` (2026-12-06)

O driver público funciona: carrega o firmware, busca redes e fica com o MAC certo
(`94:83:c4:00:3c:5a`). Mas o aparelho não conecta, porque quem conecta no sistema da GL.iNet é o
`repeater` (`/usr/bin/repeater`, Lua compilado, fechado). Ele guarda as redes e senhas em
`/etc/glinet/gl-repeater.conf` e as entrega ao `wpa_supplicant`; o `connman` não guarda senha nenhuma.
O `repeater` lê `/proc/gl-hw-info/model` e, sem o `gl-hw-info`, não fica rodando (não aparece no
`ps` do boot de teste). Enquanto o sistema for o da GL.iNet (fase 1), tirar o `gl-hw-info` deixa o
aparelho sem Wi-Fi.

Com o `gl-hw-info` de volta (opção 1, decidida em 2026-12-06), o kernel de teste com o driver público
conectou sozinho na rede depois do boot, com o MAC `94:83:c4:00:3c:5a`.
