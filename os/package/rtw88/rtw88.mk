################################################################################
#
# rtw88
#
################################################################################

RTW88_VERSION = f1dd7c3a5b87478ab23c3dbb1f8f0d6b82f3f71c
RTW88_SITE = $(call github,lwfinger,rtw88,$(RTW88_VERSION))
# The source has no licence file: each file carries an SPDX line.
RTW88_LICENSE = GPL-2.0 or BSD-3-Clause
# Patches: patches/rtw88 in this repository, through BR2_GLOBAL_PATCH_DIR.

$(eval $(kernel-module))
$(eval $(generic-package))
