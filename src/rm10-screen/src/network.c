/* Network: the cable and the Wi-Fi, each with its address, as the canvas board Network draws them. */
#include <ctype.h>
#include <stdio.h>
#include <string.h>

#include "ui.h"

static struct {
	lv_obj_t *host;
	struct card {
		lv_obj_t *caption, *value, *led;
	} cable, wifi;
	struct wifi_view v;
	int wifi_dbm;
	bool have_v;
} nw;

static void card(lv_obj_t *parent, struct card *c)
{
	lv_obj_t *box = ui_card(parent), *text;

	lv_obj_set_width(box, LV_PCT(100));
	lv_obj_set_style_radius(box, 10, 0);
	lv_obj_set_style_pad_hor(box, 12, 0);
	lv_obj_set_style_pad_ver(box, 7, 0);
	ui_row(box, 12);
	text = ui_box(box);
	lv_obj_set_flex_grow(text, 1);
	ui_column(text, 0);
	c->caption = ui_label(text, fonts.label, C_MUTED, 2, "");
	lv_obj_set_width(c->caption, LV_PCT(100));
	lv_label_set_long_mode(c->caption, LV_LABEL_LONG_MODE_DOTS);
	c->value = ui_label(text, fonts.mono18, C_INK, 0, "");
	/* The word that stands in for the address is smaller: the card keeps its height. */
	lv_obj_set_height(c->value, lv_font_get_line_height(fonts.mono18));
	c->led = ui_led(box, LED_OFF);
}

static void show(struct card *c, const char *caption, const char *ip, const char *missing)
{
	lv_label_set_text(c->caption, caption);
	lv_label_set_text(c->value, ip[0] ? ip : missing);
	lv_obj_set_style_text_font(c->value, ip[0] ? fonts.mono18 : fonts.body17, 0);
	lv_obj_set_style_text_color(c->value, lv_color_hex(ip[0] ? C_INK : C_MUTED), 0);
	ui_led_set(c->led, ip[0] ? LED_GREEN : LED_OFF);
}

/* The caption is in capitals, the network name too (ASCII letters; the rest as it is). */
static void upper(char *s)
{
	for (; *s; s++)
		if (*s >= 'a' && *s <= 'z')
			*s = (char)toupper((unsigned char)*s);
}

static void refresh(void)
{
	char buf[96];
	const struct wifi_view *v = &nw.v;

	if (!nw.host || !nw.have_v)
		return;
	snprintf(buf, sizeof(buf), "%s · %s", tx(T_CABLE), tx(v->cable_static ? T_STATIC : T_DHCP));
	show(&nw.cable, buf, v->cable_ip, tx(v->cable_carrier ? T_NET_NO_ADDRESS : T_NET_UNPLUGGED));
	/* The address alone leaves "Not connected" when the network went but the address stays a moment. */
	if (v->wifi_ssid[0] && nw.wifi_dbm)
		snprintf(buf, sizeof(buf), "WI-FI · %s · %d%%", v->wifi_ssid, signal_percent(nw.wifi_dbm));
	else if (v->wifi_ssid[0])
		snprintf(buf, sizeof(buf), "WI-FI · %s", v->wifi_ssid);
	else
		snprintf(buf, sizeof(buf), "WI-FI");
	upper(buf);
	show(&nw.wifi, buf, v->wifi_ssid[0] ? v->wifi_ip : "", tx(T_NOT_CONNECTED));
}

void network_build(void)
{
	lv_obj_t *scr, *content, *head, *cards;

	content = ui_back_screen(&scr, SCR_PANEL);
	ui_column(content, 8);

	head = ui_box(content);
	lv_obj_set_width(head, LV_PCT(100));
	ui_row(head, 10);
	lv_obj_set_flex_align(head, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	ui_label(head, fonts.title, C_INK, 0, tx(T_NETWORK));
	nw.host = ui_label(head, fonts.mono14, C_MUTED, 0, "");

	cards = ui_box(content);
	lv_obj_set_width(cards, LV_PCT(100));
	ui_column(cards, 6);
	card(cards, &nw.cable);
	card(cards, &nw.wifi);
	refresh();
	ui_register(SCR_NETWORK, scr);
}

void network_update(const struct state *st)
{
	/* The name to type in a browser on the LAN (mDNS). */
	if (st->host[0])
		lv_label_set_text_fmt(nw.host, "%s.local", st->host);
	else
		lv_label_set_text(nw.host, "");
	nw.wifi_dbm = st->wifi_dbm;
	refresh();
}

void network_wifi_update(const struct wifi_view *v)
{
	nw.v = *v;
	nw.have_v = true;
	refresh();
}
