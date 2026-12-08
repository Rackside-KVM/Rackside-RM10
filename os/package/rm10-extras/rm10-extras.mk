################################################################################
#
# rm10-extras
#
################################################################################

RM10_EXTRAS_VERSION = local
RM10_EXTRAS_SITE = $(BR2_EXTERNAL_RM10_PATH)/../src/rm10-extras
RM10_EXTRAS_SITE_METHOD = local
RM10_EXTRAS_LICENSE = LicenseRef-PolyForm-Shield-1.0.0
RM10_EXTRAS_LICENSE_FILES = LICENSE.md
RM10_EXTRAS_DEPENDENCIES = kvmd host-python3

# Its own user; netdev may drive wpa_supplicant through its control socket (network-state sets it).
define RM10_EXTRAS_USERS
	rm10-extras -1 rm10-extras -1 * - - netdev Extras pages API
endef

# The parsing tests run on the build machine first.
define RM10_EXTRAS_BUILD_CMDS
	cd $(@D) && $(HOST_DIR)/bin/python3 -B test/test_wpa.py && $(HOST_DIR)/bin/python3 -B test/test_net_apply.py \
		&& $(HOST_DIR)/bin/python3 -B test/test_port_apply.py && $(HOST_DIR)/bin/python3 -B test/test_auth_apply.py \
		&& $(HOST_DIR)/bin/python3 -B test/test_pages.py && $(HOST_DIR)/bin/python3 -B test/test_sys_apply.py \
		&& $(HOST_DIR)/bin/python3 -B test/test_update.py
endef

define RM10_EXTRAS_INSTALL_TARGET_CMDS
	mkdir -p $(TARGET_DIR)/usr/lib/rm10-extras
	cp -r $(@D)/rm10extras $(TARGET_DIR)/usr/lib/rm10-extras/
	find $(TARGET_DIR)/usr/lib/rm10-extras -name __pycache__ -prune -exec rm -rf {} +
	mkdir -p $(TARGET_DIR)/usr/share/kvmd/extras $(TARGET_DIR)/usr/share/kvmd/web
	cp -r $(@D)/extras/. $(TARGET_DIR)/usr/share/kvmd/extras/
	cp -r $(@D)/web/. $(TARGET_DIR)/usr/share/kvmd/web/
	$(INSTALL) -D -m 0755 -t $(TARGET_DIR)/usr/libexec/rm10-extras $(@D)/helpers/net-apply $(@D)/helpers/port-apply \
		$(@D)/helpers/auth-apply $(@D)/helpers/sys-apply
	$(INSTALL) -D -m 0644 $(BR2_EXTERNAL_RM10_PATH)/../config/release-key.pub.pem \
		$(TARGET_DIR)/usr/share/rm10/release-key.pub.pem
	$(INSTALL) -D -m 0440 $(RM10_EXTRAS_PKGDIR)/sudoers $(TARGET_DIR)/etc/sudoers.d/rm10-extras
endef

define RM10_EXTRAS_INSTALL_INIT_SYSTEMD
	$(INSTALL) -D -m 0644 -t $(TARGET_DIR)/usr/lib/systemd/system \
		$(RM10_EXTRAS_PKGDIR)/rm10-extras.socket $(RM10_EXTRAS_PKGDIR)/rm10-extras-screen.socket \
		$(RM10_EXTRAS_PKGDIR)/rm10-extras.service
endef

$(eval $(generic-package))
