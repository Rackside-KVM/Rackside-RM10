/* The screens' text, in English and Portuguese (Brazil). */
#pragma once

#include "logic.h"

enum text {
	/* Main */
	T_TEMP, T_UP, T_LAN, T_NET, T_NONE, T_NO_ADDRESS, T_TAP_SETUP, T_CLOCK_NOT_SET,
	/* Panel */
	T_CLOCK, T_NETWORK, T_WIFI, T_HDMI_INPUT, T_SERIAL, T_DISPLAY, T_DEVICE, T_LOCK,
	/* Device */
	T_SYSTEM, T_BUILD, T_SERIAL_NUMBER, T_UP_FOR, T_WEB, T_NO_NETWORK_LOWER,
	/* Booting */
	T_STEP_SYSTEM, T_STEP_NETWORK, T_STEP_VIDEO, T_STEP_WEB,
	T_MSG_SYSTEM, T_MSG_NETWORK, T_MSG_VIDEO, T_MSG_WEB, T_READY,
	/* Error */
	T_HOLD_RESTART, T_RESTARTING, T_HOLD_HINT, T_ERR_CAPTURE_TITLE, T_ERR_CAPTURE_TEXT,
	T_COUNT
};

void i18n_set(enum lang lang);
enum lang i18n_get(void);
/* The text in the language set. */
const char *tx(enum text id);
