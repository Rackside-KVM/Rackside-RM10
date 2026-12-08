################################################################################
#
# font-jetbrains-mono
#
################################################################################

FONT_JETBRAINS_MONO_VERSION = 2.304
FONT_JETBRAINS_MONO_SITE = https://raw.githubusercontent.com/JetBrains/JetBrainsMono/v$(FONT_JETBRAINS_MONO_VERSION)/fonts/ttf
FONT_JETBRAINS_MONO_SOURCE = JetBrainsMono-Medium.ttf
FONT_JETBRAINS_MONO_EXTRA_DOWNLOADS = \
	$(FONT_JETBRAINS_MONO_SITE)/JetBrainsMono-SemiBold.ttf \
	https://raw.githubusercontent.com/JetBrains/JetBrainsMono/v$(FONT_JETBRAINS_MONO_VERSION)/OFL.txt
FONT_JETBRAINS_MONO_LICENSE = OFL-1.1
FONT_JETBRAINS_MONO_LICENSE_FILES = OFL.txt

define FONT_JETBRAINS_MONO_EXTRACT_CMDS
	cp $(FONT_JETBRAINS_MONO_DL_DIR)/JetBrainsMono-Medium.ttf $(FONT_JETBRAINS_MONO_DL_DIR)/JetBrainsMono-SemiBold.ttf \
		$(FONT_JETBRAINS_MONO_DL_DIR)/OFL.txt $(@D)/
endef

define FONT_JETBRAINS_MONO_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0644 -t $(TARGET_DIR)/usr/share/fonts/jetbrains-mono \
		$(@D)/JetBrainsMono-Medium.ttf $(@D)/JetBrainsMono-SemiBold.ttf
endef

$(eval $(generic-package))
