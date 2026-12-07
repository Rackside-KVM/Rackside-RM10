################################################################################
#
# pikvm-janus
#
################################################################################

# The commit and options of PiKVM's janus-gateway-pikvm 1.4.2 (pikvm/packages).
PIKVM_JANUS_VERSION = 53b4173b1e429c371db10dd9d40cad981812063c
PIKVM_JANUS_SITE = $(call github,meetecho,janus-gateway,$(PIKVM_JANUS_VERSION))
PIKVM_JANUS_LICENSE = GPL-3.0 with OpenSSL exception
PIKVM_JANUS_LICENSE_FILES = COPYING
PIKVM_JANUS_INSTALL_STAGING = YES
PIKVM_JANUS_AUTORECONF = YES
PIKVM_JANUS_DEPENDENCIES = host-pkgconf host-gengetopt jansson libnice libsrtp libglib2 \
	openssl libconfig libwebsockets

# WebRTC adapter, which PiKVM downloads unpinned (adapter-latest.js); here the 9.0.6 release.
PIKVM_JANUS_ADAPTER_VERSION = 9.0.6
PIKVM_JANUS_EXTRA_DOWNLOADS = \
	https://raw.githubusercontent.com/webrtcHacks/adapter/v$(PIKVM_JANUS_ADAPTER_VERSION)/release/adapter.js

PIKVM_JANUS_CONF_OPTS = \
	--disable-docs \
	--disable-data-channels \
	--disable-turn-rest-api \
	--disable-all-plugins \
	--disable-all-loggers \
	--disable-all-transports \
	--enable-websockets \
	--disable-sample-event-handler \
	--disable-websockets-event-handler \
	--disable-gelf-event-handler

ifeq ($(BR2_PACKAGE_SYSTEMD),y)
PIKVM_JANUS_DEPENDENCIES += systemd
PIKVM_JANUS_CONF_OPTS += --enable-systemd-sockets
else
PIKVM_JANUS_CONF_OPTS += --disable-systemd-sockets
endif

# PiKVM's patch (janus.js as an ES module) lives in patches/janus-gateway, under the upstream name.
define PIKVM_JANUS_APPLY_OUR_PATCHES
	$(APPLY_PATCHES) $(@D) $(BR2_EXTERNAL_RM10_PATH)/../patches/janus-gateway \*.patch
endef
PIKVM_JANUS_POST_PATCH_HOOKS += PIKVM_JANUS_APPLY_OUR_PATCHES

define PIKVM_JANUS_INSTALL_ADAPTER
	mkdir -p $(TARGET_DIR)/usr/lib/janus/loggers
	$(INSTALL) -D -m 0644 $(PIKVM_JANUS_DL_DIR)/adapter.js \
		$(TARGET_DIR)/usr/share/janus/javascript/adapter.js
	$(RM) -r $(TARGET_DIR)/usr/share/janus/demos $(TARGET_DIR)/etc/janus
endef
PIKVM_JANUS_POST_INSTALL_TARGET_HOOKS += PIKVM_JANUS_INSTALL_ADAPTER

$(eval $(autotools-package))
