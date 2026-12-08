################################################################################
#
# python-libpass
#
################################################################################

# The PyPI source archive of 1.9.6 holds only metadata, so the source comes from the git tag.
PYTHON_LIBPASS_VERSION = 1.9.6
PYTHON_LIBPASS_SITE = $(call github,notypecheck,passlib,$(PYTHON_LIBPASS_VERSION))
PYTHON_LIBPASS_SETUP_TYPE = hatch
PYTHON_LIBPASS_LICENSE = BSD-3-Clause
PYTHON_LIBPASS_LICENSE_FILES = LICENSE

$(eval $(python-package))
