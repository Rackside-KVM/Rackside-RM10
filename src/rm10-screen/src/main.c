/* Front screen app: shows the device's state on the panel and takes touches. */
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

#include "netsetup.h"
#include "panel.h"
#include "preview.h"
#include "settings.h"
#include "sources.h"
#include "ui.h"

#ifndef FONT_DIR
#define FONT_DIR "/usr/share/fonts"
#endif

#define SETTINGS "/userdata/system/screen/settings"
#define BRIGHTNESS 80          /* percent */
#define SLEEP_AFTER_MS 60000   /* backlight off after a minute without touches */
#define HOME_AFTER_MS 30000    /* back to the clock after half a minute */
#define OFFLINE_AFTER_MS 30000 /* No network, when the boot gets no address this long */

static struct state st;
static bool booted, asleep;
static uint32_t started;

static uint32_t now_ms(void)
{
	struct timespec ts;

	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (uint32_t)(ts.tv_sec * 1000 + ts.tv_nsec / 1000000);
}

static void restart(void)
{
	/* Only this command is allowed to the app's user (sudoers). */
	if (system("sudo -n /usr/bin/systemctl reboot") != 0)
		fprintf(stderr, "restart failed\n");
}

static void fast(lv_timer_t *timer)
{
	struct wifi_view v;

	sources_poll_fast(&st);
	ui_update(&st);
	netsetup_get(&v);
	ui_wifi_update(&v);
	/* Online again (a cable, a network that came back): leave No network. */
	if (st.address[0] && ui_current() == SCR_OFFLINE)
		ui_show(SCR_MAIN);
}

/* The settings file may change from outside (the web page, a shell): follow it. */
static void apply_settings(void)
{
	struct settings set;

	if (!settings_changed(SETTINGS))
		return;
	settings_load(SETTINGS, &set);
	if (set.lang != i18n_get()) {
		i18n_set(set.lang);
		if (ui_current() != SCR_COUNT)
			ui_rebuild();
	}
}

static void slow(lv_timer_t *timer)
{
	apply_settings();
	sources_poll_slow(&st);
	ui_update(&st);
	if (!booted && st.address[0] && st.video_ready && st.web_ready) {
		booted = true;
		if (ui_current() == SCR_BOOTING)
			ui_show(SCR_MAIN);
	}
	if (!booted && !st.address[0] && now_ms() - started > OFFLINE_AFTER_MS) {
		booted = true;
		if (ui_current() == SCR_BOOTING)
			ui_show(SCR_OFFLINE);
	}
}

static void idle(lv_timer_t *timer)
{
	uint32_t idle_ms = panel_idle_ms();
	enum screen_id home, cur;

	if (panel_woke()) {
		asleep = false;
		panel_backlight(BRIGHTNESS);
	}
	if (!booted)
		return;
	home = ui_home();
	cur = ui_current();
	/* Setup screens stay while a join runs or its result shows. */
	if (idle_ms > HOME_AFTER_MS && cur != home && cur != SCR_ERROR && cur != SCR_JOINING)
		ui_show(home);
	if (!asleep && idle_ms > SLEEP_AFTER_MS) {
		asleep = true;
		panel_set_asleep(true);
		panel_backlight(0);
	}
}

int main(void)
{
	lv_init();
	lv_tick_set_cb(now_ms);
	if (!panel_display("/dev/fb0"))
		return 1;
	panel_touch();
	if (!ui_load_fonts(FONT_DIR))
		return 1;
	ui_restart_cb = restart;
	ui_wifi_ops.scan = netsetup_scan;
	ui_wifi_ops.connect = netsetup_connect;
	ui_wifi_ops.join_saved = netsetup_join_saved;
	started = now_ms();
	netsetup_start();
	ui_preview_ops.want = preview_want;
	ui_preview_ops.take = preview_take;
	preview_init();

	apply_settings();
	sources_init(&st);
	sources_poll_fast(&st);
	ui_init(SCR_BOOTING);
	slow(NULL);
	panel_backlight(BRIGHTNESS);

	lv_timer_create(fast, 1000, NULL);
	lv_timer_create(slow, 3000, NULL);
	lv_timer_create(idle, 200, NULL);
	for (;;) {
		uint32_t wait;

		hdmi_tick();
		wait = lv_timer_handler();

		usleep((wait > 20 ? 20 : wait) * 1000);
	}
}
