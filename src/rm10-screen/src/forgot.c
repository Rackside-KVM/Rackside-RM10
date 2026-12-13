/* Forgot PIN, as the canvas board ForgotPin draws it: opened by the link on the PIN pad, with the two ways back in.
 * It shows no secret and nothing it does can be asked of it, so it shows while the screen is locked. */
#include "ui.h"

static void card(lv_obj_t *parent, enum text head, enum text body)
{
	lv_obj_t *c = ui_card(parent), *text;

	lv_obj_set_width(c, LV_PCT(100));
	lv_obj_set_style_pad_ver(c, 7, 0);
	lv_obj_set_style_pad_hor(c, 12, 0);
	ui_column(c, 2);
	ui_label(c, fonts.label, C_MUTED, 2, tx(head));
	text = ui_label(c, fonts.body15, C_INK, 0, tx(body));
	lv_obj_set_width(text, LV_PCT(100));
	lv_label_set_long_mode(text, LV_LABEL_LONG_MODE_WRAP);
	lv_obj_set_style_text_line_space(text, 1, 0);
}

void forgot_build(void)
{
	lv_obj_t *scr, *content = ui_back_screen(&scr, SCR_LOCK);

	lv_obj_set_style_pad_ver(content, 9, 0);
	lv_obj_set_style_pad_row(content, 7, 0);
	ui_label(content, fonts.title, C_INK, 0, tx(T_FORGOT_PIN_TITLE));
	card(content, T_FORGOT_WEB_HEAD, T_FORGOT_WEB);
	card(content, T_FORGOT_LOST_HEAD, T_FORGOT_LOST);
	ui_register(SCR_FORGOT_PIN, scr);
}
