################################################################################
#
# lt86102d
#
################################################################################

LT86102D_VERSION = local
LT86102D_SITE = $(BR2_EXTERNAL_RM10_PATH)/../src/lt86102d
LT86102D_SITE_METHOD = local
LT86102D_LICENSE = LicenseRef-PolyForm-Shield-1.0.0
LT86102D_LICENSE_FILES = LICENSE.md

# The EDID test runs on the build machine before the program is built for the target.
define LT86102D_BUILD_CMDS
	$(HOSTCC) -O2 -Wall -Wextra -Werror -Wno-unused-function -o $(@D)/edid_test $(@D)/test/edid_test.c
	$(@D)/edid_test $(@D)/test/edid-capture.hex $(@D)/test/edid-monitor-4k.hex \
		$(@D)/test/edid-4k-expected.hex > $(@D)/edid_test.log || { cat $(@D)/edid_test.log; exit 1; }
	$(TARGET_CC) $(TARGET_CFLAGS) $(TARGET_LDFLAGS) -Wall -Wextra -Werror \
		-o $(@D)/lt86102d $(@D)/lt86102d.c
endef

define LT86102D_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 $(@D)/lt86102d $(TARGET_DIR)/usr/sbin/lt86102d
endef

define LT86102D_INSTALL_INIT_SYSTEMD
	$(INSTALL) -D -m 0644 $(LT86102D_PKGDIR)/lt86102d.service \
		$(TARGET_DIR)/usr/lib/systemd/system/lt86102d.service
endef

$(eval $(generic-package))
