"""Rapid-fire videos ("Questions rapides", from Jour 118): a series inside the daily series.

He runs Parlons' Questions rapides (10 s per question, a 740 Hz beep as each question appears, a
clock tick every second) and doesn't read the questions out: he screenshots the session's history
instead. `video-content/rapid fire/plan.json` lists each clip's questions in order, with English;
this finds when each one appeared (the beeps, on Parlons' 10.04 s grid) and builds an Edits project:

  - the clip with the top of the room blurred (edits.blur_top), from 3 s before the first
    question: over the app's countdown, a fast roulette with a brief slow-down (the app's own clicks
    and landing chime from sounds/roulette-full.wav, in place of the clip's audio) lands on
    question 1 on its beep
  - one transparent layer (like overlay.py's): the heading "Questions rapides" at the top, a slow
    marquee under it ("Jour N de publications…"), the question in the roulette's Mac-style window
    in the lower third with its English under it (no card since his pick, RAPID["card"]), and a 10 s ring left of his face with "3/7" under
    it, turning red with the red edge flush in the last seconds
  - zooms: a punch on each new question, framings alternating between questions
  - his answers as the normal series' captions: Edits' French auto-captions under the question,
    cross-checked, English added with `english` (as for a normal video)

A question he stopped the recording in (its 10 s not up when the clip ends) is left out: it came up
again in a later session.

    npm run tiktok -- rapid IMG_3125 --day 118 [--number 1]
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw

import overlay as ov
from overlay import W, H, FPS, ease_out_cubic, ease_in_out_cubic, ease_out_back, place, text_block, wrap, font
import tiktok as t

RF = t.CONTENT / "rapid fire"
STEP = 10.04          # Parlons' 10 s per question, as measured between beeps

RAPID = {
    "heading": ("Puis-je répondre en 10 secondes ?", 76, 0.150),
    "heading_sub": ("Can I answer in French in 10 seconds?", 40, 0.200),
    "marquee": ("Jour {day} de publications jusqu'à ce que je parle couramment français   ·   "
                "Day {day} of posting till I speak French fluently   ·   ", 32, 0.243),
    "marquee_speed": 70,          # px per second, right to left
    "marquee_band": 0.30,         # darkness of the band behind it
    "q_size": 52, "q_min": 38, "q_lines": 3, "wrap": 860,
    "en_size": 36, "en_lines": 2,
    "q_en_colour": (178, 178, 186),   # the question's English in the card
    "q_en_colour_bare": (226, 226, 232),
    "bare_scrim": (0.50, 0.90, 0.55), # no card: a soft dark fade behind the lower third (from, to, darkest)
    "caption_top_max": 0.75,          # his captions start no lower than this (Jour 119's 0.746 was fine)
    "caption_gap": 0.022,             # his captions start this far under the longest question block
    "card": False,                    # his pick (2026-12-15): no window, the text on the video over a soft fade
    "window_title": "questions rapides · 10 secondes",
    "ring_r": 86, "ring_w": 14,
    "panic": 3.0, "shake": 2.0,
    # the opening spin: the video starts this long before the first question (the app's 3 s
    # countdown) and a reel of questions lands on question 1 at its beep (0: none). From Jour 121 it
    # whirls fast for most of it with only a brief slow-down (his idea: the fast part is the
    # intriguing one; the app's own spin spends most of its 4.7 s slowing down)
    "spin": 3.0, "reel_step": 70,
    "fast_gap": 0.022,            # seconds between reel items while it whirls (the app's is ~0.016)
    "tail_gaps": (0.045, 0.06, 0.08, 0.105, 0.135, 0.17),   # the brief slow-down into the landing
    # the app's real spin, from a normal take (IMG_3136): its clicks are re-laid on the reel's ticks
    "roulette_sound": Path(__file__).parent / "sounds" / "roulette-full.wav",
    "roulette_spin": 0.30, "roulette_landing": 5.00,   # seconds into that file
    # the red edges in the last seconds: strong enough to read on the bright wall and the desk, not
    # only where the dark fades are (overlay.py's 0.30 vanished there), and a thicker border
    "flush": 0.85, "flush_from": 0.42,
    "count_size": 36,
}


# ----- when each question appeared -----
def beeps(clip: Path):
    """Times of Parlons' question beeps (740 Hz, 0.11 s) that stand clear of his voice."""
    x = t_audio(clip)
    sr, hop, n = 16000, 160, 1024
    frames = np.lib.stride_tricks.sliding_window_view(x, n)[::hop] * np.hanning(n)
    spec = np.abs(np.fft.rfft(frames, axis=1))
    i = int(round(740 / (sr / n)))
    near = np.r_[i - 12:i - 4, i + 5:i + 13]
    ratio = spec[:, i - 1:i + 2].max(1) / (np.median(spec[:, near], 1) + 1e-6)
    sustained = np.convolve(ratio > 6, np.ones(6), "same") >= 5
    out, last = [], -9.0
    for k in np.where(sustained)[0]:
        s = k * hop / sr
        if s - last > 3:
            out.append(round(float(s), 2))
        last = s if s - last > 3 else last
    # his voice can hit 740 Hz too ("Rien" in IMG_3126 at 32.6 s): Parlons' beeps sit on the 10.04 s
    # grid, so keep the ones that agree with the most others and drop the rest
    def on(a, b):
        return abs((b - a) / STEP - round((b - a) / STEP)) * STEP < 0.35
    if out:
        anchor = max(out, key=lambda a: sum(on(a, b) for b in out))
        dropped = [b for b in out if not on(anchor, b)]
        if dropped:
            print(f"    off the beep grid, taken as his voice: {dropped}")
        out = [b for b in out if on(anchor, b)]
    return out, len(x) / sr


def t_audio(clip):
    import subprocess
    raw = subprocess.run([str(t.FFMPEG), "-v", "error", "-i", str(clip), "-ac", "1", "-ar", "16000",
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def question_times(clip: Path, count: int):
    """`count` start times: the clear beeps, with the ones his voice covered filled in on the 10.04 s
    grid (first where a gap is a whole number of steps, then any gap longer than a step)."""
    found, dur = beeps(clip)
    times = list(found)
    def fill(strict):
        for a, b in zip(list(times), list(times)[1:]):
            if len(times) >= count:
                return
            n = (b - a) / STEP
            if (strict and round(n) >= 2 and abs(n - round(n)) * STEP < 0.35) or (not strict and n > 1.1):
                k = 1
                while a + k * STEP < b - 0.6 and len(times) < count:
                    times.append(round(a + k * STEP, 2))
                    k += 1
            times.sort()
    fill(True)
    fill(False)
    while len(times) < count and times[-1] + STEP < dur - 0.5:
        times.append(round(times[-1] + STEP, 2))
    if len(times) != count:
        sys.exit(f"{clip.name}: found {len(times)} questions, the plan lists {count}: check the beeps {found}")
    return times, dur


# ----- the layer -----
class RapidScene:
    def __init__(self, questions, day, length, face):
        """questions: [{"fr", "en", "start", "end"}] in video seconds."""
        self.R, self.L = RAPID, ov.NO_LAPTOP
        self.qs, self.length, self.face = questions, length, face
        R, L = self.R, self.L
        self.cx = W / 2
        hsize = ov.fit_size(R["heading"][0], L["title_font"], R["heading"][1], 0.86 * W, 1, 40)
        self.heading = text_block(R["heading"][0], L["title_font"], hsize, L["white"])
        self.sub = text_block(R["heading_sub"][0], L["title_font"], R["heading_sub"][1], L["white"])
        txt, size, _ = R["marquee"]
        self.marquee = text_block(txt.format(day=day), L["small_font"], size, (235, 235, 235), shadow=False)
        # every question set once: French in the window's type, its English under it
        self.card_on = R["card"]
        size = min(ov.fit_size(ov.french_spacing(q["fr"]), L["title_font"], R["q_size"], R["wrap"], R["q_lines"], R["q_min"])
                   for q in questions)
        # a long question (3 lines and its English) would push his captions down into TikTok's
        # buttons: set the questions smaller until the captions start high enough
        while True:
            self._layout(questions, size, face, day)
            if self.caption_top <= R["caption_top_max"] or size <= R["q_min"]:
                break
            size -= 2

    def _layout(self, questions, size, face, day):
        R, L = self.R, self.L
        sh = not self.card_on  # no card: the text needs its shadow on the video
        qen_col = R["q_en_colour"] if self.card_on else R["q_en_colour_bare"]
        self.blocks = []
        for q in questions:
            fr = "\n".join(wrap(ov.french_spacing(q["fr"]), font(L["title_font"], size), R["wrap"]))
            en = "\n".join(wrap(q["en"], font(L["small_font"], R["en_size"]), R["wrap"]))
            self.blocks.append((text_block(fr, L["title_font"], size, L["white"], shadow=sh),
                                text_block(en, L["small_font"], R["en_size"], qen_col, shadow=sh)))
        # the opening reel: other questions of the series, then question 1
        self.reel = []
        if questions[0]["start"] > 0.8:
            import random
            pool = [q["fr"] for qs_ in json.loads((RF / "plan.json").read_text()).values() if isinstance(qs_, list) for q in qs_
                    if q["fr"] != questions[0]["fr"]]
            pool = list(dict.fromkeys(pool))  # a session restarts on the question the last one ended on
            random.Random(day).shuffle(pool)
            n_items = len(reel_ticks(questions[0]["start"]))
            for txt in (pool * (n_items // max(1, len(pool)) + 1))[:n_items]:
                fr = "\n".join(wrap(ov.french_spacing(txt), font(L["title_font"], size), R["wrap"]))
                self.reel.append(text_block(fr, L["title_font"], size, L["white"], shadow=sh))
            self.reel.append(self.blocks[0][0])
        self.ans_h = 0
        self.body_h = max(f[1] + 22 + e[1] for f, e in self.blocks)
        self.window, self.body_mask, self.body_cy = self._window()
        self.scrim = ov.Scene._scrim(self)
        # the card sits under his chin, in the lower third (as the roulette's does)
        left, top, right, bottom = face
        card_h = self.window.height - 2 * 44
        # the question's block starts just under his beard (where a normal video's captions start), so
        # his captions can follow under it still well clear of the app's buttons
        import edits
        top_y = max(0.50, bottom + edits.NO_LAPTOP_LOOK["beard"]) * H
        self.card_y = top_y + card_h / 2
        r = R["ring_r"]
        rx = max(L["safe"]["left"] * W + r + 14, (left - L["ring_gap_left_of_face"]) * W - r)
        # the ring level with his face, its "3/7" under it, both clear of the card's top edge
        card_top = self.card_y - card_h / 2
        below = r + R["ring_w"] * 1.2 + 14 + R["count_size"] + 24
        self.ring_xy = (min(rx, 0.24 * W), min((top + bottom) / 2 * H, card_top - 18 - below))
        # Edits' captions of his answers go under the question block (the longest question's bottom)
        self.caption_top = (self.card_y + self.body_h / 2) / H + R["caption_gap"]

    def _window(self):
        """The roulette's window card, titled for this series, its body sized to the longest question."""
        saved = dict(self.L["window"])
        self.L["window"]["title"] = self.R["window_title"]
        self.body_text_h = self.body_h
        try:
            return ov.Scene._window(self)
        finally:
            self.L["window"].clear()
            self.L["window"].update(saved)

    def current(self, t):
        k = max([i for i, q in enumerate(self.qs) if q["start"] <= t + 1e-6] or [0])
        return k

    def frame(self, t):
        R, L = self.R, self.L
        f = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        f.alpha_composite(self.scrim)
        if not self.card_on:
            f.alpha_composite(self.bare_scrim())
        self.draw_flush(f, t)
        settle = 1 + 0.06 * (1 - ease_out_cubic(t / 0.6))
        place(f, self.heading, self.cx, R["heading"][2] * H, scale=settle)
        place(f, self.sub, self.cx, R["heading_sub"][2] * H, scale=settle)
        self.draw_marquee(f, t)
        self.draw_card(f, t, settle)
        if not (self.reel and t < self.qs[0]["start"]):
            self.draw_ring(f, t)
        return f

    def draw_marquee(self, f, t):
        R = self.R
        img = self.marquee[0]
        y = R["marquee"][2] * H
        band_h = int(R["marquee"][1] * 1.7)
        band = Image.new("RGBA", (W, band_h), (0, 0, 0, int(255 * R["marquee_band"])))
        f.alpha_composite(band, (0, int(y - band_h / 2)))
        step = img.width - 2 * self.marquee[2]  # the text's own width, without its padding
        x = -((t * R["marquee_speed"]) % step) - self.marquee[2]
        while x < W:
            f.alpha_composite(img, (int(x), int(y - img.height / 2)))
            x += step

    def reel_y(self):
        fr, en = self.blocks[0]
        return -(fr[1] + 22 + en[1] + self.ans_h) / 2 + fr[1] / 2

    def draw_reel(self, layer, cx, cy, t):
        """Questions roll up through the question's place, fast then slowing, and land on question 1
        at its beep (the countdown ticks under it)."""
        n = len(self.reel) - 1
        # on reel_ticks (the roulette's clicks are laid on the same ticks), landing on the beep
        spin = self.qs[0]["start"]
        times = (reel_ticks(spin) + [spin])[:n + 1]
        k = max(i for i, x in enumerate(times) if x <= t)
        slide = min(0.07, 0.9 * ((times[k + 1] if k + 1 < len(times) else spin + 1) - times[k]))
        frac = ease_out_cubic(min(1.0, (t - times[k]) / slide))
        y0 = cy + self.reel_y()
        step = self.R["reel_step"]
        # the item leaving goes up and out, the new one rises into place
        if k > 0 and frac < 1:
            place(layer, self.reel[k - 1], cx, y0 - frac * step, alpha=(1 - frac) * 0.8)
        place(layer, self.reel[k], cx, y0 + (1 - frac) * step, alpha=frac if k > 0 else 1.0)

    def bare_scrim(self):
        if getattr(self, "_bare", None) is None:
            a, b, dark = self.R["bare_scrim"]
            col = Image.new("L", (1, H), 0)
            for y in range(int(a * H), int(b * H)):
                x = (y / H - a) / (b - a)
                col.putpixel((0, y), int(255 * dark * math.sin(math.pi * x) ** 1.2))
            self._bare = Image.new("RGBA", (W, H), (0, 0, 0, 255))
            self._bare.putalpha(col.resize((W, H)))
        return self._bare

    def draw_card(self, f, t, settle):
        R = self.R
        k = self.current(t)
        if self.card_on:
            card = self.window.copy()
            layer = Image.new("RGBA", card.size, (0, 0, 0, 0))
            cx, cy = card.width / 2, self.body_cy
        else:
            layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            cx, cy = self.cx, self.card_y
        if self.reel and t < self.qs[0]["start"]:
            self.draw_reel(layer, cx, cy, t)
        for i in (k - 1, k):
            if i < 0 or (self.reel and t < self.qs[0]["start"]):
                continue
            since = t - self.qs[k]["start"]
            if i == k:  # the new question slides up into place with a small overshoot, once the old one is gone
                x = ease_out_back((since - 0.12) / 0.34, 1.3) if k > 0 else 1.0
                off, alpha = (1 - x) * 70, min(1.0, max(0.0, (since - 0.12) / 0.14)) if k > 0 else 1.0
            else:       # the old one leaves upwards, quickly
                x = ease_out_cubic(since / 0.14)
                off, alpha = -x * 50, 1 - x
            if alpha <= 0.01:
                continue
            fr, en = self.blocks[i]
            total = fr[1] + 22 + en[1] + self.ans_h
            top = cy - total / 2 + off
            pop, en_a = 1.0, alpha
            if i == 0 and self.reel and since < 0.4:  # landed: a small pop, its English fades in
                pop = 1 + 0.07 * math.sin(math.pi * min(1.0, since / 0.4))
                en_a = alpha * min(1.0, since / 0.25)
            place(layer, fr, cx, top + fr[1] / 2, alpha=alpha, scale=pop)
            place(layer, en, cx, top + fr[1] + 22 + en[1] / 2, alpha=en_a)
        if not self.card_on:
            f.alpha_composite(layer)
            return
        layer.putalpha(ImageChops.multiply(layer.getchannel("A"), self.body_mask))
        card.alpha_composite(layer)
        pop = 1.0
        since = t - self.qs[k]["start"]
        if k > 0 and since < 0.35:
            pop = 1 + 0.025 * math.sin(math.pi * since / 0.35)
        place(f, (card, 0, 0), self.cx, self.card_y, scale=pop * settle)

    def draw_flush(self, f, t):
        """The red edges in a question's last seconds, under the text and the ring: a pulse each
        second that never quite fades out between beats."""
        R = self.R
        q = self.qs[self.current(t)]
        left = max(0.0, q["start"] + STEP - t)
        if left > R["panic"] or t >= q["end"] + 0.05:
            return
        since = 1 - (left % 1) if left % 1 else 0.0
        strength = R["flush"] * (0.6 + 0.4 * (1 - left / R["panic"])) * (0.35 + 0.65 * math.exp(-since * 3.2))
        if strength > 0.01:
            f.alpha_composite(red_edges(self.L["red"], strength))

    def draw_ring(self, f, t):
        R, L = self.R, self.L
        k = self.current(t)
        q = self.qs[k]
        t0, t1 = q["start"], q["start"] + STEP
        total = STEP
        left = max(0.0, t1 - t)
        secs = min(10, math.ceil(left - 1e-6))
        refill = ease_out_cubic((t - t0) / 0.3) if k > 0 else 1.0
        frac = (left / total) * refill
        col = self.colour(left)
        cx, cy = self.ring_xy
        r, w = R["ring_r"], R["ring_w"]
        scale = 1.0
        since = 1 - (left % 1) if left % 1 else 0.0
        if 0 < left <= R["panic"]:
            scale *= 1 + 0.07 * math.exp(-since * 7)
        if (k > 0 or self.reel) and t - t0 < 0.4:  # a pop as the next question comes in
            scale *= 1 + 0.08 * math.sin(math.pi * (t - t0) / 0.4)
        if 0 < left <= R["shake"]:
            amp = 3 + 4 * (1 - left / R["shake"])
            cx += amp * math.sin(t * 61)
            cy += amp * 0.6 * math.sin(t * 47 + 1)
        S = 2
        size = int((r + w + 40) * 2 * S)
        ring = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(ring)
        c, Rr = size / 2, r * S
        d.ellipse((c - Rr - w * S * 1.2,) * 2 + (c + Rr + w * S * 1.2,) * 2, fill=(0, 0, 0, 105))
        d.arc((c - Rr, c - Rr, c + Rr, c + Rr), 0, 360, fill=(255, 255, 255, 70), width=w * S)
        if frac > 0.001:
            d.arc((c - Rr, c - Rr, c + Rr, c + Rr), -90, -90 + 360 * frac, fill=col + (255,), width=w * S)
            ang = math.radians(-90 + 360 * frac)
            ex, ey = c + (Rr - w * S / 2) * math.cos(ang), c + (Rr - w * S / 2) * math.sin(ang)
            d.ellipse((ex - w * S / 2, ey - w * S / 2, ex + w * S / 2, ey + w * S / 2), fill=col + (255,))
        ring = ring.resize((size // S, size // S), Image.LANCZOS)
        num = text_block(str(max(secs, 0)), L["title_font"], 66, (255, 255, 255), shadow=False)
        nscale = 1 + 0.28 * math.exp(-since * 9) if 0 < left <= R["panic"] else 1.0
        place(ring, num, ring.width / 2, ring.width / 2 + 3, scale=nscale)
        if abs(scale - 1) > 0.002:
            n = int(ring.width * scale)
            ring = ring.resize((n, n), Image.LANCZOS)
        f.alpha_composite(ring, (int(cx - ring.width / 2), int(cy - ring.height / 2)))
        # "3/7" in a dark pill under the ring
        cnt = text_block(f"{k + 1}/{len(self.qs)}", L["small_font"], R["count_size"], L["white"], shadow=False)
        img = cnt[0]
        pw, ph = img.width - 2 * cnt[2] + 36, cnt[1] + 16
        pill = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        ImageDraw.Draw(pill).rounded_rectangle((0, 0, pw - 1, ph - 1), ph // 2, fill=(0, 0, 0, 125))
        py = self.ring_xy[1] + r + w * 1.2 + 14 + ph / 2
        place(f, (pill, 0, 0), self.ring_xy[0], py)
        place(f, cnt, self.ring_xy[0], py)

    def colour(self, left):
        L = self.L
        mix = lambda a, b, x: tuple(int(a[i] + (b[i] - a[i]) * min(1, max(0, x))) for i in range(3))
        if left > 6:
            return mix(L["green"], L["amber"], (7 - left)) if left < 7 else L["green"]
        if left > self.R["panic"]:
            return mix(L["amber"], L["red"], (4 - left)) if left < 4 else L["amber"]
        return L["red"]


_EDGES = {}


def red_edges(colour, strength):
    """A red border all round the frame (rounded-square falloff from flush_from to the edge)."""
    if "mask" not in _EDGES:
        small = Image.new("L", (W // 8, H // 8))
        px, k0 = small.load(), RAPID["flush_from"]
        for y in range(small.height):
            for x in range(small.width):
                dx, dy = abs(x / small.width - 0.5) * 2, abs(y / small.height - 0.5) * 2
                e = (dx ** 4 + dy ** 4) ** 0.25
                px[x, y] = int(255 * min(1.0, max(0.0, (e - k0) / (1 - k0))) ** 1.5)
        _EDGES["mask"] = small.resize((W, H), Image.BILINEAR)
    img = Image.new("RGBA", (W, H), colour + (0,))
    img.putalpha(_EDGES["mask"].point(lambda v: int(v * min(1.0, strength))))
    return img


def render(scene: RapidScene, out: Path):
    import subprocess
    out.parent.mkdir(parents=True, exist_ok=True)
    n = int(math.ceil(scene.length * FPS))
    proc = subprocess.Popen([str(t.FFMPEG), "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba",
                             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "hevc_videotoolbox",
                             "-alpha_quality", "1", "-b:v", "24M", "-g", str(FPS), "-tag:v", "hvc1", "-pix_fmt", "bgra",
                             "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                             str(out)], stdin=subprocess.PIPE)
    for i in range(n):
        proc.stdin.write(scene.frame(i / FPS).tobytes())
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg failed writing the rapid-fire overlay")
    return out


# ----- the edit -----
def plan_for(clip_name):
    plan = json.loads((RF / "plan.json").read_text())
    if clip_name not in plan:
        sys.exit(f"{clip_name} isn't in {RF / 'plan.json'}")
    return plan[clip_name]


def timeline(clip: Path, qs):
    """Video timeline: start just before the first beep; questions in video seconds; the last one
    dropped if the clip stops before its 10 s are up."""
    times, dur = question_times(clip, len(qs))
    start = max(0.0, times[0] - max(0.12, RAPID["spin"]))
    keep = list(zip(qs, times))
    if times[-1] + STEP > dur - 0.3 and len(keep) > 1:
        keep = keep[:-1]
        end = times[-1] - 0.08          # before the dropped question's beep
    else:
        end = min(dur, times[-1] + STEP + 0.8)
    out = []
    for i, (q, s) in enumerate(keep):
        e_ = keep[i + 1][1] if i + 1 < len(keep) else s + STEP
        out.append({"fr": q["fr"], "en": q["en"], "start": round(s - start, 3), "end": round(e_ - start, 3)})
    return start, end, out


def zoom_keys(qs, length):
    """A punch on each new question; framings alternate between questions with a slow drift."""
    keys = [(0.0, 1.16, "easeOutCubic"), (0.8, 1.0, "linear")]
    for i, q in enumerate(qs):
        lvl = (1.0, 1.08)[i % 2]
        s, e_ = q["start"], min(q["end"], length)
        if i > 0:
            keys.append((round(s, 3), keys[-1][1], "easeOutCubic"))
            keys.append((round(s + 0.18, 3), round(lvl + 0.06, 4), "easeInOutSine"))
            keys.append((round(s + 0.6, 3), lvl, "linear"))
        elif s > 1.0:  # after the spin: a slow push, then a punch as it lands
            keys.append((round(s - 0.02, 3), 1.05, "linear"))
            keys.append((round(s + 0.18, 3), 1.12, "easeOutCubic"))
            keys.append((round(s + 0.6, 3), lvl, "easeInOutSine"))
        elif keys[-1][0] < s + 0.6:
            keys.append((round(max(0.8, s + 0.6), 3), lvl, "linear"))
        keys.append((round(max(keys[-1][0] + 0.2, e_ - 0.05), 3), round(lvl + 0.03, 4), "linear"))
    last = round(length - 0.02, 3)
    return [(min(a, last), b, c) for a, b, c in keys if a <= last + 0.05]


def reel_ticks(spin):
    """When each reel item comes up, from 0 (the video's first frame) to just before `spin`, the
    landing: every RAPID["fast_gap"] s, then the brief slow-down of RAPID["tail_gaps"]."""
    R = RAPID
    tail = list(R["tail_gaps"])
    if sum(tail) > 0.4 * spin:  # a short opening (an early first beep): a shorter slow-down
        tail = [g * 0.4 * spin / sum(tail) for g in tail]
    fast_end = spin - sum(tail)
    ticks = [round(i * R["fast_gap"], 4) for i in range(int(fast_end / R["fast_gap"]))]
    acc = fast_end
    for g in tail:
        ticks.append(round(acc, 4))
        acc += g
    return ticks


def roulette_track(spin: float, out: Path) -> Path:
    """The roulette's sound for a `spin` s reel: the app's own clicks (sounds/roulette-full.wav, its
    fast ones for the whirl, its last ones for the slow-down) laid on reel_ticks, then its landing
    chime at `spin`."""
    import subprocess
    import wave
    R = RAPID
    raw = subprocess.run([str(t.FFMPEG), "-v", "error", "-i", str(R["roulette_sound"]), "-ac", "2", "-ar", "48000",
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    sr = 48000
    x = np.frombuffer(raw, np.float32).reshape(-1, 2)
    # the clicks in the recording: onsets of the high-passed level, between the spin and the landing
    hp = np.abs(np.diff(x.mean(1), prepend=0))
    hop = 96
    env = np.sqrt(np.convolve(hp ** 2, np.ones(hop) / hop, "same"))[::hop]
    thr = np.median(env) * 4
    onsets, last = [], -1.0
    for i in range(1, len(env)):
        s_ = i * hop / sr
        if env[i] > thr >= env[i - 1] and s_ - last > 0.012 and R["roulette_spin"] <= s_ < R["roulette_landing"] - 0.1:
            onsets.append(s_)
            last = s_
    gaps = np.diff(onsets)
    fast = [o for o, g in zip(onsets, gaps) if g < 0.03] or onsets[:20]
    ticks = reel_ticks(spin)
    n_tail = len(R["tail_gaps"])
    slow = onsets[-n_tail:] if n_tail else []
    land = R["roulette_landing"] - 0.03
    chime = x[int(land * sr):]
    y = np.zeros((int((spin + 0.0) * sr) + len(chime), 2), np.float32)
    def lay(src_at, dst_at, length):
        a, n = int(src_at * sr), int(length * sr)
        seg = x[a:a + n].copy()
        f = min(len(seg) // 4, int(0.0015 * sr))
        if f:
            ramp = np.linspace(0, 1, f)[:, None]
            seg[:f] *= ramp
            seg[-f:] *= ramp[::-1]
        b = int(dst_at * sr)
        y[b:b + len(seg)] += seg[:len(y) - b]
    nexts = ticks[1:] + [spin]
    for j, (tk, nx) in enumerate(zip(ticks, nexts)):
        tail_j = j - (len(ticks) - n_tail)
        if tail_j >= 0 and slow:
            lay(slow[tail_j] - 0.003, tk, min(nx - tk, 0.15))
        else:
            lay(fast[j % len(fast)] - 0.003, tk, min(nx - tk, 0.03))
    b = int((spin - 0.03) * sr)
    y[b:b + len(chime)] += chime[:len(y) - b]
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
    return out


def with_roulette_sound(src: Path, landing: float, spin: float) -> Path:
    """The clip (blurred) with its audio replaced by the roulette's until just after the first beep
    (`landing`, clip seconds): the normal series' last clicks and landing chime, then his room again.
    The video is copied, not re-encoded."""
    import subprocess
    R = RAPID
    out = src.with_name(f"{src.stem}-fast-roulette-{landing:.2f}-{spin:.2f}.mov")
    if out.exists():
        return out
    track = roulette_track(spin, out.with_suffix(".wav"))
    back = landing + 0.10
    delay = max(0, int((landing - spin) * 1000))
    graph = (f"[0:a]aformat=channel_layouts=stereo,volume='if(lt(t,{back:.3f}),0,min(1,(t-{back:.3f})/0.05))':eval=frame[room];"
             f"[1:a]aformat=channel_layouts=stereo,adelay={delay}|{delay}[spin];"
             f"[room][spin]amix=inputs=2:duration=first:normalize=0[a]")
    part = out.with_suffix(".part.mov")
    subprocess.run([str(t.FFMPEG), "-v", "error", "-y", "-i", str(src), "-i", str(track),
                    "-filter_complex", graph, "-map", "0:v", "-map", "[a]", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(part)], check=True)
    part.rename(out)
    track.unlink()
    return out


def build(clip_name, day, number=1):
    import edits
    from edits_client import Edits
    ov.fonts(t.WORK)
    src = RF / f"{clip_name}.mov"
    qs = plan_for(clip_name)
    start, end, questions = timeline(src, qs)
    length = round(end - start, 3)
    folder = t.READY / f"jour-{day}" / f"{number}-questions-rapides"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"Jour {day} · N°{number} · Questions rapides"
    print(f"  building {name}: {clip_name}, {len(questions)} questions, {length:.0f} s")
    face = edits.face_box(src, start, end)
    print("    blurring the top of the room …")
    linked = edits.blur_top(src)
    if questions[0]["start"] > 0.8:
        linked = with_roulette_sound(linked, start + questions[0]["start"], questions[0]["start"])
    print("    drawing the layer …")
    scene = RapidScene(questions, day, length, face)
    # a new name each build: Edits keys its proxies by file, and would play an old layer's proxy
    import time
    stem = f"jour-{day}-{number}-questions-rapides-{int(time.time()) % 100000}"
    movie = render(scene, edits.MOVIES / "overlays" / f"{stem}.mov")

    e = Edits()
    if e.call("appState").get("screen") == "editor":
        e.call("closeProject")
    pid = e.call("newProject")["id"]
    e.call("setTitle", name=name)
    vid = e.call("importMedia", path=str(linked))["id"]
    full = e.call("clips")["clips"][0]["duration"]
    if full - end > 0.01:
        e.call("trim", id=vid, side="right", deltaSeconds=round(full - end, 3))
    if start > 0.01:
        e.call("trim", id=vid, side="left", deltaSeconds=round(start, 3))
    # his answers: the normal series' captions (Edits' French, cross-checked; English with `english`)
    L = edits.NO_LAPTOP_LOOK
    caps = [c for c in edits.generate_captions(e) if c["startTime"] < length]
    caps = edits.split_long(e, caps, L["caption_max_chars"])
    e.call("setCaptionStyle", style=edits.LOOK["caption_style"])
    caps = edits.caption_rows_no_laptop(e, caps, scene.caption_top)
    ov_id = e.call("addOverlay", path=str(movie), startSeconds=0, x=0.5, y=0.5, scale=1)["id"]
    # under the captions: its dark fade behind the question would dim them otherwise
    e.call("moveToLayer", id=ov_id, toLayer=1)
    left, top, right, bottom = face
    fx, fy = (left + right) / 2, top + (bottom - top) * 0.45
    keys = zoom_keys(questions, length)
    frames = [{"time": k[0], "scale": k[1], "x": round(fx - (fx - 0.5) * k[1], 4),
               "y": round(fy - (fy - 0.5) * k[1], 4)} for k in keys]
    e.call("setTransformKeyframes", id=vid, keyframes=json.dumps(frames))
    for k in keys:
        if k[2] != "linear":
            e.call("setTransformKeyframe", id=vid, time=k[0], easing=k[2])
    e.call("saveProject")
    edit = {"status": "edits", "editor": "edits", "layout": "rapid", "project_id": pid, "project_name": name,
            "day": day, "of_day": number, "clip": f"{clip_name}.mov", "source_start": round(start, 3),
            "source_end": round(end, 3), "prompt": "Questions rapides", "face": [round(v, 3) for v in face],
            "questions": questions, "overlay": str(movie), "overlay_id": ov_id, "video_id": vid,
            "caption_top": round(scene.caption_top, 4),
            "captions": [{"id": c["id"], "start": round(c["startTime"], 2), "end": round(c["endTime"], 2),
                          "heard": c["text"], "fr": c["text"], "en": ""} for c in caps],
            "english_ids": [], "pictures": [], "picture_ids": [],
            "hashtags": ["#questionsrapides", "#parlerfrançais"]}
    t.save_json(folder / "edit.json", edit)
    write_caption(folder, edit)
    print(f"  → {folder}  ({len(caps)} caption lines: check them, add English, then `english`)")
    return folder


def write_caption(folder, edit):
    import edits
    tags = edits.POST["base_tags"] + edit["hashtags"]
    line = edits.POST["line"].format(day=edit["day"])
    if edit["of_day"] > 1:
        line = line.replace(f"Jour {edit['day']} ", f"Jour {edit['day']} · N°{edit['of_day']} · ", 1)
    text = (f"{line} Questions rapides : {len(edit['questions'])} questions, 10 secondes chacune.\n\n"
            f"{RAPID['heading'][0]} {RAPID['heading_sub'][0]}\n\n{' '.join(tags)}\n")
    (folder / "caption.txt").write_text(text)


def cmd_rapid(args):
    if not args:
        sys.exit("npm run tiktok -- rapid IMG_3125 --day 118 [--number 1]")
    day = t.require_day(args)
    number = int(args[args.index("--number") + 1]) if "--number" in args else 1
    build(Path(args[0]).stem, day, number)


if __name__ == "__main__":
    cmd_rapid(sys.argv[1:])
