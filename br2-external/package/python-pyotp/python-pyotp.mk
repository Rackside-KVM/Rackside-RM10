################################################################################
#
# python-pyotp
#
################################################################################

PYTHON_PYOTP_VERSION = 2.12.4
PYTHON_PYOTP_SOURCE = pyotp-$(PYTHON_PYOTP_VERSION).tar.gz
PYTHON_PYOTP_SITE = https://files.pythonhosted.org/packages/8e/f9/6d951d8cd3545049a32cef991ab09a09e4e91126f2650627afc6cf45887a
PYTHON_PYOTP_SETUP_TYPE = hatch
PYTHON_PYOTP_LICENSE = MIT
PYTHON_PYOTP_LICENSE_FILES = LICENSE
PYTHON_PYOTP_DEPENDENCIES = host-python-hatch-vcs
PYTHON_PYOTP_ENV = SETUPTOOLS_SCM_PRETEND_VERSION=$(PYTHON_PYOTP_VERSION)

$(eval $(python-package))
