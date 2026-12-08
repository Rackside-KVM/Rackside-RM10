################################################################################
#
# font-inter
#
################################################################################

FONT_INTER_VERSION = 4.1
FONT_INTER_SITE = https://github.com/rsms/inter/releases/download/v$(FONT_INTER_VERSION)
FONT_INTER_SOURCE = Inter-$(FONT_INTER_VERSION).zip
FONT_INTER_LICENSE = OFL-1.1
FONT_INTER_LICENSE_FILES = LICENSE.txt

define FONT_INTER_EXTRACT_CMDS
	$(UNZIP) -d $(@D) $(FONT_INTER_DL_DIR)/$(FONT_INTER_SOURCE) LICENSE.txt \
		extras/ttf/Inter-Regular.ttf extras/ttf/Inter-Medium.ttf extras/ttf/Inter-SemiBold.ttf
endef

define FONT_INTER_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0644 -t $(TARGET_DIR)/usr/share/fonts/inter \
		$(@D)/extras/ttf/Inter-Regular.ttf $(@D)/extras/ttf/Inter-Medium.ttf $(@D)/extras/ttf/Inter-SemiBold.ttf
endef

$(eval $(generic-package))
