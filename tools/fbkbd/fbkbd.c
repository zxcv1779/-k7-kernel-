// SPDX-License-Identifier: GPL-2.0
#define _GNU_SOURCE
/*
 * fbkbd - framebuffer on-screen keyboard for OPPO K7 mainline bring-up.
 *
 * Draws a landscape virtual keyboard directly into /dev/fb0, reads a
 * touchscreen (/dev/input/eventX) and injects keystrokes through
 * /dev/uinput so the kernel VT (fbcon shell on tty1) receives them.
 *
 * Usage: fbkbd [-r 0|1|2|3] [-f /dev/fb0] [-t /dev/input/eventX] [-q]
 *   -r N   rotation, same meaning as kernel fbcon=rotate:N (default 1 = 90 deg CW,
 *          which turns the 1080x2340 portrait panel into landscape)
 *   -t     force touch device (default: autodetect first evdev with ABS_X/ABS_MT)
 *   -q     quit after first key (debug)
 */
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <linux/input.h>
#include <linux/uinput.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include "font8x16.h"

struct fbdev {
	int fd;
	unsigned char *mem;
	size_t size;
	unsigned xres, yres, stride, bpp;
};

static struct fbdev fb;
static int rot = 1;
static unsigned LW, LH; /* logical (landscape) dimensions */
static int uinput_fd = -1;
static volatile sig_atomic_t stop_req;
static struct touchdev { int fd; int max_x, max_y; int has_mt; } touchdev_g;

#ifndef BITS_TO_LONGS
#define BITS_TO_LONGS(nr) (((nr) + 8 * sizeof(unsigned long) - 1) / (8 * sizeof(unsigned long)))
#endif
static inline int test_bit(int nr, const unsigned long *addr)
{
	return (addr[nr / (8 * sizeof(unsigned long))] >> (nr % (8 * sizeof(unsigned long)))) & 1UL;
}

/* ------------------------------------------------------------------ */
/* keys                                                                */
/* ------------------------------------------------------------------ */
struct key {
	const char *label; /* normal label */
	const char *slabel; /* shifted label (letters: uppercase) */
	int code;           /* input key code */
	int weight;         /* relative width */
};
static struct rect {
	int x, y, w, h;
	int code;
} *layout;
static int nlayout;
static int kb_top, kb_h;
static int shift_on;
static int pressed_idx = -1; /* layout index pressed, -1 none */
static int ctrl_on, alt_on;

#define MK(label, code, weight) { label, NULL, code, weight }
#define MKS(label, slabel, code, weight) { label, slabel, code, weight }

static const struct key keys_digits[] = {
	MK("1", KEY_1, 2), MK("2", KEY_2, 2), MK("3", KEY_3, 2), MK("4", KEY_4, 2),
	MK("5", KEY_5, 2), MK("6", KEY_6, 2), MK("7", KEY_7, 2), MK("8", KEY_8, 2),
	MK("9", KEY_9, 2), MK("0", KEY_0, 2), MK("-", KEY_MINUS, 2), MK("=", KEY_EQUAL, 2),
	MK("BKSP", KEY_BACKSPACE, 4),
};
#define N_KEYS_DIGITS (sizeof(keys_digits) / sizeof(keys_digits[0]))

static const struct key keys_row1[] = {
	MK("TAB", KEY_TAB, 3), MKS("q", "Q", KEY_Q, 2), MKS("w", "W", KEY_W, 2),
	MKS("e", "E", KEY_E, 2), MKS("r", "R", KEY_R, 2), MKS("t", "T", KEY_T, 2),
	MKS("y", "Y", KEY_Y, 2), MKS("u", "U", KEY_U, 2), MKS("i", "I", KEY_I, 2),
	MKS("o", "O", KEY_O, 2), MKS("p", "P", KEY_P, 2), MK("[", KEY_LEFTBRACE, 2),
	MK("]", KEY_RIGHTBRACE, 2),
};
#define N_KEYS_ROW1 (sizeof(keys_row1) / sizeof(keys_row1[0]))

static const struct key keys_row2[] = {
	MK("ESC", KEY_ESC, 3), MKS("a", "A", KEY_A, 2), MKS("s", "S", KEY_S, 2),
	MKS("d", "D", KEY_D, 2), MKS("f", "F", KEY_F, 2), MKS("g", "G", KEY_G, 2),
	MKS("h", "H", KEY_H, 2), MKS("j", "J", KEY_J, 2), MKS("k", "K", KEY_K, 2),
	MKS("l", "L", KEY_L, 2), MK(";", KEY_SEMICOLON, 2), MK("'", KEY_APOSTROPHE, 2),
	MK("ENTER", KEY_ENTER, 4),
};
#define N_KEYS_ROW2 (sizeof(keys_row2) / sizeof(keys_row2[0]))

static const struct key keys_row3[] = {
	MK("SHIFT", KEY_LEFTSHIFT, 4), MKS("z", "Z", KEY_Z, 2), MKS("x", "X", KEY_X, 2),
	MKS("c", "C", KEY_C, 2), MKS("v", "V", KEY_V, 2), MKS("b", "B", KEY_B, 2),
	MKS("n", "N", KEY_N, 2), MKS("m", "M", KEY_M, 2), MK(",", KEY_COMMA, 2),
	MK(".", KEY_DOT, 2), MK("/", KEY_SLASH, 2), MK("UP", KEY_UP, 3),
};
#define N_KEYS_ROW3 (sizeof(keys_row3) / sizeof(keys_row3[0]))

static const struct key keys_row4[] = {
	MK("CTRL", KEY_LEFTCTRL, 3), MK("ALT", KEY_LEFTALT, 3), MK("SPACE", KEY_SPACE, 12),
	MK("\\", KEY_BACKSLASH, 3), MK("LEFT", KEY_LEFT, 3), MK("DOWN", KEY_DOWN, 3),
	MK("RIGHT", KEY_RIGHT, 3),
};
#define N_KEYS_ROW4 (sizeof(keys_row4) / sizeof(keys_row4[0]))

/* ------------------------------------------------------------------ */
/* colors (32bpp ARGB / 16bpp RGB565)                                  */
/* ------------------------------------------------------------------ */
static uint32_t col_bg = 0x14181f, col_key = 0x2e3642, col_key_edge = 0x5b6b82,
		col_pressed = 0x1e88e5, col_text = 0xf2f5f8, col_special = 0x3b2f4a;

/* ------------------------------------------------------------------ */
/* framebuffer                                                         */
/* ------------------------------------------------------------------ */
static void putpix(unsigned lx, unsigned ly, uint32_t rgb)
{
	unsigned px, py;
	if (lx >= LW || ly >= LH)
		return;
	switch (rot & 3) {
	case 0: px = lx; py = ly; break;
	case 1: px = fb.xres - 1 - ly; py = lx; break;
	case 2: px = fb.xres - 1 - lx; py = fb.yres - 1 - ly; break;
	default: px = ly; py = fb.yres - 1 - lx; break;
	}
	if (fb.bpp == 32) {
		uint32_t *p = (uint32_t *)(fb.mem + (size_t)py * fb.stride + (size_t)px * 4);
		*p = rgb & 0xffffff;
	} else if (fb.bpp == 16) {
		uint16_t v = ((rgb >> 8 & 0xf8) << 8) | ((rgb >> 16 & 0xfc) << 3) |
			     ((rgb >> 24 & 0xf8) >> 3);
		*(uint16_t *)(fb.mem + (size_t)py * fb.stride + (size_t)px * 2) = v;
	}
}

static void fill_rect(int x, int y, int w, int h, uint32_t rgb)
{
	int i, j;
	for (j = y; j < y + h; j++)
		for (i = x; i < x + w; i++)
			putpix(i, j, rgb);
}

static void draw_rect_outline(int x, int y, int w, int h, uint32_t rgb)
{
	fill_rect(x, y, w, 1, rgb);
	fill_rect(x, y + h - 1, w, 1, rgb);
	fill_rect(x, y, 1, h, rgb);
	fill_rect(x + w - 1, y, 1, h, rgb);
}

static void draw_char(int x, int y, unsigned char c, int scale, uint32_t rgb)
{
	int r, b;
	for (r = 0; r < 16; r++) {
		unsigned char bits = font8x16[c * 16 + r];
		for (b = 0; b < 8; b++) {
			if (bits & (0x80 >> b))
				fill_rect(x + b * scale, y + r * scale, scale, scale, rgb);
		}
	}
}

static void draw_string(int x, int y, const char *s, int scale, uint32_t rgb)
{
	while (*s) {
		draw_char(x, y, (unsigned char)*s, scale, rgb);
		x += 8 * scale;
		s++;
	}
}

/* ------------------------------------------------------------------ */
/* layout                                                              */
/* ------------------------------------------------------------------ */
static int is_special(int code)
{
	switch (code) {
	case KEY_ENTER: case KEY_BACKSPACE: case KEY_TAB: case KEY_ESC:
	case KEY_LEFTSHIFT: case KEY_LEFTCTRL: case KEY_LEFTALT:
	case KEY_UP: case KEY_DOWN: case KEY_LEFT: case KEY_RIGHT:
		return 1;
	}
	return 0;
}

struct rowref { const struct key *row; int n; int start; };
static struct rowref rows[5];

static void build_layout(void)
{
	int idx = 0, row_i;
	struct rowref r[5] = {
		{ keys_digits, N_KEYS_DIGITS, 0 }, { keys_row1, N_KEYS_ROW1, 0 },
		{ keys_row2, N_KEYS_ROW2, 0 }, { keys_row3, N_KEYS_ROW3, 0 },
		{ keys_row4, N_KEYS_ROW4, 0 },
	};
	/* keyboard occupies bottom 50% of logical screen */
	kb_h = LH / 2;
	kb_top = LH - kb_h;
	int pad = 10;
	int gap = 8;
	int row_h = (kb_h - pad - gap * 4) / 5;
	int y = kb_top + pad / 2;

	for (row_i = 0; row_i < 5; row_i++) {
		int n = r[row_i].n;
		int total = 0, i, x = 8;
		int avail = (int)LW - 16;
		for (i = 0; i < n; i++)
			total += r[row_i].row[i].weight;
		r[row_i].start = idx;
		for (i = 0; i < n; i++) {
			int w = (avail - gap * (n - 1)) * r[row_i].row[i].weight / total;
			layout[idx].x = x;
			layout[idx].y = y;
			layout[idx].w = w;
			layout[idx].h = row_h;
			layout[idx].code = i;
			x += w + gap;
			idx++;
		}
		y += row_h + gap;
	}
	nlayout = idx;
	memcpy(rows, r, sizeof(r));
}

static const struct key *layout_key(int idx)
{
	int i;
	for (i = 0; i < 5; i++)
		if (idx >= rows[i].start && idx < rows[i].start + rows[i].n)
			return &rows[i].row[idx - rows[i].start];
	return NULL;
}

static void draw_keyboard(void)
{
	int i;
	/* keyboard background */
	fill_rect(0, kb_top, LW, kb_h, col_bg);
	fill_rect(0, kb_top, LW, 2, col_key_edge);
	for (i = 0; i < nlayout; i++) {
		const struct key *k = layout_key(i);
		struct rect *rc = &layout[i];
		uint32_t face;
		const char *lab;
		int len, scale, tx, ty;
		if (!k)
			continue;
		face = (i == pressed_idx) ? col_pressed : (is_special(k->code) ? col_special : col_key);
		fill_rect(rc->x, rc->y, rc->w, rc->h, face);
		draw_rect_outline(rc->x, rc->y, rc->w, rc->h, col_key_edge);
		if (shift_on && k->slabel)
			lab = k->slabel;
		else
			lab = k->label;
		if (k->code == KEY_LEFTSHIFT && shift_on)
			fill_rect(rc->x + 2, rc->y + 2, rc->w - 4, rc->h - 4, col_pressed);
		len = (int)strlen(lab);
		scale = 3;
		if (len * 8 * scale > rc->w - 10)
			scale = 2;
		if (len * 8 * scale > rc->w - 6)
			scale = 1;
		tx = rc->x + (rc->w - len * 8 * scale) / 2;
		ty = rc->y + (rc->h - 16 * scale) / 2;
		draw_string(tx, ty, lab, scale, col_text);
	}
}

/* ------------------------------------------------------------------ */
/* uinput                                                              */
/* ------------------------------------------------------------------ */
static int setup_uinput(void)
{
	int fd = open("/dev/uinput", O_WRONLY | O_NONBLOCK);
	struct uinput_setup us;
	int i;
	if (fd < 0) {
		perror("open /dev/uinput");
		return -1;
	}
	ioctl(fd, UI_SET_EVBIT, EV_KEY);
	ioctl(fd, UI_SET_EVBIT, EV_SYN);
	for (i = 0; i < 256; i++)
		ioctl(fd, UI_SET_KEYBIT, i);
	memset(&us, 0, sizeof(us));
	snprintf(us.name, UINPUT_MAX_NAME_SIZE, "k7-fbkbd virtual keyboard");
	us.id.bustype = BUS_HOST;
	us.id.vendor = 0x1d6b;
	us.id.product = 0x0105;
	us.id.version = 1;
	if (ioctl(fd, UI_DEV_SETUP, &us) < 0) {
		perror("UI_DEV_SETUP");
		close(fd);
		return -1;
	}
	if (ioctl(fd, UI_DEV_CREATE) < 0) {
		perror("UI_DEV_CREATE");
		close(fd);
		return -1;
	}
	usleep(100000);
	return fd;
}

static void emit_key(int code, int val)
{
	struct input_event ev;
	memset(&ev, 0, sizeof(ev));
	ev.type = EV_KEY;
	ev.code = code;
	ev.value = val;
	if (write(uinput_fd, &ev, sizeof(ev)) < 0)
		perror("write uinput");
}
static void emit_syn(void)
{
	struct input_event ev;
	memset(&ev, 0, sizeof(ev));
	ev.type = EV_SYN;
	ev.code = SYN_REPORT;
	ev.value = 0;
	if (write(uinput_fd, &ev, sizeof(ev)) < 0)
		perror("write uinput syn");
}

static void key_click(const struct key *k)
{
	int code = k->code;
	if (code == KEY_LEFTSHIFT) {
		shift_on = !shift_on;
		return;
	}
	if (code == KEY_LEFTCTRL) { ctrl_on = !ctrl_on; return; }
	if (code == KEY_LEFTALT) { alt_on = !alt_on; return; }
	if (ctrl_on) emit_key(KEY_LEFTCTRL, 1);
	if (alt_on) emit_key(KEY_LEFTALT, 1);
	/* letters (shifted label set) with shift_on: wrap in LEFTSHIFT */
	if (shift_on && k->slabel) {
		emit_key(KEY_LEFTSHIFT, 1);
		emit_key(code, 1);
		emit_key(code, 0);
		emit_key(KEY_LEFTSHIFT, 0);
	} else {
		emit_key(code, 1);
		emit_key(code, 0);
	}
	if (ctrl_on) emit_key(KEY_LEFTCTRL, 0);
	if (alt_on) emit_key(KEY_LEFTALT, 0);
	emit_syn();
	if (shift_on && k->slabel)
		shift_on = 0; /* one-shot shift for letters */
}

/* ------------------------------------------------------------------ */
/* touch handling                                                      */
/* ------------------------------------------------------------------ */
/* raw abs -> physical pixel */
static void raw_to_phys(int raw_x, int raw_y, int *px, int *py)
{
	int mx = touchdev_g.max_x > 1 ? touchdev_g.max_x : 1080;
	int my = touchdev_g.max_y > 1 ? touchdev_g.max_y : 2340;
	if (raw_x < 0) raw_x = 0;
	if (raw_y < 0) raw_y = 0;
	*px = raw_x * ((int)fb.xres - 1) / (mx - 1);
	*py = raw_y * ((int)fb.yres - 1) / (my - 1);
	/* clamp into fb */
	if (*px >= (int)fb.xres) *px = fb.xres - 1;
	if (*py >= (int)fb.yres) *py = fb.yres - 1;
}

static void phys_to_logical(int px, int py, int *lx, int *ly)
{
	switch (rot & 3) {
	case 0: *lx = px; *ly = py; break;
	case 1: *lx = py; *ly = (int)fb.xres - 1 - px; break;
	case 2: *lx = (int)fb.xres - 1 - px; *ly = (int)fb.yres - 1 - py; break;
	default: *lx = (int)fb.yres - 1 - py; *ly = px; break;
	}
}

static int find_dev(const char *path)
{
	if (path)
		return open(path, O_RDONLY | O_NONBLOCK);
	/* autodetect: prefer name containing touch keywords, else first ABS device */
	char p[64], name[256];
	int i, fd, fallback = -1;
	for (i = 0; i < 32; i++) {
		snprintf(p, sizeof(p), "/dev/input/event%d", i);
		fd = open(p, O_RDONLY | O_NONBLOCK);
		if (fd < 0)
			continue;
		memset(name, 0, sizeof(name));
		if (ioctl(fd, EVIOCGNAME(sizeof(name) - 1), name) < 0)
			name[0] = 0;
		unsigned long absbits[BITS_TO_LONGS(ABS_MAX + 1)] = { 0 };
		if (ioctl(fd, EVIOCGBIT(EV_ABS, sizeof(absbits)), absbits) < 0) {
			close(fd);
			continue;
		}
		if (!test_bit(ABS_X, absbits) && !test_bit(ABS_MT_POSITION_X, absbits)) {
			close(fd);
			continue;
		}
		if (strcasestr(name, "touch") || strcasestr(name, "ft") || strcasestr(name, "nt") ||
		    strcasestr(name, "gt") || strcasestr(name, "hx") || strcasestr(name, "novatek") ||
		    strcasestr(name, "focal") || strcasestr(name, "goodix") || strcasestr(name, "himax") ||
		    strcasestr(name, "synaptics") || strcasestr(name, "ts")) {
			printf("fbkbd: touch device %s (%s)\n", p, name);
			if (fallback >= 0) close(fallback);
			return fd;
		}
		if (fallback < 0)
			fallback = fd;
		else
			close(fd);
	}
	if (fallback >= 0)
		printf("fbkbd: touch device autodetected (fallback)\n");
	return fallback;
}

static void on_touch(int lx, int ly, int down)
{
	int i, hit = -1;
	if (down) {
		for (i = 0; i < nlayout; i++) {
			struct rect *rc = &layout[i];
			if (lx >= rc->x && lx < rc->x + rc->w && ly >= rc->y && ly < rc->y + rc->h) {
				hit = i;
				break;
			}
		}
		if (hit >= 0 && hit != pressed_idx) {
			pressed_idx = hit;
			draw_keyboard();
			const struct key *k = layout_key(hit);
			if (k)
				key_click(k);
			draw_keyboard();
		}
	} else {
		if (pressed_idx >= 0) {
			pressed_idx = -1;
			draw_keyboard();
		}
	}
}

/* ------------------------------------------------------------------ */
int main(int argc, char **argv)
{
	const char *fbpath = "/dev/fb0", *touchpath = NULL;
	int opt, i;
	int quit_after_key = 0;

	while ((opt = getopt(argc, argv, "r:f:t:qh")) != -1) {
		switch (opt) {
		case 'r': rot = atoi(optarg) & 3; break;
		case 'f': fbpath = optarg; break;
		case 't': touchpath = optarg; break;
		case 'q': quit_after_key = 1; break;
		default:
			fprintf(stderr, "usage: %s [-r 0..3] [-f fbdev] [-t touchdev] [-q]\n", argv[0]);
			return 1;
		}
	}

	fb.fd = open(fbpath, O_RDWR);
	if (fb.fd < 0) {
		perror("open fb");
		return 1;
	}
	struct fb_var_screeninfo vi;
	struct fb_fix_screeninfo fi;
	if (ioctl(fb.fd, FBIOGET_VSCREENINFO, &vi) || ioctl(fb.fd, FBIOGET_FSCREENINFO, &fi)) {
		perror("fb ioctl");
		return 1;
	}
	fb.xres = vi.xres;
	fb.yres = vi.yres;
	fb.bpp = vi.bits_per_pixel;
	fb.stride = fi.line_length ? fi.line_length : vi.xres * vi.bits_per_pixel / 8;
	fb.size = (size_t)fb.stride * fb.yres;
	fb.mem = mmap(NULL, fb.size, PROT_READ | PROT_WRITE, MAP_SHARED, fb.fd, 0);
	if (fb.mem == MAP_FAILED) {
		perror("mmap fb");
		return 1;
	}
	LW = (rot & 1) ? fb.yres : fb.xres;
	LH = (rot & 1) ? fb.xres : fb.yres;
	printf("fbkbd: fb %ux%u %ubpp rot=%d logical=%ux%u\n", fb.xres, fb.yres, fb.bpp, rot, LW, LH);

	layout = calloc(1, sizeof(*layout) * 64);
	build_layout();

	/* touch device */
	touchdev_g.fd = find_dev(touchpath);
	if (touchdev_g.fd < 0) {
		fprintf(stderr, "fbkbd: no touch device found (keyboard drawn only)\n");
	} else {
		struct input_absinfo ai;
		if (ioctl(touchdev_g.fd, EVIOCGABS(ABS_MT_POSITION_X), &ai) == 0 && ai.maximum > 0)
			touchdev_g.max_x = ai.maximum + 1;
		else if (ioctl(touchdev_g.fd, EVIOCGABS(ABS_X), &ai) == 0 && ai.maximum > 0)
			touchdev_g.max_x = ai.maximum + 1;
		if (ioctl(touchdev_g.fd, EVIOCGABS(ABS_MT_POSITION_Y), &ai) == 0 && ai.maximum > 0)
			touchdev_g.max_y = ai.maximum + 1;
		else if (ioctl(touchdev_g.fd, EVIOCGABS(ABS_Y), &ai) == 0 && ai.maximum > 0)
			touchdev_g.max_y = ai.maximum + 1;
		printf("fbkbd: touch abs max_x=%d max_y=%d\n", touchdev_g.max_x, touchdev_g.max_y);
	}

	uinput_fd = setup_uinput();
	if (uinput_fd < 0)
		return 1;

	draw_keyboard();

	int cur_x = -1, cur_y = -1, touching = 0;
	int mt_slot_x[16], mt_slot_y[16], cur_slot = 0;
	memset(mt_slot_x, -1, sizeof(mt_slot_x));
	memset(mt_slot_y, -1, sizeof(mt_slot_y));

	/*
	 * fbcon redraws the console text directly into /dev/fb0 and will
	 * overwrite the on-screen keyboard when the shell prints or scrolls.
	 * Redraw the keyboard periodically (and after touch handling) so it
	 * stays visible on top of the fbcon text stream.
	 */
	struct timespec last_draw;
	clock_gettime(CLOCK_MONOTONIC, &last_draw);

	while (!stop_req) {
		struct pollfd pfd = { .fd = touchdev_g.fd, .events = POLLIN };
		int pr = poll(&pfd, touchdev_g.fd >= 0 ? 1 : 0, 150);
		struct timespec now_ts;
		clock_gettime(CLOCK_MONOTONIC, &now_ts);
		long since_ms = (now_ts.tv_sec - last_draw.tv_sec) * 1000L +
				(now_ts.tv_nsec - last_draw.tv_nsec) / 1000000L;
		if (pr <= 0) {
			if (since_ms >= 200) {
				draw_keyboard();
				last_draw = now_ts;
			}
			continue;
		}
		struct input_event evs[64];
		ssize_t n = read(touchdev_g.fd, evs, sizeof(evs));
		if (n <= 0)
			continue;
		int cnt = (int)(n / sizeof(struct input_event));
		for (i = 0; i < cnt; i++) {
			struct input_event *ev = &evs[i];
			if (ev->type == EV_ABS) {
				switch (ev->code) {
				case ABS_MT_SLOT:
					cur_slot = ev->value & 15;
					break;
				case ABS_MT_POSITION_X:
				case ABS_X:
					mt_slot_x[cur_slot] = ev->value;
					if (!touching || cur_slot == 0) cur_x = ev->value;
					break;
				case ABS_MT_POSITION_Y:
				case ABS_Y:
					mt_slot_y[cur_slot] = ev->value;
					if (!touching || cur_slot == 0) cur_y = ev->value;
					break;
				case ABS_MT_TRACKING_ID:
					if (ev->value < 0) {
						/* finger up for this slot */
						if (cur_slot == 0 || cur_slot == (cur_slot & 15)) {
							mt_slot_x[cur_slot] = -1;
							mt_slot_y[cur_slot] = -1;
						}
					}
					break;
				}
			} else if (ev->type == EV_KEY && ev->code == BTN_TOUCH) {
				if (ev->value) {
					touching = 1;
				} else {
					touching = 0;
					on_touch(0, 0, 0);
				}
			} else if (ev->type == EV_SYN && ev->code == SYN_REPORT) {
				int tx = mt_slot_x[0] >= 0 ? mt_slot_x[0] : cur_x;
				int ty = mt_slot_y[0] >= 0 ? mt_slot_y[0] : cur_y;
				int down = touching || mt_slot_x[0] >= 0;
				if (down && tx >= 0 && ty >= 0) {
					int px, py, lx, ly;
					raw_to_phys(tx, ty, &px, &py);
					phys_to_logical(px, py, &lx, &ly);
					on_touch(lx, ly, 1);
					if (quit_after_key && pressed_idx >= 0) {
						stop_req = 1;
					}
				}
			}
		}
		if (since_ms >= 200) {
			draw_keyboard();
			last_draw = now_ts;
		}
	}
	if (uinput_fd >= 0) {
		ioctl(uinput_fd, UI_DEV_DESTROY);
		close(uinput_fd);
	}
	return 0;
}
