################################################################################
#
# rm10-extras
#
################################################################################

RM10_EXTRAS_VERSION = local
RM10_EXTRAS_SITE = $(BR2_EXTERNAL_RM10_PATH)/../src/rm10-extras
RM10_EXTRAS_SITE_METHOD = local
RM10_EXTRAS_LICENSE = LicenseRef-PolyForm-Shield-1.0.0, GPL-3.0+ (kvmd ATX plugin)
RM10_EXTRAS_LICENSE_FILES = LICENSE.md kvmd-plugins/COPYING
RM10_EXTRAS_DEPENDENCIES = kvmd host-python3

# Its own user; netdev may drive wpa_supplicant through its control socket (network-state sets it).
# kvmd-atx: a group only for kvmd, which owns the USB ATX board's serial device (99-kvmd.rules).
define RM10_EXTRAS_USERS
	- - kvmd-atx -1 - - - - -
	rm10-extras -1 rm10-extras -1 * - - netdev Extras pages API
endef

# The parsing tests run on the build machine first.
define RM10_EXTRAS_BUILD_CMDS
	cd $(@D) && $(HOST_DIR)/bin/python3 -B test/test_wpa.py && $(HOST_DIR)/bin/python3 -B test/test_net_apply.py \
		&& $(HOST_DIR)/bin/python3 -B test/test_port_apply.py && $(HOST_DIR)/bin/python3 -B test/test_auth_apply.py \
		&& $(HOST_DIR)/bin/python3 -B test/test_pages.py && $(HOST_DIR)/bin/python3 -B test/test_sys_apply.py \
		&& $(HOST_DIR)/bin/python3 -B test/test_update.py \
		&& $(HOST_DIR)/bin/python3 -B test/test_twofa.py && $(HOST_DIR)/bin/python3 -B test/test_atx_usb.py
endef

define RM10_EXTRAS_INSTALL_TARGET_CMDS
	mkdir -p $(TARGET_DIR)/usr/lib/rm10-extras
	cp -r $(@D)/rm10extras $(TARGET_DIR)/usr/lib/rm10-extras/
	find $(TARGET_DIR)/usr/lib/rm10-extras -name __pycache__ -prune -exec rm -rf {} +
	$(INSTALL) -D -m 0755 -t $(TARGET_DIR)/usr/libexec/rm10-extras $(@D)/helpers/net-apply $(@D)/helpers/port-apply \
		$(@D)/helpers/auth-apply $(@D)/helpers/sys-apply
	$(INSTALL) -D -m 0644 $(BR2_EXTERNAL_RM10_PATH)/../config/release-key.pub.pem \
		$(TARGET_DIR)/usr/share/rm10/release-key.pub.pem
	$(INSTALL) -D -m 0440 $(RM10_EXTRAS_PKGDIR)/sudoers $(TARGET_DIR)/etc/sudoers.d/rm10-extras
	# The USB ATX board's plugin: kvmd loads plugins by module name (kvmd.plugins.atx.usb), so it goes
	# into kvmd's own package. Python's byte-compile step at the build's end covers it.
	$(INSTALL) -D -m 0644 $(@D)/kvmd-plugins/atx/usb.py \
		$(TARGET_DIR)/usr/lib/python$(PYTHON3_VERSION_MAJOR)/site-packages/kvmd/plugins/atx/usb.py
endef

# The pages go into kvmd's /usr/share/kvmd, which kvmd's own install empties first. Copied at every
# build's end, so a later kvmd reinstall (kvmd-dirclean, kvmd-rebuild) cannot leave the image without them.
define RM10_EXTRAS_INSTALL_PAGES
	mkdir -p $(TARGET_DIR)/usr/share/kvmd/extras $(TARGET_DIR)/usr/share/kvmd/web
	cp -r $(RM10_EXTRAS_DIR)/extras/. $(TARGET_DIR)/usr/share/kvmd/extras/
	cp -r $(RM10_EXTRAS_DIR)/web/. $(TARGET_DIR)/usr/share/kvmd/web/
endef
RM10_EXTRAS_TARGET_FINALIZE_HOOKS += RM10_EXTRAS_INSTALL_PAGES

define RM10_EXTRAS_INSTALL_INIT_SYSTEMD
	$(INSTALL) -D -m 0644 -t $(TARGET_DIR)/usr/lib/systemd/system \
		$(RM10_EXTRAS_PKGDIR)/rm10-extras.socket $(RM10_EXTRAS_PKGDIR)/rm10-extras-screen.socket \
		$(RM10_EXTRAS_PKGDIR)/rm10-extras.service
endef

$(eval $(generic-package))
