################################################################################
#
# font-space-grotesk
#
################################################################################

FONT_SPACE_GROTESK_VERSION = 03507d024a01282884232081fc6011c09ff4e849
FONT_SPACE_GROTESK_SITE = https://raw.githubusercontent.com/floriankarsten/space-grotesk/$(FONT_SPACE_GROTESK_VERSION)/fonts/ttf/static
FONT_SPACE_GROTESK_SOURCE = SpaceGrotesk-Bold.ttf
FONT_SPACE_GROTESK_EXTRA_DOWNLOADS = \
	https://raw.githubusercontent.com/floriankarsten/space-grotesk/$(FONT_SPACE_GROTESK_VERSION)/OFL.txt
FONT_SPACE_GROTESK_LICENSE = OFL-1.1
FONT_SPACE_GROTESK_LICENSE_FILES = OFL.txt

define FONT_SPACE_GROTESK_EXTRACT_CMDS
	cp $(FONT_SPACE_GROTESK_DL_DIR)/SpaceGrotesk-Bold.ttf $(FONT_SPACE_GROTESK_DL_DIR)/OFL.txt $(@D)/
endef

define FONT_SPACE_GROTESK_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0644 -t $(TARGET_DIR)/usr/share/fonts/space-grotesk $(@D)/SpaceGrotesk-Bold.ttf
endef

$(eval $(generic-package))
