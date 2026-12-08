/* Credits and third-party notices: the main packages of the image, as the canvas board Credits draws them. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "ui.h"

#define CREDITS_MAX 400

const char *ui_credits_path = "/usr/share/rm10-screen/credits.tsv";

static struct {
	lv_obj_t *count, *web;
} cr;

static lv_obj_t *row(lv_obj_t *list, const struct credit *c)
{
	lv_obj_t *r = ui_box(list), *left, *l, *chip;

	lv_obj_set_size(r, LV_PCT(100), 34);
	lv_obj_set_style_border_color(r, lv_color_hex(C_EDGE), 0);
	lv_obj_set_style_border_width(r, 1, 0);
	lv_obj_set_style_border_side(r, LV_BORDER_SIDE_TOP, 0);
	ui_row(r, 10);

	left = ui_box(r);
	lv_obj_set_flex_grow(left, 1);
	ui_row(left, 8);
	lv_obj_set_flex_align(left, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_END, LV_FLEX_ALIGN_END);
	ui_label(left, fonts.body16, C_INK, 0, c->name);
	l = ui_label(left, fonts.mono13, C_DIM, 0, c->version);
	lv_obj_set_flex_grow(l, 1);
	lv_label_set_long_mode(l, LV_LABEL_LONG_MODE_DOTS);
	lv_obj_set_style_pad_bottom(l, 1, 0);

	chip = ui_box(r);
	lv_obj_set_style_border_color(chip, lv_color_hex(C_RACK_EDGE), 0);
	lv_obj_set_style_border_width(chip, 1, 0);
	lv_obj_set_style_radius(chip, 2, 0);
	lv_obj_set_style_pad_hor(chip, 6, 0);
	lv_obj_set_style_pad_ver(chip, 1, 0);
	l = ui_label(chip, fonts.small, C_SOFT, 0, c->license);
	lv_obj_set_style_max_width(l, 120, 0);
	lv_label_set_long_mode(l, LV_LABEL_LONG_MODE_DOTS);
	return r;
}

void credits_build(const char *path)
{
	lv_obj_t *scr, *content, *head, *list, *l, *foot;
	FILE *f = fopen(path, "re");
	char line[256], buf[48];
	int total = 0;

	content = ui_back_screen(&scr, SCR_DEVICE);
	lv_obj_set_style_pad_right(content, 0, 0);
	lv_obj_set_style_pad_bottom(content, 0, 0);
	ui_column(content, 6);

	head = ui_box(content);
	lv_obj_set_width(head, LV_PCT(100));
	lv_obj_set_style_pad_right(head, 14, 0);
	ui_row(head, 10);
	lv_obj_set_flex_align(head, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	ui_label(head, fonts.title, C_INK, 0, tx(T_OPEN_SOURCE));
	cr.count = ui_label(head, fonts.small, C_DIM, 1, "");

	list = ui_box(content);
	lv_obj_set_width(list, LV_PCT(100));
	lv_obj_set_flex_grow(list, 1);
	lv_obj_set_style_pad_right(list, 14, 0);
	lv_obj_set_scrollable(list, true);
	/* Its rows are not buttons: without this a finger on the list finds nothing to drag. */
	lv_obj_set_clickable(list, true);
	lv_obj_set_scroll_dir(list, LV_DIR_VER);
	lv_obj_set_scrollbar_mode(list, LV_SCROLLBAR_MODE_OFF);
	ui_column(list, 0);

	l = ui_label(list, fonts.body14, C_MUTED, 0, tx(T_CREDITS_INTRO));
	lv_obj_set_width(l, LV_PCT(100));
	lv_label_set_long_mode(l, LV_LABEL_LONG_MODE_WRAP);
	lv_obj_set_style_pad_bottom(l, 6, 0);

	while (f && total < CREDITS_MAX && fgets(line, sizeof(line), f)) {
		struct credit c;

		if (!credit_parse(line, &c))
			continue;
		total++;
		if (c.main)
			row(list, &c);
	}
	if (f)
		fclose(f);

	foot = ui_box(list);
	lv_obj_set_width(foot, LV_PCT(100));
	lv_obj_set_style_border_color(foot, lv_color_hex(C_EDGE), 0);
	lv_obj_set_style_border_width(foot, 1, 0);
	lv_obj_set_style_border_side(foot, LV_BORDER_SIDE_TOP, 0);
	lv_obj_set_style_pad_top(foot, 8, 0);
	lv_obj_set_style_pad_bottom(foot, 12, 0);
	ui_column(foot, 2);
	l = ui_label(foot, fonts.body14, C_MUTED, 0, tx(T_CREDITS_MORE));
	lv_obj_set_width(l, LV_PCT(100));
	lv_label_set_long_mode(l, LV_LABEL_LONG_MODE_WRAP);
	cr.web = ui_label(foot, fonts.mono14, C_AMBER, 0, "");

	snprintf(buf, sizeof(buf), tx(T_PACKAGES), total);
	lv_label_set_text(cr.count, total ? buf : "");
	ui_register(SCR_CREDITS, scr);
}

void credits_update(const struct state *st)
{
	char buf[96];

	snprintf(buf, sizeof(buf), "https://%s/legal", st->address[0] ? st->address : st->host);
	lv_label_set_text(cr.web, buf);
}
