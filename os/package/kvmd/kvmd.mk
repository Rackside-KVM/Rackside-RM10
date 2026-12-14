################################################################################
#
# kvmd
#
################################################################################

# 4.242 (2026-12-06), the version patches/kvmd is made against.
KVMD_VERSION = 8cde212d5dc7692154f24fa20d856ad186fbc44f
KVMD_SITE = $(call github,pikvm,kvmd,$(KVMD_VERSION))
KVMD_SETUP_TYPE = setuptools
KVMD_LICENSE = GPL-3.0+
KVMD_LICENSE_FILES = LICENSE

# Users and groups of configs/os/sysusers.conf, made at build time (the image has no systemd-sysusers).
# kvmd-media-read is ours: the group of the video memory sinks and of the capture chip's subdevice, for kvmd
# and the services that read the video. The web server (kvmd-nginx) is in kvmd, for the sockets, but not in it.
# Its gid is fixed: mkusers makes the groups with a fixed gid first and the others (-1) in table order from
# the lowest free one, so a group line without it would shift the gid of every group after it, and the files
# owned by those groups (the TLS key in /userdata) would belong to another group.
define KVMD_USERS
	- - kvmd-selfauth -1 - - - - -
	- - kvmd-media-read 990 - - - - -
	kvmd -1 kvmd -1 * - - video,gpio,pwm,uucp,spi,systemd-journal,kvmd-media,kvmd-pst,kvmd-nbd,kvmd-media-read PiKVM - The main daemon
	kvmd-media -1 kvmd-media -1 * - - kvmd,kvmd-media-read PiKVM - The media proxy
	kvmd-pst -1 kvmd-pst -1 * - - kvmd PiKVM - Persistent storage
	kvmd-nbd -1 kvmd-nbd -1 * - - kvmd PiKVM - NBD server
	kvmd-ipmi -1 kvmd-ipmi -1 * - - kvmd,kvmd-selfauth PiKVM - IPMI to KVMD proxy
	kvmd-vnc -1 kvmd-vnc -1 * - - kvmd,kvmd-selfauth,kvmd-certbot,kvmd-media-read PiKVM - VNC to KVMD/Streamer proxy
	kvmd-localhid -1 kvmd-localhid -1 * - - input,kvmd,kvmd-selfauth PiKVM - Local HID to KVMD proxy
	kvmd-nginx -1 kvmd-nginx -1 * - - kvmd,kvmd-media,kvmd-janus,kvmd-certbot PiKVM - HTTP entrypoint
	kvmd-janus -1 kvmd-janus -1 * - - kvmd,audio,kvmd-media-read PiKVM - Janus WebRTC Gateway
	kvmd-certbot -1 kvmd-certbot -1 * - - kvmd-pst PiKVM - Certbot-Renew for KVMD-Nginx
	kvmd-oled -1 kvmd-oled -1 * - - kvmd,kvmd-selfauth,i2c PiKVM - OLED display
endef

# Same layout as the PiKVM package (PKGBUILD, package_kvmd), without the Raspberry Pi parts.
define KVMD_INSTALL_FILES
	$(INSTALL) -D -m 0755 -t $(TARGET_DIR)/usr/bin $(@D)/scripts/kvmd-gencert
	mkdir -p $(TARGET_DIR)/usr/lib/systemd/system
	cp -rd $(@D)/configs/os/services/. $(TARGET_DIR)/usr/lib/systemd/system/
	$(INSTALL) -D -m 0644 $(@D)/configs/os/sysusers.conf $(TARGET_DIR)/usr/lib/sysusers.d/kvmd.conf
	$(INSTALL) -D -m 0644 $(@D)/configs/os/tmpfiles.conf $(TARGET_DIR)/usr/lib/tmpfiles.d/kvmd.conf
	$(INSTALL) -D -m 0644 $(@D)/configs/os/sysctl.conf $(TARGET_DIR)/usr/lib/sysctl.d/99-kvmd.conf
	rm -rf $(TARGET_DIR)/usr/share/kvmd
	mkdir -p $(TARGET_DIR)/usr/share/kvmd
	cp -r $(@D)/web $(@D)/extras $(TARGET_DIR)/usr/share/kvmd/
	cp -r $(@D)/contrib/keymaps $(TARGET_DIR)/usr/share/kvmd/
	find $(TARGET_DIR)/usr/share/kvmd/web -name '*.pug' -delete
	mkdir -p $(TARGET_DIR)/usr/share/kvmd/configs.default
	cp -r $(@D)/configs/. $(TARGET_DIR)/usr/share/kvmd/configs.default/
	find $(TARGET_DIR)/usr/share/kvmd -name .gitignore -delete
	mkdir -p $(TARGET_DIR)/etc/kvmd/nginx $(TARGET_DIR)/etc/kvmd/janus
	$(INSTALL) -m 0644 -t $(TARGET_DIR)/etc/kvmd/nginx $(@D)/configs/nginx/*.conf*
	$(INSTALL) -m 0644 -t $(TARGET_DIR)/etc/kvmd/janus $(@D)/configs/janus/*.jcfg
	$(INSTALL) -m 0644 -t $(TARGET_DIR)/etc/kvmd $(@D)/configs/kvmd/*.yaml $(@D)/configs/kvmd/web.css
	mkdir -p $(TARGET_DIR)/etc/kvmd/override.d
endef
KVMD_POST_INSTALL_TARGET_HOOKS += KVMD_INSTALL_FILES

$(eval $(python-package))
