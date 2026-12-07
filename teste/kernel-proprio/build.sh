#!/bin/bash
# Kernel test build. Runs in debian:trixie-slim arm64 with: /k/src = rockchip-linux/kernel develop-6.1 77168c8d5
# with patches/kernel/0*.patch applied, /k/pub/aic8800 = the public AIC8800 SDIO driver with patches/aic8800/0001-linux-sem-android.patch, /k/glm/gl-hw-info = the vendor gl-hw-info source (see README),
# /t = this folder plus rackside.config and resource-gl.img (the resource image of the vendor boot partition).
set -e
cd /k/src
make -s O=/k/out ARCH=arm64 rv1126bp_gl_rm10_defconfig
scripts/kconfig/merge_config.sh -m -O /k/out /k/out/.config /t/rackside.config >/dev/null
make -s O=/k/out ARCH=arm64 olddefconfig
grep -E "^CONFIG_(ROCKCHIP_MPP_SERVICE|ROCKCHIP_MPP_RKVENC2|HWSPINLOCK|HWSPINLOCK_ROCKCHIP)=" /k/out/.config
make O=/k/out ARCH=arm64 -j$(nproc) Image modules rockchip/rv1126bp-gl-rm10.dtb > /k/out/build.log 2>&1 || { grep -E "error" /k/out/build.log | head; exit 1; }
make -s -C /k/out M=/k/glm/gl-hw-info CONFIG_GL_HW_INFO=m -j$(nproc) modules > /k/glm/build.log 2>&1 || { tail /k/glm/build.log; exit 1; }
make -s -C /k/out M=/k/pub/aic8800 CONFIG_PLATFORM_ROCKCHIP2=y CONFIG_PLATFORM_UBUNTU=n CONFIG_AIC_WLAN_SUPPORT=m CONFIG_AIC8800_WLAN_SUPPORT=m CONFIG_AIC8800_BTLPM_SUPPORT=m -j$(nproc) modules > /k/pub/build.log 2>&1 || { grep -E "error" /k/pub/build.log | head; exit 1; }
cd /t; cp /k/out/arch/arm64/boot/Image .; cp /k/out/arch/arm64/boot/dts/rockchip/rv1126bp-gl-rm10.dtb .
fdtput -t s rv1126bp-gl-rm10.dtb /chosen bootargs "$(fdtget -t s rv1126bp-gl-rm10.dtb /chosen bootargs) panic=10"
python3 -I repack-resource.py resource-gl.img rv1126bp-gl-rm10.dtb resource.img
mkimage -E -p 0x800 -f rackside-test.its rackside-test.img >/dev/null
rm -rf mods; make -s -C /k/src O=/k/out ARCH=arm64 INSTALL_MOD_PATH=/t/mods INSTALL_MOD_STRIP=1 modules_install >/dev/null
M=mods/lib/modules/6.1.172; rm -f $M/build $M/source; cp /k/glm/gl-hw-info/gl-hw-info.ko /k/pub/aic8800/*/*.ko $M/; strip --strip-debug $M/*.ko; rm -f $M/modules.*  # like the vendor system: no index, so udev never autoloads Wi-Fi before S40aic8800
tar -czf mods-6.1.172.tgz -C mods/lib/modules 6.1.172; sha256sum rackside-test.img | cut -c1-16
