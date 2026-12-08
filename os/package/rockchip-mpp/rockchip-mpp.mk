################################################################################
#
# rockchip-mpp
#
################################################################################

# develop branch, 2026-11-03 (after release 1.1.0); RV1126B support is in osal/mpp_soc.c.
ROCKCHIP_MPP_VERSION = 9b56348cc61393c84662e6d6dd78feae67773a36
ROCKCHIP_MPP_SITE = $(call github,rockchip-linux,mpp,$(ROCKCHIP_MPP_VERSION))
ROCKCHIP_MPP_LICENSE = Apache-2.0, MIT
ROCKCHIP_MPP_LICENSE_FILES = LICENSES/Apache-2.0 LICENSES/MIT
ROCKCHIP_MPP_INSTALL_STAGING = YES
ROCKCHIP_MPP_CONF_OPTS = -DBUILD_TEST=OFF -DWARNINGS_AS_ERRORS=OFF

$(eval $(cmake-package))
