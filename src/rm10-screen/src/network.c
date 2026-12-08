/* Network, as the canvas board Network draws it: the layout of No network (setup.c) with a back strip.
 * Online or not, the name to open in a browser, a line on how the device is connected, the cable and
 * Wi-Fi rows, and the Wi-Fi list and By phone buttons (Wi-Fi in amber while offline). */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "ui.h"

static struct {
	lv_obj_t *tag_led, *tag, *title, *text, *cable_led, *cable, *wifi_led, *wifi, *wifi_btn;
	struct wifi_view v;
	char host[64];
	int wifi_dbm;
	bool have_v;
} nw;

static void open_wifi(lv_event_t *e)
{
	(void)e;
	setup_open_wifi(SCR_NETWORK);
}

static void open_phone(lv_event_t *e)
{
	(void)e;
	phone_open(SCR_NETWORK);
}

/* The Wi-Fi button is primary (amber) only while there is no network, as on No network. */
static void wifi_button_style(bool primary)
{
	uint32_t ink = primary ? C_ON_AMBER : C_INK;

	lv_obj_set_style_bg_color(nw.wifi_btn, lv_color_hex(primary ? C_AMBER : C_CARD), 0);
	lv_obj_set_style_bg_color(nw.wifi_btn, lv_color_hex(primary ? 0xFFC35C : 0x22201E), LV_STATE_PRESSED);
	lv_obj_set_style_border_width(nw.wifi_btn, primary ? 0 : 1, 0);
	lv_obj_set_style_border_color(nw.wifi_btn, lv_color_hex(C_LINE), 0);
	/* net_button's children: the icon, then the label. */
	icon_set_color(lv_obj_get_child(nw.wifi_btn, 0), ink);
	lv_obj_set_style_text_color(lv_obj_get_child(nw.wifi_btn, 1), lv_color_hex(ink), 0);
}

static void refresh(void)
{
	const struct wifi_view *v = &nw.v;
	char buf[160], name[40], how[96];
	bool cable = v->cable_ip[0], wifi = v->wifi_ssid[0] && v->wifi_ip[0], online;

	if (!nw.title || !nw.have_v)
		return;
	online = cable || wifi;
	ui_led_set(nw.tag_led, online ? LED_GREEN : LED_RED);
	lv_label_set_text(nw.tag, tx(online ? T_ONLINE : T_OFFLINE));
	if (online && nw.host[0])
		lv_label_set_text_fmt(nw.title, "%s.local", nw.host);
	else
		lv_label_set_text(nw.title, online ? "" : tx(T_NO_NETWORK));

	if (wifi && nw.wifi_dbm)
		snprintf(how, sizeof(how), tx(T_NET_ON_WIFI_SIG), v->wifi_ssid, signal_percent(nw.wifi_dbm));
	else if (wifi)
		snprintf(how, sizeof(how), tx(T_NET_ON_WIFI), v->wifi_ssid);
	else
		snprintf(how, sizeof(how), "%s", tx(T_NET_ON_CABLE));
	if (online)
		snprintf(buf, sizeof(buf), "%s %s", how, tx(T_NET_OPEN));
	else
		snprintf(buf, sizeof(buf), "%s", tx(T_OFFLINE_HINT));
	lv_label_set_text(nw.text, buf);

	ui_led_set(nw.cable_led, cable ? LED_GREEN : (v->cable_carrier ? LED_AMBER : LED_OFF));
	lv_label_set_text(nw.cable, cable ? v->cable_ip : tx(v->cable_carrier ? T_PLUGGED : T_UNPLUGGED));
	if (wifi) {
		ui_led_set(nw.wifi_led, LED_GREEN);
		lv_label_set_text(nw.wifi, v->wifi_ip);
	} else if (v->first_saved[0]) {
		upper_copy(name, sizeof(name), v->first_saved);
		snprintf(buf, sizeof(buf), tx(T_NOT_FOUND), name);
		ui_led_set(nw.wifi_led, LED_AMBER);
		lv_label_set_text(nw.wifi, buf);
	} else {
		ui_led_set(nw.wifi_led, LED_OFF);
		lv_label_set_text(nw.wifi, tx(T_NOT_SET_UP));
	}
	wifi_button_style(!online);
}

static lv_obj_t *row(lv_obj_t *grid, int r, const char *key, lv_obj_t **led, lv_obj_t **value)
{
	lv_obj_t *v;

	lv_obj_set_grid_cell(ui_label(grid, fonts.label, C_DIM, 2, key), LV_GRID_ALIGN_START, 0, 1,
			     LV_GRID_ALIGN_CENTER, r, 1);
	v = ui_box(grid);
	lv_obj_set_grid_cell(v, LV_GRID_ALIGN_STRETCH, 1, 1, LV_GRID_ALIGN_CENTER, r, 1);
	ui_row(v, 7);
	lv_obj_set_flex_align(v, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	*led = ui_led(v, LED_OFF);
	*value = ui_label(v, fonts.mono14, C_SOFT, 0, "");
	lv_obj_set_flex_grow(*value, 1);
	lv_label_set_long_mode(*value, LV_LABEL_LONG_MODE_DOTS);
	return v;
}

void network_build(void)
{
	static int32_t cols[] = { LV_GRID_CONTENT, LV_GRID_FR(1), LV_GRID_TEMPLATE_LAST };
	static int32_t rows[] = { LV_GRID_CONTENT, LV_GRID_CONTENT, LV_GRID_TEMPLATE_LAST };
	lv_obj_t *scr, *content, *left, *grid, *right, *b;

	content = ui_back_screen(&scr, SCR_PANEL);
	lv_obj_set_style_pad_top(content, 10, 0);
	lv_obj_set_style_pad_bottom(content, 12, 0);
	lv_obj_set_style_pad_left(content, 14, 0);
	lv_obj_set_style_pad_right(content, 12, 0);
	ui_row(content, 12);
	lv_obj_set_flex_align(content, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);

	left = ui_box(content);
	lv_obj_set_height(left, LV_PCT(100));
	lv_obj_set_flex_grow(left, 1);
	ui_column(left, 6);
	net_tag_row(left, LED_GREEN, "", &nw.tag_led);
	nw.tag = lv_obj_get_child(lv_obj_get_parent(nw.tag_led), 1);
	nw.title = ui_label(left, fonts.title, C_INK, 0, "");
	lv_obj_set_width(nw.title, LV_PCT(100));
	lv_label_set_long_mode(nw.title, LV_LABEL_LONG_MODE_DOTS);
	nw.text = net_paragraph(left, "");
	lv_obj_set_flex_grow(ui_box(left), 1);
	grid = ui_box(left);
	lv_obj_set_width(grid, LV_PCT(100));
	lv_obj_set_style_pad_row(grid, 4, 0);
	lv_obj_set_style_pad_column(grid, 10, 0);
	lv_obj_set_grid_dsc_array(grid, cols, rows);
	lv_obj_set_layout(grid, LV_LAYOUT_GRID);
	row(grid, 0, tx(T_CABLE), &nw.cable_led, &nw.cable);
	row(grid, 1, "WI-FI", &nw.wifi_led, &nw.wifi);

	right = ui_box(content);
	lv_obj_set_size(right, 118, LV_PCT(100));
	ui_column(right, 6);
	/* A plain hyphen: the buttons' font (Space Grotesk) has no U+2011, which T_WIFI uses. */
	nw.wifi_btn = b = net_button(right, false, ICON_WIFI, 24, "Wi-Fi");
	lv_obj_set_width(b, LV_PCT(100));
	lv_obj_set_flex_grow(b, 1);
	lv_obj_add_event_cb(b, open_wifi, LV_EVENT_CLICKED, NULL);
	b = net_button(right, false, ICON_PHONE, 22, tx(T_BY_PHONE));
	lv_obj_set_width(b, LV_PCT(100));
	lv_obj_set_flex_grow(b, 1);
	lv_obj_add_event_cb(b, open_phone, LV_EVENT_CLICKED, NULL);

	refresh();
	ui_register(SCR_NETWORK, scr);
}

void network_update(const struct state *st)
{
	snprintf(nw.host, sizeof(nw.host), "%s", st->host);
	nw.wifi_dbm = st->wifi_dbm;
	refresh();
}

void network_wifi_update(const struct wifi_view *v)
{
	nw.v = *v;
	nw.have_v = true;
	refresh();
}
