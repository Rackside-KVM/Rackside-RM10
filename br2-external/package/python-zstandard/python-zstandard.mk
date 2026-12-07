################################################################################
#
# python-zstandard
#
################################################################################

PYTHON_ZSTANDARD_VERSION = 0.26.0
PYTHON_ZSTANDARD_SOURCE = zstandard-$(PYTHON_ZSTANDARD_VERSION).tar.gz
PYTHON_ZSTANDARD_SITE = https://files.pythonhosted.org/packages/a9/ba/74dc874b4da1f85dd007ab39aa8e3d740638c7f23b771241b91dc55fbff9
PYTHON_ZSTANDARD_SETUP_TYPE = setuptools
PYTHON_ZSTANDARD_LICENSE = BSD-3-Clause
PYTHON_ZSTANDARD_LICENSE_FILES = LICENSE
PYTHON_ZSTANDARD_DEPENDENCIES = host-python-packaging
# Only the C backend is built. Its build-system list also names cffi >= 2.1 (for the optional cffi
# backend), newer than Buildroot's; setup.py skips that backend when cffi is missing.
PYTHON_ZSTANDARD_BUILD_OPTS = --skip-dependency-check

$(eval $(python-package))
