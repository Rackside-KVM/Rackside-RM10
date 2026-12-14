#include "ui.h"

#include <stdio.h>
#include <stdlib.h>

#include "icons.h"

struct fonts fonts;
void (*ui_restart_cb)(void);

static void *read_file(const char *dir, const char *name, size_t *size)
{
	char path[512];
	FILE *f;
	long len;
	void *data;

	snprintf(path, sizeof(path), "%s/%s", dir, name);
	f = fopen(path, "rb");
	if (!f) {
		fprintf(stderr, "font %s: missing\n", path);
		return NULL;
	}
	fseek(f, 0, SEEK_END);
	len = ftell(f);
	fseek(f, 0, SEEK_SET);
	data = len > 0 ? malloc((size_t)len) : NULL;
	if (data && fread(data, 1, (size_t)len, f) != (size_t)len) {
		free(data);
		data = NULL;
	}
	fclose(f);
	*size = (size_t)len;
	return data;
}

/* The font files stay in memory for the life of the app: Tiny TTF draws from them. */
static lv_font_t *font(const char *dir, const char *name, int px)
{
	static struct {
		const char *name;
		void *data;
		size_t size;
	} files[8];
	size_t i;

	for (i = 0; i < sizeof(files) / sizeof(files[0]) && files[i].name; i++)
		if (files[i].name == name)
			break;
	if (i == sizeof(files) / sizeof(files[0]))
		return NULL;
	if (!files[i].name) {
		files[i].data = read_file(dir, name, &files[i].size);
		if (!files[i].data)
			return NULL;
		files[i].name = name;
	}
	return lv_tiny_ttf_create_data(files[i].data, files[i].size, px);
}

static const char GROTESK[] = "space-grotesk/SpaceGrotesk-Bold.ttf";
static const char MONO[] = "jetbrains-mono/JetBrainsMono-Medium.ttf";
static const char MONO_BOLD[] = "jetbrains-mono/JetBrainsMono-SemiBold.ttf";
static const char INTER[] = "inter/Inter-Regular.ttf";
static const char INTER_MEDIUM[] = "inter/Inter-Medium.ttf";
static const char INTER_BOLD[] = "inter/Inter-SemiBold.ttf";

bool ui_load_fonts(const char *dir)
{
	fonts.clock = font(dir, GROTESK, 80);
	fonts.title = font(dir, GROTESK, 22);
	fonts.label = font(dir, MONO_BOLD, 13);
	fonts.small = font(dir, MONO_BOLD, 12);
	fonts.mono13 = font(dir, MONO, 13);
	fonts.body13 = font(dir, INTER, 13);
	fonts.mono14 = font(dir, MONO, 14);
	fonts.mono16 = font(dir, MONO, 16);
	fonts.body14 = font(dir, INTER, 14);
	fonts.body15 = font(dir, INTER, 15);
	fonts.body16 = font(dir, INTER_MEDIUM, 16);
	fonts.body17 = font(dir, INTER_MEDIUM, 17);
	fonts.button = font(dir, INTER_BOLD, 16);
	fonts.action = font(dir, GROTESK, 17);
	fonts.key = font(dir, MONO, 19);
	fonts.mono20 = font(dir, MONO_BOLD, 20);
	fonts.big = font(dir, GROTESK, 42);
	fonts.tiny = font(dir, MONO_BOLD, 11);
	fonts.mono12 = font(dir, MONO, 12);
	fonts.body18 = font(dir, INTER_MEDIUM, 18);
	fonts.mono18 = font(dir, MONO, 18);
	fonts.pin = font(dir, GROTESK, 26);
	fonts.mono14_bold = font(dir, MONO_BOLD, 14);
	fonts.pin_title = font(dir, GROTESK, 19);
	fonts.code = font(dir, MONO_BOLD, 44);
	fonts.grotesk16 = font(dir, GROTESK, 16);
	fonts.mono15 = font(dir, MONO, 15);
	fonts.mono16_bold = font(dir, MONO_BOLD, 16);
	fonts.mono18_bold = font(dir, MONO_BOLD, 18);
	return fonts.clock && fonts.title && fonts.label && fonts.small && fonts.mono13 && fonts.mono14 &&
	       fonts.mono16 && fonts.body13 && fonts.body14 && fonts.body15 && fonts.body16 && fonts.body17 && fonts.button && fonts.action && fonts.key &&
	       fonts.mono20 && fonts.big && fonts.tiny && fonts.mono12 && fonts.body18 && fonts.mono18 && fonts.pin && fonts.pin_title && fonts.mono14_bold &&
	       fonts.code && fonts.mono15 && fonts.mono16_bold && fonts.mono18_bold && fonts.grotesk16;
}

lv_obj_t *ui_screen(void)
{
	lv_obj_t *scr = lv_obj_create(NULL);

	lv_obj_remove_style_all(scr);
	lv_obj_set_size(scr, SCREEN_W, SCREEN_H);
	lv_obj_set_style_bg_color(scr, lv_color_hex(C_GROUND), 0);
	lv_obj_set_style_bg_opa(scr, LV_OPA_COVER, 0);
	lv_obj_set_scrollable(scr, false);
	return scr;
}

lv_obj_t *ui_box(lv_obj_t *parent)
{
	lv_obj_t *obj = lv_obj_create(parent);

	lv_obj_remove_style_all(obj);
	lv_obj_set_scrollable(obj, false);
	lv_obj_set_clickable(obj, false);
	lv_obj_set_size(obj, LV_SIZE_CONTENT, LV_SIZE_CONTENT);
	return obj;
}

lv_obj_t *ui_label(lv_obj_t *parent, const lv_font_t *font, uint32_t color, int letter_space, const char *text)
{
	lv_obj_t *label = lv_label_create(parent);

	lv_obj_set_style_text_font(label, font, 0);
	lv_obj_set_style_text_color(label, lv_color_hex(color), 0);
	lv_obj_set_style_text_letter_space(label, letter_space, 0);
	lv_label_set_text(label, text);
	return label;
}

lv_obj_t *ui_tape(lv_obj_t *parent, const lv_font_t *font, const char *text)
{
	lv_obj_t *tape = ui_label(parent, font, C_GROUND, 2, text);

	lv_obj_set_style_bg_color(tape, lv_color_hex(C_INK), 0);
	lv_obj_set_style_bg_opa(tape, LV_OPA_COVER, 0);
	lv_obj_set_style_radius(tape, 2, 0);
	lv_obj_set_style_pad_hor(tape, 7, 0);
	lv_obj_set_style_pad_ver(tape, 2, 0);
	return tape;
}

static const uint32_t led_colors[] = { C_OFF, C_GREEN, C_AMBER, C_RED };

void ui_led_set(lv_obj_t *led, enum led state)
{
	uint32_t c = led_colors[state];

	lv_obj_set_style_bg_color(led, lv_color_hex(c), 0);
	lv_obj_set_style_shadow_color(led, lv_color_hex(c), 0);
	/* A lit LED glows: box-shadow 0 0 6px at 75 % in the design. */
	lv_obj_set_style_shadow_width(led, state == LED_OFF ? 0 : 10, 0);
	lv_obj_set_style_shadow_opa(led, state == LED_OFF ? LV_OPA_TRANSP : (lv_opa_t)190, 0);
}

lv_obj_t *ui_led(lv_obj_t *parent, enum led state)
{
	lv_obj_t *led = ui_box(parent);

	lv_obj_set_size(led, 8, 8);
	lv_obj_set_style_radius(led, LV_RADIUS_CIRCLE, 0);
	lv_obj_set_style_bg_opa(led, LV_OPA_COVER, 0);
	ui_led_set(led, state);
	return led;
}

static void spin_turn(void *obj, int32_t angle)
{
	lv_arc_set_rotation(obj, angle);
}

/* The boards' .spin: a quarter arc of fixed length turning at a constant speed, once a second. LVGL's own
 * spinner stretches and shrinks the arc as it turns, which on the panel read as a glitch. */
lv_obj_t *ui_spinner(lv_obj_t *parent, int32_t size, int32_t width)
{
	lv_obj_t *s = lv_arc_create(parent);
	lv_anim_t a;

	lv_obj_set_size(s, size, size);
	lv_obj_set_clickable(s, false);
	lv_arc_set_bg_angles(s, 0, 360);
	lv_arc_set_angles(s, 0, 90);
	lv_obj_set_style_arc_width(s, width, LV_PART_MAIN);
	lv_obj_set_style_arc_color(s, lv_color_hex(C_LINE), LV_PART_MAIN);
	lv_obj_set_style_arc_width(s, width, LV_PART_INDICATOR);
	lv_obj_set_style_arc_color(s, lv_color_hex(C_AMBER), LV_PART_INDICATOR);
	lv_obj_set_style_arc_rounded(s, false, LV_PART_INDICATOR);
	/* A bare arc draws a background and a knob; the spinner shows neither. */
	lv_obj_set_style_bg_opa(s, LV_OPA_TRANSP, LV_PART_MAIN);
	lv_obj_set_style_border_width(s, 0, LV_PART_MAIN);
	lv_obj_set_style_opa(s, LV_OPA_TRANSP, LV_PART_KNOB);

	lv_anim_init(&a);
	lv_anim_set_var(&a, s);
	lv_anim_set_exec_cb(&a, spin_turn);
	lv_anim_set_values(&a, 270, 270 + 360);
	lv_anim_set_duration(&a, 1000);
	lv_anim_set_repeat_count(&a, LV_ANIM_REPEAT_INFINITE);
	lv_anim_set_path_cb(&a, lv_anim_path_linear);
	lv_anim_start(&a);
	return s;
}

lv_obj_t *ui_card(lv_obj_t *parent)
{
	lv_obj_t *card = ui_box(parent);

	lv_obj_set_style_bg_color(card, lv_color_hex(C_CARD), 0);
	lv_obj_set_style_bg_opa(card, LV_OPA_COVER, 0);
	lv_obj_set_style_border_color(card, lv_color_hex(C_EDGE), 0);
	lv_obj_set_style_border_width(card, 1, 0);
	lv_obj_set_style_radius(card, 10, 0);
	return card;
}

lv_obj_t *ui_screw(lv_obj_t *parent, int size)
{
	lv_obj_t *s = ui_box(parent);

	lv_obj_set_size(s, size, size);
	lv_obj_set_style_radius(s, LV_RADIUS_CIRCLE, 0);
	lv_obj_set_style_bg_color(s, lv_color_hex(C_EDGE), 0);
	lv_obj_set_style_bg_opa(s, LV_OPA_COVER, 0);
	lv_obj_set_style_border_color(s, lv_color_hex(C_SCREW), 0);
	lv_obj_set_style_border_width(s, 1, 0);
	return s;
}

lv_obj_t *ui_ear(lv_obj_t *parent, lv_border_side_t edge)
{
	lv_obj_t *ear = ui_box(parent);

	lv_obj_set_size(ear, 14, SCREEN_H);
	lv_obj_set_style_bg_color(ear, lv_color_hex(C_RACK), 0);
	lv_obj_set_style_bg_opa(ear, LV_OPA_COVER, 0);
	lv_obj_set_style_border_color(ear, lv_color_hex(C_LINE), 0);
	lv_obj_set_style_border_width(ear, 1, 0);
	lv_obj_set_style_border_side(ear, edge, 0);
	lv_obj_set_style_pad_ver(ear, 10, 0);
	ui_column(ear, 0);
	lv_obj_set_flex_align(ear, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	ui_screw(ear, 7);
	ui_screw(ear, 7);
	return ear;
}

void ui_row(lv_obj_t *obj, int gap)
{
	lv_obj_set_flex_flow(obj, LV_FLEX_FLOW_ROW);
	lv_obj_set_flex_align(obj, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	lv_obj_set_style_pad_column(obj, gap, 0);
}

void ui_column(lv_obj_t *obj, int gap)
{
	lv_obj_set_flex_flow(obj, LV_FLEX_FLOW_COLUMN);
	lv_obj_set_style_pad_row(obj, gap, 0);
}

static lv_obj_t *screens[SCR_COUNT];
static enum screen_id current = SCR_COUNT;

static void go(lv_event_t *e)
{
	ui_show((enum screen_id)(intptr_t)lv_event_get_user_data(e));
}

void ui_go_on_click(lv_obj_t *obj, enum screen_id to)
{
	lv_obj_set_clickable(obj, true);
	lv_obj_add_event_cb(obj, go, LV_EVENT_CLICKED, (void *)(intptr_t)to);
}

/* Pressed look of the design's links: a:active { filter: brightness(1.25) } on a card. */
void ui_pressable(lv_obj_t *obj)
{
	lv_obj_set_style_bg_color(obj, lv_color_hex(0x22201E), LV_STATE_PRESSED);
}

lv_obj_t *ui_back_screen(lv_obj_t **screen, enum screen_id back_to)
{
	lv_obj_t *scr = ui_screen(), *back, *content;

	ui_row(scr, 0);
	lv_obj_set_flex_align(scr, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);

	back = ui_box(scr);
	lv_obj_set_size(back, 60, SCREEN_H);
	lv_obj_set_style_bg_color(back, lv_color_hex(C_CARD), 0);
	lv_obj_set_style_bg_opa(back, LV_OPA_COVER, 0);
	lv_obj_set_style_border_color(back, lv_color_hex(C_EDGE), 0);
	lv_obj_set_style_border_width(back, 1, 0);
	lv_obj_set_style_border_side(back, LV_BORDER_SIDE_RIGHT, 0);
	ui_pressable(back);
	icon_create(back, ICON_BACK, 26, C_INK, 2.2f);
	lv_obj_set_layout(back, LV_LAYOUT_FLEX);
	lv_obj_set_flex_align(back, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	if (back_to != SCR_COUNT)
		ui_go_on_click(back, back_to);
	else
		lv_obj_set_clickable(back, true);

	content = ui_box(scr);
	lv_obj_set_height(content, SCREEN_H);
	lv_obj_set_flex_grow(content, 1);
	lv_obj_set_style_pad_ver(content, 10, 0);
	lv_obj_set_style_pad_hor(content, 14, 0);
	ui_column(content, 8);

	*screen = scr;
	return content;
}

void ui_register(enum screen_id id, lv_obj_t *scr)
{
	screens[id] = scr;
}

void ui_forget_screens(void)
{
	lv_obj_t *blank = ui_screen();
	int i;

	/* LVGL will not delete the screen on display: show a blank one meanwhile. */
	lv_screen_load(blank);
	for (i = 0; i < SCR_COUNT; i++) {
		if (screens[i])
			lv_obj_delete(screens[i]);
		screens[i] = NULL;
	}
	current = SCR_COUNT;
	lv_obj_delete_delayed(blank, 0);
}

static bool locked;

void ui_lock(bool on)
{
	locked = on;
}

bool ui_locked(void)
{
	return locked;
}

void ui_show(enum screen_id id)
{
	/* Locked: only the PIN pad, and the screens that show before anyone could unlock. Forgot PIN and the button
	 * recovery show no secret and are for the person who cannot unlock, so they show too. */
	if (locked && id < SCR_COUNT && id != SCR_LOCK && id != SCR_ERROR && id != SCR_BOOTING && id != SCR_RESET &&
	    id != SCR_FORGOT_PIN && id != SCR_BUTTON_RECOVERY)
		id = SCR_LOCK;
	if (id >= SCR_COUNT || !screens[id] || id == current)
		return;
	current = id;
	lv_screen_load(screens[id]);
}

enum screen_id ui_current(void)
{
	return current;
}
