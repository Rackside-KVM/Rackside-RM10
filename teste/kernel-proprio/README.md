# Teste do kernel próprio

Como o primeiro kernel próprio foi montado e testado no Comet de desenvolvimento em 2026-12-06. O
resultado está em [docs/kernel.md](../../docs/kernel.md).

## Montagem

Em container `debian:trixie-slim` arm64:

1. `rockchip-linux/kernel`, ramo `develop-6.1`, commit `77168c8d5`, com `patches/kernel/0*.patch`.
2. Módulos externos, compilados contra esse kernel: `drivers/net/wireless/aic8800` e `drivers/gl-hw-info`
   do fonte da GL.iNet (só neste teste, para o Wi-Fi manter o MAC do aparelho).
3. `build.sh` compila kernel, módulos e device tree, acrescenta `panic=10` aos `bootargs`, troca o
   `rk-kernel.dtb` dentro da imagem `resource` da GL.iNet (`repack-resource.py`) e gera a imagem FIT
   (`rackside-test.its`, `mkimage -E -p 0x800`, sem assinatura).
4. Os módulos vão para `/lib/modules/6.1.172` **sem índice** (`modules.*`): com índice, o udev carrega o
   Wi-Fi antes do `gl-hw-info` entregar o MAC, e o aparelho troca de MAC e de IP.

## No aparelho

- `deadman.sh` é chamado pelo `S09re-mountall.sh` e só age no kernel de teste: guarda `dmesg` e estado
  em `/userdata/rackside-test/kernel/logs` e reinicia em 10 minutos, a menos que exista
  `/tmp/rs-kernel-ok`.
- A imagem vai para a partição `recovery` (`/dev/mmcblk0p4`), conferida por sha256 depois de gravada.
- Reinício para ela, uma vez só:
  `python3 -c 'import ctypes,os; os.sync(); ctypes.CDLL(None).syscall(142, 0xfee1dead, 672274793, 0xA1B2C3D4, b"recovery")'`.
  O `reboot` do BusyBox não aceita o argumento.
- Pane fica em `/sys/fs/pstore` (ramoops) e aparece no boot seguinte, já no kernel da GL.iNet.
- Captura de vídeo: antes de abrir o `/dev/video0`, acordar o divisor HDMI como o kvmd faz
  (`kill -USR1 $(cat /var/run/lt86102sxe_setup.pid)`; `-USR2` ao terminar).
