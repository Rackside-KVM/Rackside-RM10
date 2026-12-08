################################################################################
#
# initramfs-init
#
################################################################################

INITRAMFS_INIT_VERSION = local
INITRAMFS_INIT_SITE = $(INITRAMFS_INIT_PKGDIR)/src
INITRAMFS_INIT_SITE_METHOD = local
INITRAMFS_INIT_LICENSE = LicenseRef-PolyForm-Shield-1.0.0
INITRAMFS_INIT_LICENSE_FILES = LICENSE.md
INITRAMFS_INIT_INSTALL_TARGET = NO
INITRAMFS_INIT_INSTALL_IMAGES = YES

define INITRAMFS_INIT_BUILD_CMDS
	$(TARGET_CC) $(TARGET_CFLAGS) -static -Wall -Wextra -Werror -o $(@D)/init $(@D)/init.c
	$(TARGET_CC) $(TARGET_CFLAGS) -static -Wall -Wextra -Werror -DSLOTS -o $(@D)/init-slots $(@D)/init.c
	$(TARGET_STRIP) $(@D)/init $(@D)/init-slots
endef

# initramfs: the development boot (recovery partition); initramfs-slots: the boot partition.
define INITRAMFS_INIT_INSTALL_IMAGES_CMDS
	$(INSTALL) -D -m 0755 $(@D)/init $(BINARIES_DIR)/initramfs/init
	$(INSTALL) -D -m 0755 $(@D)/init-slots $(BINARIES_DIR)/initramfs-slots/init
endef

$(eval $(generic-package))
