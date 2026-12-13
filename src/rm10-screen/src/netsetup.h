/* Wi-Fi setup and the SSH and serial console switches through the extras API (its screen socket), on a thread of
 * its own. */
#pragma once

#include "logic.h"

void netsetup_start(void);
/* Asks for a scan; the result shows in the view when it arrives. */
void netsetup_scan(void);
/* Joins a network with a password ("" when open). */
void netsetup_connect(const char *ssid, const char *password);
/* Joins a network saved before. */
void netsetup_join_saved(int id, const char *ssid);
/* Starts or stops the setup by phone (the device's own Wi-Fi); the view's phone fields follow. */
void netsetup_phone(bool on);
/* Turns the serial console on USB on or off (the caller checks the PIN). */
void netsetup_serial(bool on);
/* Turns virtual media (the drives in the USB gadget) on or off (the caller checks the PIN). */
void netsetup_media(bool on);
/* Turns SSH on or off (the caller checks the PIN; the extras check it again and need a key for on). */
void netsetup_ssh(bool on);
/* Asks for the list of time zones; zones_seq in the view changes when it arrives. */
void netsetup_want_zones(void);
/* Copies up to max zones; returns how many. */
int netsetup_zones(struct tz_zone *out, int max);
/* Sets the time zone (a name from the list). */
void netsetup_timezone(const char *zone);
/* Software update (the extras' screen routes): check now; download, verify, install and restart
 * (unsigned_ok: the second hold on an image that is not signed); stop a download. */
void netsetup_update_check(void);
void netsetup_update_apply(bool unsigned_ok);
void netsetup_update_cancel(void);
/* Copies the latest view. */
void netsetup_get(struct wifi_view *out);
