################################################################################
#
# lvgl
#
################################################################################

# Source only: the app that uses it builds it with its own settings (lv_conf.h), from $(LVGL_DIR).
LVGL_VERSION = 9.6.0
LVGL_SITE = $(call github,lvgl,lvgl,v$(LVGL_VERSION))
LVGL_LICENSE = MIT
LVGL_LICENSE_FILES = LICENCE.txt
LVGL_INSTALL_TARGET = NO

$(eval $(generic-package))
