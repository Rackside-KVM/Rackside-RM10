#include "icons.h"

#include <math.h>

/* One stroke of an icon, in the design's 24-unit grid. */
enum shape { END, LINE, RECT, CIRCLE, ARC, DOT };

struct part {
	enum shape shape;
	float a, b, c, d, e;	/* LINE x1 y1 x2 y2; RECT x y w h r; CIRCLE cx cy r; ARC cx cy r from to; DOT x y */
};

/* Arcs: LVGL angles, 0 at three o'clock, growing clockwise. The SVG paths of the design, converted. */
static const struct part back[] = {
	{ LINE, 15, 18, 9, 12 }, { LINE, 9, 12, 15, 6 }, { END }
};
static const struct part clock[] = {
	{ CIRCLE, 12, 12, 9 }, { LINE, 12, 7, 12, 12 }, { LINE, 12, 12, 15, 14 }, { END }
};
static const struct part network[] = {
	{ RECT, 9, 2, 6, 6, 1 }, { RECT, 2, 16, 6, 6, 1 }, { RECT, 16, 16, 6, 6, 1 },
	{ LINE, 12, 8, 12, 12 }, { LINE, 5, 16, 5, 12 }, { LINE, 5, 12, 19, 12 }, { LINE, 19, 12, 19, 16 },
	{ END }
};
static const struct part wifi[] = {
	/* M2 9a15 15 0 0 1 20 0, M5.5 12.5a10 10 0 0 1 13 0, M9 16a5 5 0 0 1 6 0 */
	{ ARC, 12, 20.18f, 15, 228.2f, 311.8f }, { ARC, 12, 20.1f, 10, 229.5f, 310.5f },
	{ ARC, 12, 20, 5, 233.1f, 306.9f }, { DOT, 12, 19.5f }, { END }
};
static const struct part hdmi[] = {
	{ RECT, 2, 4, 20, 13, 2 }, { LINE, 8, 21, 16, 21 }, { LINE, 12, 17, 12, 21 }, { END }
};
static const struct part serial[] = {
	{ RECT, 2, 4, 20, 16, 2 }, { LINE, 6, 9, 9, 12 }, { LINE, 9, 12, 6, 15 }, { LINE, 12, 15, 18, 15 },
	{ END }
};
static const struct part display[] = {
	{ CIRCLE, 12, 12, 4 },
	{ LINE, 12, 2, 12, 4 }, { LINE, 12, 20, 12, 22 }, { LINE, 4.9f, 4.9f, 6.3f, 6.3f },
	{ LINE, 17.7f, 17.7f, 19.1f, 19.1f }, { LINE, 2, 12, 4, 12 }, { LINE, 20, 12, 22, 12 },
	{ LINE, 4.9f, 19.1f, 6.3f, 17.7f }, { LINE, 17.7f, 6.3f, 19.1f, 4.9f }, { END }
};
static const struct part device[] = {
	{ RECT, 2, 6, 20, 12, 2 }, { LINE, 6, 12, 12, 12 }, { CIRCLE, 17, 12, 1 }, { END }
};
static const struct part lock[] = {
	{ RECT, 4, 11, 16, 10, 2 }, { LINE, 8, 11, 8, 7 }, { ARC, 12, 7, 4, 180, 360 }, { LINE, 16, 7, 16, 11 },
	{ END }
};
/* M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z: two arcs through both corners, and the pupil */
static const struct part eye[] = {
	{ ARC, 12, 15.64f, 10.64f, 200, 340 }, { ARC, 12, 8.36f, 10.64f, 20, 160 }, { CIRCLE, 12, 12, 3 }, { END }
};
/* M4 6h16v10h-4v3H8v-3H4z, and four contacts */
static const struct part cable[] = {
	{ LINE, 4, 6, 20, 6 }, { LINE, 20, 6, 20, 16 }, { LINE, 20, 16, 16, 16 }, { LINE, 16, 16, 16, 19 },
	{ LINE, 16, 19, 8, 19 }, { LINE, 8, 19, 8, 16 }, { LINE, 8, 16, 4, 16 }, { LINE, 4, 16, 4, 6 },
	{ LINE, 8, 10, 8, 12 }, { LINE, 11, 10, 11, 12 }, { LINE, 14, 10, 14, 12 }, { LINE, 17, 10, 17, 12 },
	{ END }
};
static const struct part phone[] = {
	{ RECT, 7, 2.5f, 10, 19, 2 }, { LINE, 11, 18, 13, 18 }, { END }
};
static const struct part preview[] = {
	{ RECT, 2.5f, 4.5f, 19, 13, 2 }, { LINE, 10, 8.5f, 14.5f, 11 }, { LINE, 14.5f, 11, 10, 13.5f },
	{ LINE, 10, 13.5f, 10, 8.5f }, { LINE, 8, 20.5f, 16, 20.5f }, { END }
};
static const struct part close_x[] = {
	{ LINE, 6, 6, 18, 18 }, { LINE, 18, 6, 6, 18 }, { END }
};

/* M12 3l10 18H2z, M12 10v5, M12 18v.5 */
static const struct part warn[] = {
	{ LINE, 12, 3, 22, 21 }, { LINE, 22, 21, 2, 21 }, { LINE, 2, 21, 12, 3 }, { LINE, 12, 10, 12, 15 },
	{ DOT, 12, 18.25f }, { END }
};

/* M12 3v3, M5.6 5.6l2.1 2.1, M18.4 5.6l-2.1 2.1, M4 14a8 8 0 0 1 16 0, M2 18h20: a sunrise */
static const struct part wake[] = {
	{ LINE, 12, 3, 12, 6 }, { LINE, 5.6f, 5.6f, 7.7f, 7.7f }, { LINE, 18.4f, 5.6f, 16.3f, 7.7f },
	{ ARC, 12, 14, 8, 180, 360 }, { LINE, 2, 18, 22, 18 }, { END }
};

static const struct part *const icons[ICON_COUNT] = {
	[ICON_BACK] = back, [ICON_CLOCK] = clock, [ICON_NETWORK] = network, [ICON_WIFI] = wifi,
	[ICON_HDMI] = hdmi, [ICON_SERIAL] = serial, [ICON_DISPLAY] = display, [ICON_DEVICE] = device,
	[ICON_LOCK] = lock, [ICON_EYE] = eye, [ICON_CABLE] = cable,
	[ICON_PHONE] = phone, [ICON_PREVIEW] = preview, [ICON_CLOSE] = close_x, [ICON_WARN] = warn, [ICON_WAKE] = wake,
};

struct icon_data {
	enum icon icon;
	uint32_t color;
	float stroke;
};

static void draw_icon(lv_event_t *e)
{
	lv_obj_t *obj = lv_event_get_target_obj(e);
	struct icon_data *d = lv_event_get_user_data(e);
	lv_layer_t *layer = lv_event_get_layer(e);
	lv_area_t box;
	const struct part *p;
	float s, w;
	int32_t x0, y0;

	lv_obj_get_coords(obj, &box);
	s = (float)lv_area_get_width(&box) / 24.0f;
	w = d->stroke * s;
	x0 = box.x1;
	y0 = box.y1;

	for (p = icons[d->icon]; p->shape != END; p++) {
		switch (p->shape) {
		case LINE: {
			lv_draw_line_dsc_t line;

			lv_draw_line_dsc_init(&line);
			line.color = lv_color_hex(d->color);
			line.width = (int32_t)lroundf(w);
			line.round_start = 1;
			line.round_end = 1;
			line.p1.x = x0 + p->a * s;
			line.p1.y = y0 + p->b * s;
			line.p2.x = x0 + p->c * s;
			line.p2.y = y0 + p->d * s;
			lv_draw_line(layer, &line);
			break;
		}
		case RECT: {
			/* The SVG stroke is centred on the path; an LVGL border is drawn inside the area. */
			lv_draw_rect_dsc_t rect;
			lv_area_t a;

			lv_draw_rect_dsc_init(&rect);
			rect.bg_opa = LV_OPA_TRANSP;
			rect.border_color = lv_color_hex(d->color);
			rect.border_width = (int32_t)lroundf(w);
			rect.border_opa = LV_OPA_COVER;
			rect.radius = (int32_t)lroundf(p->e * s + w / 2);
			a.x1 = x0 + (int32_t)lroundf(p->a * s - w / 2);
			a.y1 = y0 + (int32_t)lroundf(p->b * s - w / 2);
			a.x2 = x0 + (int32_t)lroundf((p->a + p->c) * s + w / 2) - 1;
			a.y2 = y0 + (int32_t)lroundf((p->b + p->d) * s + w / 2) - 1;
			lv_draw_rect(layer, &rect, &a);
			break;
		}
		case CIRCLE:
		case ARC: {
			lv_draw_arc_dsc_t arc;

			lv_draw_arc_dsc_init(&arc);
			arc.color = lv_color_hex(d->color);
			arc.width = (int32_t)lroundf(w);
			arc.center.x = x0 + (int32_t)lroundf(p->a * s);
			arc.center.y = y0 + (int32_t)lroundf(p->b * s);
			arc.radius = (uint16_t)lroundf(p->c * s + w / 2);
			arc.start_angle = p->shape == CIRCLE ? 0 : p->d;
			arc.end_angle = p->shape == CIRCLE ? 360 : p->e;
			arc.rounded = p->shape == ARC;
			lv_draw_arc(layer, &arc);
			break;
		}
		case DOT: {
			lv_draw_rect_dsc_t dot;
			lv_area_t a;
			int32_t r = (int32_t)lroundf(w / 2);
			int32_t cx = x0 + (int32_t)lroundf(p->a * s), cy = y0 + (int32_t)lroundf(p->b * s);

			lv_draw_rect_dsc_init(&dot);
			dot.bg_color = lv_color_hex(d->color);
			dot.radius = LV_RADIUS_CIRCLE;
			a.x1 = cx - r;
			a.y1 = cy - r;
			a.x2 = cx + r - 1;
			a.y2 = cy + r - 1;
			lv_draw_rect(layer, &dot, &a);
			break;
		}
		case END:
			break;
		}
	}
}

static void free_data(lv_event_t *e)
{
	lv_free(lv_event_get_user_data(e));
}

lv_obj_t *icon_create(lv_obj_t *parent, enum icon icon, int size, uint32_t color, float stroke)
{
	lv_obj_t *obj = lv_obj_create(parent);
	struct icon_data *d = lv_malloc(sizeof(*d));

	lv_obj_remove_style_all(obj);
	lv_obj_set_size(obj, size, size);
	lv_obj_set_clickable(obj, false);
	d->icon = icon;
	d->color = color;
	d->stroke = stroke;
	lv_obj_set_user_data(obj, d);
	lv_obj_add_event_cb(obj, draw_icon, LV_EVENT_DRAW_MAIN, d);
	lv_obj_add_event_cb(obj, free_data, LV_EVENT_DELETE, d);
	return obj;
}

void icon_set_color(lv_obj_t *obj, uint32_t color)
{
	struct icon_data *d = lv_obj_get_user_data(obj);

	if (d && d->color != color) {
		d->color = color;
		lv_obj_invalidate(obj);
	}
}

/* ---- Flags: the app's drawings, in its 28 x 20 coordinates ---- */

static lv_obj_t *flag_part(lv_obj_t *parent, int32_t x, int32_t y, int32_t w, int32_t h, uint32_t color)
{
	lv_obj_t *o = lv_obj_create(parent);

	lv_obj_remove_style_all(o);
	lv_obj_set_pos(o, x, y);
	lv_obj_set_size(o, w, h);
	lv_obj_set_style_bg_color(o, lv_color_hex(color), 0);
	lv_obj_set_style_bg_opa(o, LV_OPA_COVER, 0);
	return o;
}

/* Brazil: the yellow lozenge (two triangles), the blue disc and the white band, a quadratic curve
 * from (9.6, 9.2) through (14, 7.6) to (18.4, 10.6) drawn as short lines. */
static void draw_brazil(lv_event_t *e)
{
	lv_obj_t *obj = lv_event_get_target_obj(e);
	lv_layer_t *layer = lv_event_get_layer(e);
	lv_area_t c;
	lv_draw_triangle_dsc_t tri;
	lv_draw_rect_dsc_t disc;
	lv_draw_line_dsc_t line;
	float x0, y0, px = 9.6f, py = 9.2f;
	int i;

	lv_obj_get_coords(obj, &c);
	x0 = (float)c.x1;
	y0 = (float)c.y1;
	lv_draw_triangle_dsc_init(&tri);
	tri.color = lv_color_hex(0xFFDF00);
	tri.p[0].x = x0 + 2.5f; tri.p[0].y = y0 + 10;
	tri.p[1].x = x0 + 14; tri.p[1].y = y0 + 2.5f;
	tri.p[2].x = x0 + 25.5f; tri.p[2].y = y0 + 10;
	lv_draw_triangle(layer, &tri);
	tri.p[1].y = y0 + 17.5f;
	lv_draw_triangle(layer, &tri);

	lv_draw_rect_dsc_init(&disc);
	disc.bg_color = lv_color_hex(0x002776);
	disc.radius = LV_RADIUS_CIRCLE;
	c.x1 = (int32_t)(x0 + 9);
	c.y1 = (int32_t)(y0 + 5);
	c.x2 = c.x1 + 9;
	c.y2 = c.y1 + 9;
	lv_draw_rect(layer, &disc, &c);

	lv_draw_line_dsc_init(&line);
	line.color = lv_color_white();
	line.width = 1;
	for (i = 1; i <= 6; i++) {
		float t = (float)i / 6, u = 1 - t;
		float x = u * u * 9.6f + 2 * u * t * 14 + t * t * 18.4f;
		float y = u * u * 9.2f + 2 * u * t * 7.6f + t * t * 10.6f;

		line.p1.x = x0 + px; line.p1.y = y0 + py;
		line.p2.x = x0 + x; line.p2.y = y0 + y;
		lv_draw_line(layer, &line);
		px = x;
		py = y;
	}
}

lv_obj_t *flag_create(lv_obj_t *parent, enum flag flag)
{
	lv_obj_t *f = lv_obj_create(parent);
	int i;

	lv_obj_remove_style_all(f);
	lv_obj_set_scrollable(f, false);
	lv_obj_set_clickable(f, false);
	lv_obj_set_size(f, 28, 20);
	lv_obj_set_style_radius(f, 3, 0);
	lv_obj_set_style_clip_corner(f, true, 0);
	lv_obj_set_style_bg_opa(f, LV_OPA_COVER, 0);
	if (flag == FLAG_BR) {
		lv_obj_set_style_bg_color(f, lv_color_hex(0x009C3B), 0);
		lv_obj_add_event_cb(f, draw_brazil, LV_EVENT_DRAW_MAIN_END, NULL);
		return f;
	}
	/* United States: white, seven red stripes of 20/13 px, the blue canton 12 x 10.77. */
	lv_obj_set_style_bg_color(f, lv_color_white(), 0);
	for (i = 0; i < 7; i++) {
		int32_t y1 = (2 * i * 20 + 6) / 13, y2 = ((2 * i + 1) * 20 + 6) / 13;

		flag_part(f, 0, y1, 28, y2 - y1, 0xB22234);
	}
	flag_part(f, 0, 0, 12, 11, 0x3C3B6E);
	return f;
}
