"""The animated layer for takes filmed without the laptop in shot (since Jour 108).

With no laptop on screen the viewer can't see the roulette or the timer, so they're drawn here, timed
to Parlons' own sounds in the clip (see cues.py), and put over the video in Edits as one transparent
HEVC overlay (Edits plays its alpha):

  spin      the Jour title at the top; under it a reel of prompts that clicks over in step with the
            app's ticks (70 ticks in 4.7 s, slowing down), landing on the real prompt on the reveal chime
  reveal    the prompt pops, holds a moment, then flies up and shrinks into the title slot, where it
            stays for the rest of the video (people joining late still see the question)
  timer     a ring counting down the minute, left of his face: green, then amber, then red; a pulse
            every 15 s; the last 10 s tick harder (the number pops, the frame edges flush red)

Fonts are the ones the Edits titles use (Advercase, Instagram Sans Condensed), copied out of Edits'
cache into video-content/.work/fonts (not in git). The look is NO_LAPTOP below.
"""
import math
import random
import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30

NO_LAPTOP = {
    # the part of the frame no platform covers (same as edits.SAFE), as fractions
    "safe": {"top": 0.14, "bottom": 0.66, "left": 0.06, "right": 0.84},
    "title_font": "Advercase-Regular.otf",
    "small_font": "IGSansCondensedGlobal-Regular.otf",
    "white": (255, 255, 255),
    "yellow": (246, 217, 139),             # the pale yellow of the English lines and N°2
    # Since the 4K takes (Jour 112) everything is centred on the frame (x = 0.5), not on the safe area:
    # he sits further back, so there's room for bigger type, and centred reads better than dodging the
    # like/comment column. "centre_x" picks the old behaviour back (False = safe-area centre).
    "centre_x": True,
    # Jour title block during the spin (fractions of the frame height, centres of each line block):
    # "Jour N" big on its own (the streak is the hook), the rest under it
    "jour": ("Jour {day}", 124, 0.172),
    "jour_sub": ("de publications jusqu'à ce que je parle couramment français.", 40, 0.236, 900),
    "jour_en": ("Day {day} of posting till I speak French fluently", 36, 0.286),
    # a Jour's second video: "(N°2)" in pale yellow on the same line as "Jour N", to its right, half
    # its size and sharing its baseline (the pair is centred together). N°1 shows none.
    "number": ("(N°{number})", 62, 0.30),  # text, size, gap before it as a fraction of its size
    # the reel: prompts this size, wrapped to this width, in a Mac-style window card (traffic-light
    # dots, no text shadows needed on it) in the lower third, under his face
    # the prompt is set once for the title slot (title_size, wrapped at title_wrap, at most max_lines
    # lines: a long one gets a smaller size, never a 4th line) and shown in the window with the same
    # line breaks at wrap/title_wrap of that size, so the flight up is one smooth scale. Reel prompts
    # are at most that size and max_lines lines too.
    "max_lines": 3, "title_wrap": 980, "title_min": 38,
    "reel_size": 70, "wrap": 860, "reel_below_face": 0.17, "reel_y_range": (0.68, 0.74),
    "window": {"w": 960, "pad": 46, "bar": 66, "radius": 30, "bg": (28, 28, 30), "bar_bg": (44, 44, 48),
               "dots": [(255, 95, 87), (254, 188, 46), (40, 200, 64)], "dot_r": 12,
               # the window's title: what's about to happen (the stakes), in the bar
               "title": "question au hasard · 60 secondes", "title_size": 36, "title_colour": (215, 215, 222)},
    # the prompt once it has flown up: the title slot
    "title_size": 64, "title_top": 0.148,
    "format": ("exercices de spontanéité", 40),  # under the landed prompt for a few seconds
    "format_time": 3.0,
    # a soft dark band behind the titles, so white type reads on the light wall
    "scrim_alpha": 0.42, "scrim_to": 0.36,
    # timing, seconds from the reveal chime
    "spin": 4.7,          # Parlons' spin: 70 ticks in 4.7 s
    "hold": 1.3,          # the landed prompt stays put this long (he reads it out), unless his
    "hold_min": 0.6,      # first caption comes sooner: it leaves before the captions arrive
    "fly": 1.0,
    # pictures (edit.json "pictures"): cards under the prompt title, never over the timer ring or his
    # face: left of his face above the ring when a card fits there at >= card_left_min of its size,
    # otherwise right of his face (above the platforms' like/comment column, which starts around
    # card_right_bottom), whichever fits bigger. Cards shrink to fit their slot.
    "card_left_min": 0.9, "card_right_bottom": 0.47, "card_gap": 24,
    "card_head_gap": 0.07,  # the face box is his face only: leave room for his hair and ears
    "card_w": 280, "card_h": 350, "card_top": 0.30, "card_radius": 22, "card_border": 6,
    "label_size": 36, "card_stack": (72, 30), "card_tilt": 3.0,
    "ring_below_face_centre": 0.06,    # the ring sits a little low, leaving room for the cards
    # countdown ring (gap kept wide: the video zooms in on his face now and then)
    "ring_r": 108, "ring_w": 16, "ring_gap_left_of_face": 0.06,
    "green": (52, 211, 153), "amber": (251, 191, 36), "red": (239, 68, 68),
    "pulse_every": 15, "panic": 10, "shake": 5,
    "vignette": 0.30,
}

FONTS = None  # set by fonts()


def fonts(work: Path):
    global FONTS
    FONTS = work / "fonts"
    missing = [f for f in (NO_LAPTOP["title_font"], NO_LAPTOP["small_font"]) if not (FONTS / f).exists()]
    if missing:
        raise SystemExit(f"Missing fonts in {FONTS}: {', '.join(missing)}. They come from Edits' cache "
                         "(~/Library/Containers/com.burbn.basel.mac/…/ig_remote_assets_disk_cache).")


@lru_cache(maxsize=64)
def font(name, size):
    return ImageFont.truetype(str(FONTS / name), int(round(size)))


def ease_out_cubic(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def ease_in_out_cubic(x):
    x = min(1.0, max(0.0, x))
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def ease_out_back(x, s=1.7):
    x = min(1.0, max(0.0, x))
    return 1 + (s + 1) * (x - 1) ** 3 + s * (x - 1) ** 2


def wrap(text, fnt, width):
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if cur and line_width(trial, fnt) > width:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    # avoid a lone short last word ("ou", "?") hanging on its own line
    if len(lines) > 1 and len(lines[-1]) < 6:
        lines[-2:] = [lines[-2].rsplit(" ", 1)[0], lines[-2].rsplit(" ", 1)[-1] + " " + lines[-1]]
    return lines


HYPHEN_TIGHTEN = 0.11  # Advercase sets wide gaps around "-" ("Regarderiez - vous"): pull them in, in ems


def _runs(line):
    import re
    return re.split(r"(-)", line)


def line_width(line, fnt):
    return fnt.getlength(line) - line.count("-") * 2 * HYPHEN_TIGHTEN * fnt.size


def draw_line(d, xy, line, fnt):
    x, y = xy
    for run in _runs(line):
        if run == "-":
            x -= HYPHEN_TIGHTEN * fnt.size
            d.text((x, y), run, font=fnt, fill=255)
            x += fnt.getlength(run) - HYPHEN_TIGHTEN * fnt.size
        elif run:
            d.text((x, y), run, font=fnt, fill=255)
            x += fnt.getlength(run)


def french_spacing(text):
    """Parlons shows a thin space before ? ! : ; » (French typography)."""
    import re
    return re.sub(r"\s*([?!:;»])", " \\1", text).replace("« ", "« ")


@lru_cache(maxsize=256)
def text_block(text, font_name, size, colour, width=None, align="center", shadow=True, spacing=1.12):
    """A text block as an RGBA image (with a soft dark shadow), and its own height without padding."""
    fnt = font(font_name, size)
    lines = []
    for para in text.split("\n"):
        lines += wrap(para, fnt, width) if width else [para]
    asc, desc = fnt.getmetrics()
    line_h = (asc + desc) * spacing
    tw = int(max(line_width(l, fnt) for l in lines)) + 2
    th = int(line_h * len(lines))
    pad = int(size * 0.6)
    img = Image.new("RGBA", (tw + 2 * pad, th + 2 * pad), (0, 0, 0, 0))
    mask = Image.new("L", img.size, 0)
    d = ImageDraw.Draw(mask)
    for i, l in enumerate(lines):
        lw = line_width(l, fnt)
        x = pad + ((tw - lw) / 2 if align == "center" else 0)
        draw_line(d, (x, pad + i * line_h), l, fnt)
    if shadow:  # True, or a strength 0–1 (the prompt's shadow fades in as it leaves the window card)
        sh = mask.filter(ImageFilter.GaussianBlur(size * 0.18))
        sh = sh.point(lambda v: int(v * 0.75 * float(shadow)))
        img.paste((0, 0, 0, 255), (0, int(size * 0.05)), sh)
        img = Image.alpha_composite(img, Image.new("RGBA", img.size, (0, 0, 0, 0)))
    solid = Image.new("RGBA", img.size, colour + (255,))
    img = Image.alpha_composite(img, Image.composite(solid, Image.new("RGBA", img.size, (0, 0, 0, 0)), mask))
    return img, th, pad


def beside(a, a_size, b, b_size, font_name, gap):
    """Two one-line text blocks side by side on a shared baseline (b to the right of a, `gap` px of
    ink apart), as one block centred on the pair."""
    (ia, ha, pa), (ib, hb, pb) = a, b
    base_a = pa + font(font_name, a_size).getmetrics()[0]
    base_b = pb + font(font_name, b_size).getmetrics()[0]
    xb = ia.width - pa - pb + int(gap)
    top = max(base_a, base_b)
    h = top + max(ia.height - base_a, ib.height - base_b)
    img = Image.new("RGBA", (xb + ib.width, h), (0, 0, 0, 0))
    img.alpha_composite(ia, (0, top - base_a))
    img.alpha_composite(ib, (xb, top - base_b))
    return img, ha, pa


def fit_size(text, font_name, size, width, max_lines, smallest):
    """The largest size up to `size` at which `text` wraps to at most max_lines lines in `width`."""
    while size > smallest and len(wrap(text, font(font_name, size), width)) > max_lines:
        size -= 1
    return size


def place(frame, block, cx, cy, scale=1.0, alpha=1.0, blur=0.0):
    """Paste a text block centred on (cx, cy) px, scaled, faded and (for the fast reel) blurred."""
    img, _, _ = block
    if alpha <= 0.003:
        return
    if abs(scale - 1) > 0.002:
        img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.LANCZOS)
    if blur > 0.5:
        img = img.filter(ImageFilter.GaussianBlur((0, blur)))  # vertical only: the reel's motion
    if alpha < 0.997:
        a = img.getchannel("A").point(lambda v: int(v * alpha))
        img = img.copy()
        img.putalpha(a)
    frame.alpha_composite(img, (int(round(cx - img.width / 2)), int(round(cy - img.height / 2))))


def tick_times(spin=4.7):
    """When each of Parlons' 70 reel frames starts, in seconds from the start of the spin (its own
    weights: rapid early frames, then a long slowdown); the reveal comes at `spin`."""
    weights = [18 + 500 * (i / 69) ** 8 for i in range(70)]
    total, out, acc = sum(weights), [], 0.0
    for w in weights:
        out.append(spin * acc / total)
        acc += w
    return out


def layout(face):
    """Where things go for this clip, from his face box [left, top, right, bottom] (fractions)."""
    L = NO_LAPTOP
    left, top, right, bottom = face
    lo, hi = L["reel_y_range"]
    reel_y = min(hi, max(lo, bottom + L["reel_below_face"]))
    ring_cx = max(L["safe"]["left"] * W + L["ring_r"] + 14, (left - L["ring_gap_left_of_face"]) * W - L["ring_r"])
    ring_cx = min(ring_cx, 0.24 * W)
    ring_cy = ((top + bottom) / 2 + L["ring_below_face_centre"]) * H
    return {"reel_y": reel_y * H, "ring": (ring_cx, ring_cy)}


class Scene:
    def __init__(self, prompt, day, number, reveal, timer_start, timer_end, length, face, reel_texts, seed=0,
                 first_caption=None, pictures=()):
        L = NO_LAPTOP
        # the prompt leaves the lower third before his first caption shows up there
        self.hold = L["hold"] if first_caption is None else \
            min(L["hold"], max(L["hold_min"], first_caption - reveal - 0.45))
        self.pictures = [dict(p) for p in pictures]  # {"path", "at", "seconds", "label"}
        self.L, self.prompt, self.reveal = L, french_spacing(prompt), reveal
        self.timer_start, self.timer_end, self.length = timer_start, timer_end, length
        self.lay = layout(face)
        self.face = face
        self.cx = W / 2 if L.get("centre_x") else (L["safe"]["left"] + L["safe"]["right"]) / 2 * W
        self.spin_start = reveal - L["spin"]
        self.ticks = [self.spin_start + t for t in tick_times(L["spin"])]
        rnd = random.Random(seed)
        tsize = fit_size(self.prompt, L["title_font"], L["title_size"], L["title_wrap"], L["max_lines"], L["title_min"])
        lines = "\n".join(wrap(self.prompt, font(L["title_font"], tsize), L["title_wrap"]))
        self.tsize, self.lines = tsize, lines
        self.rsize = tsize * L["wrap"] / L["title_wrap"]  # the prompt's size in the window
        self.big = text_block(lines, L["title_font"], self.rsize, L["white"], shadow=False)
        self.title = text_block(lines, L["title_font"], tsize, L["white"])
        pool = [french_spacing(t) for t in reel_texts if t != prompt] or [self.prompt]
        self.reel_sizes = {p: fit_size(p, L["title_font"], self.rsize, L["wrap"], L["max_lines"], 20) for p in pool}
        reel_block = lambda p: text_block(p, L["title_font"], self.reel_sizes[p], L["white"], width=L["wrap"], shadow=False)
        self.reel_block = reel_block
        self.body_text_h = max([self.big[1]] + [reel_block(p)[1] for p in pool])
        rnd.shuffle(pool)
        self.reel = [pool[i % len(pool)] for i in range(70)] + [self.prompt]
        self.blocks = {}
        jour, size, y = L["jour"]
        jour_block = text_block(jour.format(day=day), L["title_font"], size, L["white"])
        if number > 1:
            txt, nsize, gap = L["number"]
            num_block = text_block(txt.format(number=number), L["title_font"], nsize, L["yellow"])
            jour_block = beside(jour_block, size, num_block, nsize, L["title_font"], nsize * gap)
        self.jour = (jour_block, y * H)
        sub, size, y, width = L["jour_sub"]
        self.jour_sub = (text_block(sub, L["title_font"], size, L["white"], width=width), y * H)
        en, size, y = L["jour_en"]
        self.jour_en = (text_block(en.format(day=day), L["small_font"], size, L["white"]), y * H)
        # the landed title: same line breaks, its top edge at title_top; the flight scales up to it
        self.title_cy = L["title_top"] * H + self.title[1] / 2
        self.title_scale = tsize / self.rsize
        fmt, size = L["format"]
        self.format = text_block(fmt, L["small_font"], size, L["yellow"])
        self.format_cy = L["title_top"] * H + self.title[1] + size * 0.9
        self.window, self.body_mask, self.body_cy = self._window()
        # the card never covers his face: its top edge stays under his chin
        card_h = self.window.height - 2 * 44
        self.lay["reel_y"] = min(0.93 * H - card_h / 2, max(self.lay["reel_y"], (face[3] + 0.012) * H + card_h / 2))
        self.pitch = self.body_mask.getbbox()[3] - self.body_mask.getbbox()[1]
        self.scrim = self._scrim()
        self.cards = {}

    def _window(self):
        """The Mac-style window card the reel spins in: title bar with the three dots and the stakes,
        a dark body sized to the real prompt. Returns the card (with its soft shadow and margin), a
        mask of the body (the reel is clipped to it) and the body's centre y within the card."""
        L, Wn = self.L, self.L["window"]
        m = 44  # margin for the card's shadow
        w = Wn["w"]
        body_h = self.body_text_h + 2 * Wn["pad"]
        h = Wn["bar"] + body_h
        S = 2  # drawn at 2x for smooth corners
        card = Image.new("RGBA", ((w + 2 * m) * S, (h + 2 * m) * S), (0, 0, 0, 0))
        shape = Image.new("L", card.size, 0)
        ImageDraw.Draw(shape).rounded_rectangle((m * S, m * S, (m + w) * S - 1, (m + h) * S - 1), Wn["radius"] * S, fill=255)
        shadow = shape.filter(ImageFilter.GaussianBlur(18 * S)).point(lambda v: int(v * 0.5))
        card.paste((0, 0, 0, 255), (0, 10 * S), shadow)
        inner = Image.new("RGBA", card.size, Wn["bg"] + (255,))
        d = ImageDraw.Draw(inner)
        d.rectangle((0, 0, card.width, (m + Wn["bar"]) * S), fill=Wn["bar_bg"])
        d.line((0, (m + Wn["bar"]) * S, card.width, (m + Wn["bar"]) * S), fill=(0, 0, 0), width=2 * S)
        r, cy = Wn["dot_r"] * S, (m + Wn["bar"] / 2) * S
        for i, col in enumerate(Wn["dots"]):
            cx = (m + 34 + i * 38) * S
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)
        card = Image.alpha_composite(card, Image.composite(inner, Image.new("RGBA", card.size, (0, 0, 0, 0)), shape))
        # a faint light edge so the dark card reads on his dark shirt
        edge = Image.new("L", card.size, 0)
        ImageDraw.Draw(edge).rounded_rectangle((m * S, m * S, (m + w) * S - 1, (m + h) * S - 1), Wn["radius"] * S,
                                               outline=255, width=2 * S)
        card.paste((255, 255, 255, 46), (0, 0), edge)
        card = card.resize((card.width // S, card.height // S), Image.LANCZOS)
        title = text_block(Wn["title"], L["small_font"], Wn["title_size"], Wn["title_colour"], shadow=False)
        place(card, title, card.width / 2 + 30, m + Wn["bar"] / 2)
        body = Image.new("L", card.size, 0)
        ImageDraw.Draw(body).rounded_rectangle((m + 2, m + Wn["bar"] + 1, m + w - 3, m + h - 3), Wn["radius"] - 2, fill=255)
        body.paste(0, (0, 0, card.width, m + Wn["bar"] + 1))
        return card, body, m + Wn["bar"] + body_h / 2

    def _scrim(self):
        L = self.L
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        end = int(L["scrim_to"] * H)
        col = Image.new("L", (1, end))
        for y in range(end):
            col.putpixel((0, y), int(255 * L["scrim_alpha"] * (1 - y / end) ** 1.6))
        img.paste((0, 0, 0, 255), (0, 0, W, end), col.resize((W, end)))
        return img

    # ----- timeline -----
    def reel_pos(self, t):
        """Reel position in items (k = item k centred). Each tick slides the next prompt in."""
        ticks = self.ticks + [self.reveal]
        if t < ticks[0]:
            # before the app's spin starts (the first fraction of a second of the clip), the reel is
            # already whirring at its opening speed: frame 0 is mid-spin, a blur, never a readable
            # prompt he could seem to be answering
            speed = 1 / max(ticks[1] - ticks[0], 1 / FPS)
            return (t - ticks[0]) * speed - 1, speed
        k = max(i for i, x in enumerate(ticks) if x <= t)
        if k >= 70:  # the reveal: lands with a little overshoot
            return 69 + ease_out_back((t - self.reveal) / 0.32, 1.4), 0.0
        nxt = ticks[k + 1]
        d = min(0.09, nxt - ticks[k])
        frac = ease_out_cubic((t - ticks[k]) / d) if d > 0 else 1
        speed = 1 / max(nxt - ticks[k], 1 / FPS)  # items per second
        return k - 1 + frac, speed

    def frame(self, t):
        L, f = self.L, Image.new("RGBA", (W, H), (0, 0, 0, 0))
        fly0 = self.reveal + self.hold
        fly1 = fly0 + L["fly"]
        if t > self.length + 0.05:
            return f
        # frame 0 is the thumbnail in the feed: everything is already there at full strength, and
        # moves only by settling (a slight zoom out), so there's motion without a blank first frame
        f.alpha_composite(self.scrim)

        # Jour title: settles in, leaves upwards as the prompt flies up
        settle = 1 + 0.08 * (1 - ease_out_cubic(t / 0.6))
        out = ease_in_out_cubic((t - (fly0 - 0.2)) / 0.45)
        a = 1 - out
        dy = -out * 40
        for item in (self.jour, self.jour_sub, self.jour_en):
            if item:
                place(f, item[0], self.cx, L["jour"][2] * H + (item[1] - L["jour"][2] * H) * settle + dy,
                      scale=settle, alpha=a)

        # the reel spins inside the window card; on landing the card fades away and the prompt flies up
        # to the title slot, picking up its shadow as it leaves the card for the video
        ry = self.lay["reel_y"]
        win, top = self.window, ry - self.window.height / 2
        body_y = top + self.body_cy  # the reel's line in frame px
        # the card is there from frame 0 when the spin starts in the first second (settling like the
        # title); a later spin pops it in just before
        w_in = 1.0 + t / 0.6 if self.spin_start < 1.0 else (t - self.spin_start + 0.35) / 0.45
        w_out = ease_in_out_cubic((t - fly0) / 0.4)
        wa = ease_out_cubic(w_in) * (1 - w_out)
        if wa > 0.01:
            card = win.copy()
            if t < fly0:
                pos, speed = self.reel_pos(t)
                blur = min(22.0, speed * self.pitch / FPS * 0.35) if speed > 4 else 0.0
                layer = Image.new("RGBA", card.size, (0, 0, 0, 0))
                base = int(math.floor(pos))
                for k in range(base - 1, base + 3):
                    if k >= len(self.reel):
                        continue
                    off = (k - pos) * self.pitch
                    alpha = max(0.0, 1 - abs(off) / self.pitch * 1.1)
                    if t > self.reveal and k != 70:
                        alpha *= 1 - ease_out_cubic((t - self.reveal) / 0.3)
                    if alpha <= 0.01:
                        continue
                    block = self.big if k == 70 else self.reel_block(self.reel[k % 70])  # k < 0: the pre-spin
                    pop = 1.0
                    if k == 70 and t >= self.reveal:  # a small pop on the chime
                        x = (t - self.reveal) / 0.4
                        pop = 1 + 0.06 * math.sin(math.pi * min(1, x)) if x < 1 else 1
                    place(layer, block, card.width / 2, self.body_cy + off, scale=pop, alpha=alpha, blur=blur)
                from PIL import ImageChops
                layer.putalpha(ImageChops.multiply(layer.getchannel("A"), self.body_mask))
                card.alpha_composite(layer)
            pop_in = (0.9 + 0.1 * ease_out_back(w_in, 1.3)) if self.spin_start >= 1.0 else settle
            place(f, (card, 0, 0), self.cx, ry + (1 - ease_out_cubic(w_in)) * 30,
                  scale=pop_in * (1 - 0.05 * w_out), alpha=wa)
        if t >= fly0:
            x = ease_in_out_cubic((t - fly0) / L["fly"])
            cy = body_y + (self.title_cy - body_y) * x
            scale = 1 + (self.title_scale - 1) * x
            sh = round(min(1.0, (t - fly0) / (L["fly"] * 0.6)) * 6) / 6
            if x >= 1:  # landed: the crisp title, drawn at its own size
                place(f, self.title, self.cx, self.title_cy)
            else:
                block = self.big if sh <= 0 else text_block(self.lines, L["title_font"], self.rsize, L["white"], shadow=sh)
                place(f, block, self.cx, cy, scale=scale)
            # "exercices de spontanéité" under it for a few seconds after it lands
            fa = ease_out_cubic((t - fly1) / 0.35) * (1 - ease_out_cubic((t - fly1 - L["format_time"]) / 0.4))
            if fa > 0:
                place(f, self.format, self.cx, self.format_cy + (1 - fa) * 10, alpha=fa)

        self.draw_pictures(f, t)
        self.countdown(f, t)
        return f

    # ----- pictures -----
    def card(self, pic):
        """A picture as a rounded card with a soft shadow and its label under it."""
        key = pic["path"]
        if key in self.cards:
            return self.cards[key]
        L = self.L
        cw, ch, rad, bd = L["card_w"], L["card_h"], L["card_radius"], L["card_border"]
        src = Image.open(pic["path"]).convert("RGBA")
        if pic.get("fit") == "contain" or (src.width > src.height * 1.3 and not pic.get("focus")):
            # a logo or wide picture: whole, on a dark card
            scale = min(cw * 0.86 / src.width, ch * 0.86 / src.height)
            logo = src.resize((int(src.width * scale + 0.5), int(src.height * scale + 0.5)), Image.LANCZOS)
            im = Image.new("RGBA", (cw, ch), (20, 20, 20, 255))
            im.alpha_composite(logo, ((cw - logo.width) // 2, (ch - logo.height) // 2))
        else:
            # fill the card (crop), keeping the top of portraits (faces) in frame
            scale = max(cw / src.width, ch / src.height) * pic.get("zoom", 1.0)
            im = src.resize((int(src.width * scale + 0.5), int(src.height * scale + 0.5)), Image.LANCZOS)
            if pic.get("focus"):  # [x, y] in the picture (0–1): the crop is centred there
                fx, fy = pic["focus"]
                x0 = int(min(max(0, fx * im.width - cw / 2), im.width - cw))
                y0 = int(min(max(0, fy * im.height - ch / 2), im.height - ch))
            else:
                x0 = (im.width - cw) // 2
                y0 = int((im.height - ch) * (0.2 if src.height > src.width * 1.05 else 0.5))
            im = im.crop((x0, y0, x0 + cw, y0 + ch))
        pad = 40
        label = text_block(pic.get("label", ""), L["small_font"], L["label_size"], L["white"]) if pic.get("label") else None
        lh = (label[1] + 14) if label else 0
        out = Image.new("RGBA", (cw + 2 * bd + 2 * pad, ch + 2 * bd + 2 * pad + lh), (0, 0, 0, 0))
        mask = Image.new("L", (cw + 2 * bd, ch + 2 * bd), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, mask.width - 1, mask.height - 1), rad + bd, fill=255)
        shadow = Image.new("L", out.size, 0)
        shadow.paste(mask, (pad, pad + 6))
        shadow = shadow.filter(ImageFilter.GaussianBlur(14)).point(lambda v: int(v * 0.55))
        out.paste((0, 0, 0, 255), (0, 0), shadow)
        frame_ = Image.new("RGBA", mask.size, (255, 255, 255, 255))
        inner = Image.new("L", (cw, ch), 0)
        ImageDraw.Draw(inner).rounded_rectangle((0, 0, cw - 1, ch - 1), rad, fill=255)
        frame_.paste(im, (bd, bd), inner)
        out.alpha_composite(Image.composite(frame_, Image.new("RGBA", mask.size, (0, 0, 0, 0)), mask), (pad, pad))
        if label:
            limg = label[0]
            out.alpha_composite(limg, ((out.width - limg.width) // 2, pad + mask.height + 14 - label[2] + 4))
        self.cards[key] = out
        return out

    def draw_pictures(self, f, t):
        """Each picture pops in at "at" and leaves after "seconds". One that arrives while another is up
        lands on top of it, offset (the actor who replaced the first, say), and the first dims."""
        L = self.L
        shown = [p for p in self.pictures if p["at"] - 0.05 <= t <= p["at"] + p["seconds"] + 0.35]
        if not shown:
            return
        shown.sort(key=lambda p: p["at"])
        pad = 40  # the card image's shadow margin
        ink_w = max(self.card(p).width for p in shown) - 2 * pad + L["card_stack"][0] * (len(shown) - 1)
        ink_h = max(self.card(p).height for p in shown) - 2 * pad + L["card_stack"][1] * (len(shown) - 1)
        (cx0, cy0), fit = self.picture_slot(ink_w, ink_h)
        # the stack's centre is the slot's centre
        cx0 -= L["card_stack"][0] * (len(shown) - 1) * fit / 2
        cy0 -= L["card_stack"][1] * (len(shown) - 1) * fit / 2
        for i, p in enumerate(shown):
            card = self.card(p)
            a_in = (t - p["at"]) / 0.4
            a_out = (t - (p["at"] + p["seconds"])) / 0.3
            scale = (0.82 + 0.18 * ease_out_back(a_in, 1.6)) * (1 - 0.08 * ease_out_cubic(a_out)) * fit
            alpha = ease_out_cubic(a_in) * (1 - ease_out_cubic(a_out))
            if i < len(shown) - 1:  # covered by a newer card
                alpha *= 1 - 0.35 * ease_out_cubic((t - shown[i + 1]["at"]) / 0.4)
            dx, dy = L["card_stack"][0] * i * fit, L["card_stack"][1] * i * fit
            tilt = (-L["card_tilt"] if i % 2 == 0 else L["card_tilt"]) * (0.4 + 0.6 * ease_out_cubic(a_in))
            img = card.rotate(tilt, resample=Image.BICUBIC, expand=True)
            if abs(scale - 1) > 0.003:
                img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.LANCZOS)
            if alpha < 0.997:
                img = img.copy()
                img.putalpha(img.getchannel("A").point(lambda v, a=alpha: int(v * a)))
            slide = (1 - ease_out_cubic(a_in)) * -40
            f.alpha_composite(img, (int(cx0 + dx + slide - img.width / 2), int(cy0 + dy - img.height / 2)))

    def picture_slot(self, ink_w, ink_h):
        """Where a card (ink_w x ink_h px) goes and how much it shrinks: left of his face above the
        timer ring if it fits there nearly whole, else right of his face if that fits it bigger."""
        L, (fl, ft, fr, fb) = self.L, self.face
        g = L["card_gap"]
        top = max(self.title_cy + self.title[1] / 2, self.format_cy + L["format"][1] / 2) + g
        rcx, rcy = self.lay["ring"]
        slots = {
            "left": (L["safe"]["left"] * W, top, (fl - L["card_head_gap"]) * W, rcy - L["ring_r"] - L["ring_w"] - g),
            "right": ((fr + L["card_head_gap"]) * W, top, W - 36, L["card_right_bottom"] * H),
        }
        fits = {k: min(1.0, (x1 - x0) / ink_w, (y1 - y0) / ink_h) for k, (x0, y0, x1, y1) in slots.items()}
        side = "left" if fits["left"] >= L["card_left_min"] or fits["left"] >= fits["right"] else "right"
        x0, y0, x1, y1 = slots[side]
        fit = max(0.3, fits[side])
        return ((x0 + x1) / 2, y0 + ink_h * fit / 2), fit

    # ----- countdown -----
    def colour(self, left):
        L = self.L
        def mix(a, b, x):
            x = min(1, max(0, x))
            return tuple(int(a[i] + (b[i] - a[i]) * x) for i in range(3))
        if left > 30:
            return mix(L["green"], L["amber"], (35 - left) / 5) if left < 35 else L["green"]
        if left > L["panic"]:
            return mix(L["amber"], L["red"], (17 - left) / 7) if left < 17 else L["amber"]
        return L["red"]

    def countdown(self, f, t):
        L = self.L
        t0, t1 = self.timer_start, self.timer_end
        total = t1 - t0
        if t < t0 - 0.35 or t > t1 + 0.9:
            return
        left = max(0.0, t1 - t)
        secs = min(int(round(total)), math.ceil(left - 1e-6))
        col = self.colour(left)
        cx, cy = self.lay["ring"]
        r, w = L["ring_r"], L["ring_w"]
        # entrance / exit
        s_in = ease_out_back((t - (t0 - 0.35)) / 0.45)
        s_out = 1 - ease_in_out_cubic((t - (t1 + 0.45)) / 0.4)
        scale = max(0.0, s_in * s_out)
        if scale <= 0.01:
            return
        # last seconds: the whole ring beats with each second, and shakes at the very end
        beat = 0.0
        if 0 < left <= L["panic"]:
            since = 1 - (left % 1) if left % 1 else 0.0  # seconds since the number changed
            beat = math.exp(-since * 7)
        scale *= 1 + 0.07 * beat
        if 0 < left <= L["shake"]:
            amp = 3 + 5 * (1 - left / L["shake"])
            cx += amp * math.sin(t * 61)
            cy += amp * 0.6 * math.sin(t * 47 + 1)
        # red flush at the frame edges in the panic seconds, and once more at zero
        if left <= L["panic"]:
            since_beat = (1 - (left % 1)) if left > 0 else (t - t1)
            strength = L["vignette"] * (0.55 + 0.45 * (1 - left / L["panic"])) * math.exp(-since_beat * 3.2)
            if left == 0:
                strength = L["vignette"] * 1.4 * math.exp(-(t - t1) * 3.0)
            if strength > 0.01:
                f.alpha_composite(vignette(L["red"], strength))
        # the ring itself (drawn at 2x, then scaled down: smooth edges)
        S = 2
        size = int((r + w + 60) * 2 * S)
        ring = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(ring)
        c = size / 2
        R = r * S
        d.ellipse((c - R - w * S * 1.2, c - R - w * S * 1.2, c + R + w * S * 1.2, c + R + w * S * 1.2),
                  fill=(0, 0, 0, 105))
        d.arc((c - R, c - R, c + R, c + R), 0, 360, fill=(255, 255, 255, 70), width=w * S)
        frac = left / total
        if frac > 0.001:
            d.arc((c - R, c - R, c + R, c + R), -90, -90 + 360 * frac, fill=col + (255,), width=w * S)
            # round cap at the moving end
            ang = math.radians(-90 + 360 * frac)
            ex, ey = c + (R - w * S / 2) * math.cos(ang), c + (R - w * S / 2) * math.sin(ang)
            d.ellipse((ex - w * S / 2, ey - w * S / 2, ex + w * S / 2, ey + w * S / 2), fill=col + (255,))
        # a pulse every 15 s: a ring that grows and fades, so passing time is felt
        since_mark = None
        for m in range(L["pulse_every"], int(total), L["pulse_every"]):
            at = t1 - m
            if 0 <= t - at < 0.8:
                since_mark = t - at
        if since_mark is not None:
            g = ease_out_cubic(since_mark / 0.8)
            RR = R + (R * 0.55) * g
            d.ellipse((c - RR, c - RR, c + RR, c + RR), outline=col + (int(200 * (1 - g)),), width=int(5 * S))
        ring = ring.resize((size // S, size // S), Image.LANCZOS)
        # the number
        num = text_block(str(secs), self.L["title_font"], 74, (255, 255, 255), shadow=False)
        nscale = 1.0
        if 0 < left <= L["panic"]:
            since = 1 - (left % 1) if left % 1 else 0.0
            nscale = 1 + 0.28 * math.exp(-since * 9)
        place(ring, num, ring.width / 2, ring.width / 2 + 3, scale=nscale,
              alpha=1.0 if left > 0 else max(0.0, 1 - (t - t1) * 3))
        if scale != 1:
            n = max(1, int(ring.width * scale))
            ring = ring.resize((n, n), Image.LANCZOS)
        f.alpha_composite(ring, (int(cx - ring.width / 2), int(cy - ring.height / 2)))


@lru_cache(maxsize=8)
def _vignette_mask():
    small = Image.new("L", (W // 8, H // 8))
    px = small.load()
    for y in range(small.height):
        for x in range(small.width):
            dx = (x / small.width - 0.5) * 2
            dy = (y / small.height - 0.5) * 2
            e = max(abs(dx) ** 4 + abs(dy) ** 4, 0) ** 0.25
            px[x, y] = int(255 * min(1, max(0, (e - 0.55) / 0.45)) ** 1.6)
    return small.resize((W, H), Image.BILINEAR)


def vignette(colour, strength):
    m = _vignette_mask().point(lambda v: int(v * min(1, strength)))
    img = Image.new("RGBA", (W, H), colour + (0,))
    img.putalpha(m)
    return img


def render(scene: Scene, out: Path, ffmpeg: Path, until=None):
    """Write the overlay as HEVC with alpha (what Edits reads), the length of the video."""
    out.parent.mkdir(parents=True, exist_ok=True)
    n = int(math.ceil((until or scene.length) * FPS))
    proc = subprocess.Popen([str(ffmpeg), "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba",
                             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "hevc_videotoolbox",
                             "-alpha_quality", "0.85", "-b:v", "8M", "-g", str(FPS), "-tag:v", "hvc1", "-pix_fmt", "bgra",
                             "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                             str(out)], stdin=subprocess.PIPE)
    last_key, last_bytes = None, None
    for i in range(n):
        t = i / FPS
        # frames where nothing moves (the title held, before the timer) are reused
        busy = any(p["at"] - 0.1 <= t <= p["at"] + p["seconds"] + 0.4 for p in scene.pictures)
        still = not busy and (
            scene.reveal + scene.hold + NO_LAPTOP["fly"] + NO_LAPTOP["format_time"] + 0.5 < t < scene.timer_start - 0.4
            or t > scene.timer_end + 1.0)
        key = ("still", t < scene.timer_start, sum(p["at"] < t for p in scene.pictures)) if still else None
        if key is not None and key == last_key:
            proc.stdin.write(last_bytes)
            continue
        data = scene.frame(t).tobytes()
        proc.stdin.write(data)
        last_key, last_bytes = key, data
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg failed writing the overlay")
    return out
