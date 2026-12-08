################################################################################
#
# aic8800
#
################################################################################

AIC8800_VERSION = 5562c254b0231be34588dc608ec28c4f1d613285
AIC8800_SITE = $(call github,radxa-pkg,aic8800,$(AIC8800_VERSION))
AIC8800_LICENSE = GPL-2.0 (driver), AICSemi binary firmware as published by Radxa (firmware)
AIC8800_LICENSE_FILES = LICENSE
AIC8800_MODULE_SUBDIRS = src/SDIO/driver_fw/driver/aic8800
# Patches: patches/aic8800 in this repository, through BR2_GLOBAL_PATCH_DIR.
AIC8800_MODULE_MAKE_OPTS = \
	CONFIG_PLATFORM_ROCKCHIP2=y \
	CONFIG_PLATFORM_UBUNTU=n \
	CONFIG_AIC_WLAN_SUPPORT=m \
	CONFIG_AIC8800_WLAN_SUPPORT=m \
	CONFIG_AIC8800_BTLPM_SUPPORT=m \
	CONFIG_AIC_FW_PATH='"/lib/firmware/aic8800D80"'

# The chip's firmware and settings, as published in the same repository (the SDIO flavour of the
# AIC8800D80); patches/aic8800/0002 sets the Comet's transmit power. Path: CONFIG_AIC_FW_PATH above.
define AIC8800_INSTALL_FIRMWARE
	rm -rf $(TARGET_DIR)/lib/firmware/aic8800D80
	mkdir -p $(TARGET_DIR)/lib/firmware/aic8800D80
	cp -p $(@D)/src/SDIO/driver_fw/fw/aic8800D80/* $(TARGET_DIR)/lib/firmware/aic8800D80/
endef
AIC8800_POST_INSTALL_TARGET_HOOKS += AIC8800_INSTALL_FIRMWARE

$(eval $(kernel-module))
$(eval $(generic-package))
