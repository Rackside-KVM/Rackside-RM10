################################################################################
#
# rm10-screen
#
################################################################################

RM10_SCREEN_VERSION = local
RM10_SCREEN_SITE = $(BR2_EXTERNAL_RM10_PATH)/../src/rm10-screen
RM10_SCREEN_SITE_METHOD = local
RM10_SCREEN_LICENSE = LicenseRef-PolyForm-Shield-1.0.0
RM10_SCREEN_LICENSE_FILES = LICENSE.md
RM10_SCREEN_DEPENDENCIES = lvgl jansson jpeg font-space-grotesk font-jetbrains-mono font-inter

# Its own user: touch (input), kvmd's socket (kvmd, kvmd-selfauth) and the capture chip's subdevice and the
# preview's memory (kvmd-media-read, group made by the kvmd package). Not group video: the framebuffer, the DRM
# card and the backlight are its own through 61-rm10-screen.rules, so kvmd (in video) cannot read the code off
# the panel or draw over it.
define RM10_SCREEN_USERS
	rm10-screen -1 rm10-screen -1 * - - input,kvmd,kvmd-selfauth,kvmd-media-read Front screen
endef

# The unit tests run on the build machine first.
define RM10_SCREEN_BUILD_CMDS
	$(MAKE) -C $(@D) test CC="$(HOSTCC)" CFLAGS="-O2" BUILD=$(@D)/build-host
	$(TARGET_MAKE_ENV) $(MAKE) -C $(@D) CC="$(TARGET_CC)" CFLAGS="$(TARGET_CFLAGS)" \
		LDFLAGS="$(TARGET_LDFLAGS)" LVGL_DIR=$(LVGL_DIR) BUILD=$(@D)/build all
endef

define RM10_SCREEN_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 $(@D)/build/rm10-screen $(TARGET_DIR)/usr/bin/rm10-screen
	$(INSTALL) -D -m 0644 $(RM10_SCREEN_PKGDIR)/61-rm10-screen.rules \
		$(TARGET_DIR)/usr/lib/udev/rules.d/61-rm10-screen.rules
	$(INSTALL) -D -m 0440 $(RM10_SCREEN_PKGDIR)/sudoers $(TARGET_DIR)/etc/sudoers.d/rm10-screen
endef

define RM10_SCREEN_INSTALL_INIT_SYSTEMD
	$(INSTALL) -D -m 0644 $(RM10_SCREEN_PKGDIR)/rm10-screen.service \
		$(TARGET_DIR)/usr/lib/systemd/system/rm10-screen.service
endef

$(eval $(generic-package))
