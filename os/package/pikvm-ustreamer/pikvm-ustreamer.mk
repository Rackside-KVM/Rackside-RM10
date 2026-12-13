################################################################################
#
# pikvm-ustreamer
#
################################################################################

# master after v6.67, the commit patches/ustreamer is made against.
PIKVM_USTREAMER_VERSION = 922590b3bd40f5db9e60389f257a78c6ebaddfe8
PIKVM_USTREAMER_SITE = $(call github,pikvm,ustreamer,$(PIKVM_USTREAMER_VERSION))
PIKVM_USTREAMER_LICENSE = GPL-3.0+
PIKVM_USTREAMER_LICENSE_FILES = LICENSE
PIKVM_USTREAMER_DEPENDENCIES = jpeg libevent libbsd host-pkgconf

PIKVM_USTREAMER_MAKE_OPTS = \
	$(TARGET_CONFIGURE_OPTS) \
	PREFIX=/usr \
	WITH_PTHREAD_NP=1 \
	WITH_SETPROCTITLE=1 \
	WITH_PDEATHSIG=1

ifeq ($(BR2_PACKAGE_SYSTEMD),y)
PIKVM_USTREAMER_MAKE_OPTS += WITH_SYSTEMD=1
PIKVM_USTREAMER_DEPENDENCIES += systemd
endif

ifeq ($(BR2_PACKAGE_ROCKCHIP_MPP),y)
PIKVM_USTREAMER_MAKE_OPTS += MK_WITH_MPP=1
PIKVM_USTREAMER_DEPENDENCIES += rockchip-mpp
endif

# Our patches live in patches/ustreamer, under the upstream project name.
define PIKVM_USTREAMER_APPLY_OUR_PATCHES
	$(APPLY_PATCHES) $(@D) $(BR2_EXTERNAL_RM10_PATH)/../patches/ustreamer \*.patch
endef
PIKVM_USTREAMER_POST_PATCH_HOOKS += PIKVM_USTREAMER_APPLY_OUR_PATCHES

# The Janus plugin (WebRTC video and audio), in the folder kvmd-janus gives Janus.
ifeq ($(BR2_PACKAGE_PIKVM_JANUS),y)
PIKVM_USTREAMER_DEPENDENCIES += pikvm-janus jansson opus alsa-lib speexdsp
define PIKVM_USTREAMER_BUILD_JANUS
	$(TARGET_MAKE_ENV) $(MAKE) $(TARGET_CONFIGURE_OPTS) MK_WITH_PTHREAD_NP=1 -C $(@D)/janus
endef
define PIKVM_USTREAMER_INSTALL_JANUS
	$(INSTALL) -D -m 0755 $(@D)/janus/libjanus_ustreamer.so \
		$(TARGET_DIR)/usr/lib/ustreamer/janus/libjanus_ustreamer.so
endef
endif

# The Python module (memsink reader), used by kvmd-media for H.264 in the browser.
ifeq ($(BR2_PACKAGE_PYTHON3),y)
PIKVM_USTREAMER_DEPENDENCIES += python3 $(PKG_PYTHON_SETUPTOOLS_DEPENDENCIES)
define PIKVM_USTREAMER_BUILD_PYTHON
	cd $(@D)/python && $(PKG_PYTHON_SETUPTOOLS_ENV) \
		$(HOST_DIR)/bin/python3 $(PKG_PYTHON_SETUPTOOLS_BUILD_CMD)
endef
define PIKVM_USTREAMER_INSTALL_PYTHON
	cd $(@D)/python && $(PKG_PYTHON_SETUPTOOLS_ENV) \
		$(HOST_DIR)/bin/python3 $(PKG_PYTHON_SETUPTOOLS_INSTALL_TARGET_CMD)
endef
endif

define PIKVM_USTREAMER_BUILD_CMDS
	$(TARGET_MAKE_ENV) $(MAKE) $(PIKVM_USTREAMER_MAKE_OPTS) -C $(@D) apps
	$(PIKVM_USTREAMER_BUILD_PYTHON)
	$(PIKVM_USTREAMER_BUILD_JANUS)
endef

define PIKVM_USTREAMER_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 $(@D)/src/ustreamer.bin $(TARGET_DIR)/usr/bin/ustreamer
	$(INSTALL) -D -m 0755 $(@D)/src/ustreamer-dump.bin $(TARGET_DIR)/usr/bin/ustreamer-dump
	$(INSTALL) -D -m 0644 $(PIKVM_USTREAMER_PKGDIR)/rm10-preview.tmpfiles \
		$(TARGET_DIR)/usr/lib/tmpfiles.d/rm10-preview.conf
	$(PIKVM_USTREAMER_INSTALL_PYTHON)
	$(PIKVM_USTREAMER_INSTALL_JANUS)
endef

$(eval $(generic-package))
