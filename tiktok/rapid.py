"""Rapid-fire videos ("Questions rapides", from Jour 118): a series inside the daily series.

He runs Parlons' Questions rapides (10 s per question, a 740 Hz beep as each question appears, a
clock tick every second) and doesn't read the questions out: he screenshots the session's history
instead. `video-content/rapid fire/plan.json` lists each clip's questions in order, with English;
this finds when each one appeared (the beeps, on Parlons' 10.04 s grid) and builds an Edits project:

  - the clip with the top of the room blurred (edits.blur_top), from the first question's beep: no
    countdown, the video opens on a question
  - one transparent layer (like overlay.py's): the heading "Questions rapides" at the top, a slow
    marquee under it ("Jour N de publications…"), the question in the roulette's Mac-style window
    in the lower third with its English under it (no card since his pick, RAPID["card"]), and a 10 s ring left of his face with "3/7" under
    it, turning red with the red edge flush in the last seconds
  - zooms: a punch on each new question, framings alternating between questions
  - his answers as subtitles under the question (plan.json "answer"), word by word as he says
    them, their English once he's said them; a long answer rolls on in two-line segments

A question he stopped the recording in (its 10 s not up when the clip ends) is left out: it came up
again in a later session.

    npm run tiktok -- rapid-listen IMG_3125     transcribe the answers (then write them in plan.json)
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
    "heading": ("Questions rapides", 104, 0.150),
    "heading_sub": ("pour pratiquer mon français", 40, 0.200),
    "marquee": ("Jour {day} de publications jusqu'à ce que je parle couramment français   ·   "
                "Day {day} of posting till I speak French fluently   ·   ", 32, 0.243),
    "marquee_speed": 70,          # px per second, right to left
    "marquee_band": 0.30,         # darkness of the band behind it
    "q_size": 52, "q_min": 40, "q_lines": 3, "wrap": 860,
    "en_size": 36, "en_lines": 2,
    "q_en_colour": (178, 178, 186),   # the question's English once answers show: background
    "q_en_colour_bare": (226, 226, 232),
    "bare_scrim": (0.50, 0.90, 0.55), # no card: a soft dark fade behind the lower third (from, to, darkest)
    "ans_size": 46, "ans_lines": 2, "ans_en_size": 34, "rule_gap": 22, "rule_w": 220,
    "card": False,                    # his pick (2026-12-15): no window, the text on the video over a soft fade
    "window_title": "questions rapides · 10 secondes",
    "ring_r": 86, "ring_w": 14,
    "panic": 3.0, "shake": 2.0,
    # the opening spin: the video starts this long before the first question, over the app's own
    # countdown ticks; a reel of questions slows down and lands on question 1 at its beep (0: none)
    "spin": 2.2, "reel_step": 70,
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
        self.heading = text_block(R["heading"][0], L["title_font"], R["heading"][1], L["white"])
        self.sub = text_block(R["heading_sub"][0], L["title_font"], R["heading_sub"][1], L["white"])
        txt, size, _ = R["marquee"]
        self.marquee = text_block(txt.format(day=day), L["small_font"], size, (235, 235, 235), shadow=False)
        # every question set once: French in the window's type, its English under it (soft grey once
        # answers show, so his answer reads as the live line), then his answer and its English
        self.card_on = R["card"]
        size = min(ov.fit_size(ov.french_spacing(q["fr"]), L["title_font"], R["q_size"], R["wrap"], R["q_lines"], R["q_min"])
                   for q in questions)
        sh = not self.card_on  # no card: the text needs its shadow on the video
        qen_col = (R["q_en_colour"] if self.card_on else R["q_en_colour_bare"]) \
            if any(q.get("answer") for q in questions) else L["yellow"]
        self.blocks, self.answers = [], []
        for q in questions:
            fr = "\n".join(wrap(ov.french_spacing(q["fr"]), font(L["title_font"], size), R["wrap"]))
            en = "\n".join(wrap(q["en"], font(L["small_font"], R["en_size"]), R["wrap"]))
            self.blocks.append((text_block(fr, L["title_font"], size, L["white"], shadow=sh),
                                text_block(en, L["small_font"], R["en_size"], qen_col, shadow=sh)))
            self.answers.append(self._answer(q.get("answer"), sh))
        # the opening reel: other questions of the series, then question 1
        self.reel = []
        if questions[0]["start"] > 0.8:
            import random
            pool = [q["fr"] for qs_ in json.loads((RF / "plan.json").read_text()).values() if isinstance(qs_, list) for q in qs_
                    if q["fr"] != questions[0]["fr"]]
            random.Random(day).shuffle(pool)
            for txt in pool[:14]:
                fr = "\n".join(wrap(ov.french_spacing(txt), font(L["title_font"], size), R["wrap"]))
                self.reel.append(text_block(fr, L["title_font"], size, L["white"], shadow=sh))
            self.reel.append(self.blocks[0][0])
        ans_h = max([0] + [a["h"] for a in self.answers if a])
        self.ans_h = ans_h + (R["rule_gap"] * 2 if ans_h else 0)
        self.body_h = max(f[1] + 22 + e[1] for f, e in self.blocks) + self.ans_h
        self.window, self.body_mask, self.body_cy = self._window()
        self.scrim = ov.Scene._scrim(self)
        # the card sits under his chin, in the lower third (as the roulette's does)
        left, top, right, bottom = face
        card_h = self.window.height - 2 * 44
        lo, hi = L["reel_y_range"]
        y = min(hi, max(lo, bottom + L["reel_below_face"])) * H
        self.card_y = min(0.93 * H - card_h / 2, max(y, (bottom + 0.012) * H + card_h / 2))
        r = R["ring_r"]
        rx = max(L["safe"]["left"] * W + r + 14, (left - L["ring_gap_left_of_face"]) * W - r)
        # the ring level with his face, its "3/7" under it, both clear of the card's top edge
        card_top = self.card_y - card_h / 2
        below = r + R["ring_w"] * 1.2 + 14 + R["count_size"] + 24
        self.ring_xy = (min(rx, 0.24 * W), min((top + bottom) / 2 * H, card_top - 18 - below))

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

    def _answer(self, ans, shadow):
        """His answer as segments shown one after another (a long answer rolls on, a short one is a
        single segment). Each: its French (up to two lines) revealed word by word as he says it, its
        English under it once he's said it. plan.json "answer" is one {"fr", "en", "words"} or a list
        of them; words: [{"s", "e"}] in video seconds, one per French word (else spread evenly)."""
        if not ans:
            return None
        segs = [self._segment(x, shadow) for x in (ans if isinstance(ans, list) else [ans])]
        return {"segs": segs, "h": max(x["h"] for x in segs)}

    def _segment(self, ans, shadow):
        R, L = self.R, self.L
        fnt = font(L["small_font"], R["ans_size"])
        lines = wrap(ans["fr"], fnt, R["wrap"])
        if len(lines) > R["ans_lines"]:
            raise SystemExit(f"Answer segment too long for {R['ans_lines']} lines, split it in plan.json: {ans['fr']}")
        full = text_block("\n".join(lines), L["small_font"], R["ans_size"], L["white"], shadow=shadow)
        en = text_block("\n".join(wrap(ans["en"], font(L["small_font"], R["ans_en_size"]), R["wrap"])),
                        L["small_font"], R["ans_en_size"], L["yellow"], shadow=shadow)
        asc, desc = fnt.getmetrics()
        line_h = (asc + desc) * 1.12
        tw = max(ov.line_width(l, fnt) for l in lines)
        stops = []  # where each word ends on its line (px from the block's left edge): the reveal mask
        for li, l in enumerate(lines):
            x0 = full[2] + (tw - ov.line_width(l, fnt)) / 2
            ws = l.split()
            for wi in range(len(ws)):
                stops.append((li, x0 + ov.line_width(" ".join(ws[:wi + 1]), fnt) + 4))
        times = [w["s"] for w in ans["words"]]
        if len(times) != len(stops):
            a, b = ans["words"][0]["s"], ans["words"][-1]["e"]
            times = [a + (b - a) * i / max(1, len(stops)) for i in range(len(stops))]
        return {"fr": full, "en": en, "stops": stops, "times": times, "line_h": line_h, "lines": len(lines),
                "h": full[1] + 8 + en[1]}

    def draw_answer(self, layer, a, cx, top, t, alpha):
        if not a:
            return
        segs = a["segs"]
        live = [i for i, g in enumerate(segs) if g["times"][0] - 0.05 <= t]
        if not live:
            return
        j = live[-1]
        g = segs[j]
        # a new segment takes over from the last one with a quick fade
        fade = ease_out_cubic((t - g["times"][0] + 0.05) / 0.18) if j > 0 else 1.0
        if j > 0 and fade < 1:
            self._draw_segment(layer, segs[j - 1], cx, top, t, alpha * (1 - fade), all_words=True)
        self._draw_segment(layer, g, cx, top, t, alpha * fade)

    def _draw_segment(self, layer, g, cx, top, t, alpha, all_words=False):
        if alpha <= 0.01:
            return
        img, th, pad = g["fr"]
        n = len(g["times"]) if all_words else sum(1 for x in g["times"] if x <= t + 0.03)
        mask = Image.new("L", img.size, 0)
        d = ImageDraw.Draw(mask)
        done = {}
        for li, x in g["stops"][:n]:
            done[li] = x
        for li, x in done.items():
            y0 = pad + li * g["line_h"] - pad * 0.6
            y1 = pad + (li + 1) * g["line_h"] + (pad if li == g["lines"] - 1 else 0)
            d.rectangle((0, y0, x, y1), fill=255)
        shown = img.copy()
        shown.putalpha(ImageChops.multiply(img.getchannel("A"), mask))
        place(layer, (shown, th, pad), cx, top + th / 2, alpha=alpha)
        ea = (1.0 if all_words else ease_out_cubic((t - g["times"][-1] - 0.15) / 0.35)) * alpha  # once he's said it
        if ea > 0.01:
            place(layer, g["en"], cx, top + th + 8 + g["en"][1] / 2, alpha=ea)

    def reel_y(self):
        fr, en = self.blocks[0]
        return -(fr[1] + 22 + en[1] + self.ans_h) / 2 + fr[1] / 2

    def draw_reel(self, layer, cx, cy, t):
        """Questions roll up through the question's place, fast then slowing, and land on question 1
        at its beep (the countdown ticks under it)."""
        n = len(self.reel) - 1
        # n clicks, each a little longer than the last (like the app's roulette), the last on the beep
        d0 = 0.05
        b = 2 * (self.qs[0]["start"] - n * d0) / (n * (n - 1))
        times = [0.0]
        for i in range(n):
            times.append(times[-1] + d0 + b * i)
        k = max(i for i, x in enumerate(times) if x <= t)
        frac = ease_out_cubic(min(1.0, (t - times[k]) / 0.07))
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
            if self.ans_h and self.answers[i]:
                ry = top + fr[1] + 22 + en[1] + R["rule_gap"]
                rule = Image.new("RGBA", (R["rule_w"], 2), (255, 255, 255, 60 if self.card_on else 110))
                place(layer, (rule, 0, 0), cx, ry, alpha=alpha)
                self.draw_answer(layer, self.answers[i], cx, ry + R["rule_gap"] * 0.7, t, alpha)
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


def voiced(clip: Path, start: float):
    """When he's speaking, as [(from, to)] in video seconds: the voice band's level, with a 150 ms
    median so the app's 28 ms clock ticks don't count, above the room's floor; runs of 0.25 s+."""
    raw = __import__("subprocess").run(
        [str(t.FFMPEG), "-v", "error", "-ss", str(start), "-i", str(clip), "-ac", "1", "-ar", "16000",
         "-af", "highpass=f=100,lowpass=f=1000", "-f", "f32le", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32)
    env = np.sqrt((x[:len(x) // 160 * 160].reshape(-1, 160) ** 2).mean(1))  # 10 ms frames
    win = np.lib.stride_tricks.sliding_window_view(np.pad(env, 7, mode="edge"), 15)
    db = 20 * np.log10(np.median(win, axis=1) + 1e-6)
    on = db > np.percentile(db, 15) + 12
    runs, k = [], 0
    while k < len(on):
        if on[k]:
            j = k
            while j < len(on) and on[j]:
                j += 1
            if j - k >= 25:
                runs.append((k / 100, j / 100))
            k = j
        else:
            k += 1
    return runs


def snap_words(words, runs):
    """Whisper starts words early, in the silence before them (worst on a word it's unsure of): a
    word that starts outside his voice moves to where his voice next starts (within 1.6 s)."""
    out, last = [], -1.0
    for w in words:
        s0 = w["s"]
        if not any(a - 0.05 <= s0 <= b for a, b in runs):
            nxt = [a for a, b in runs if s0 < a <= s0 + 1.6]
            if nxt:
                s0 = nxt[0]
        s0 = max(s0, last + 0.08)
        out.append(dict(w, s=round(s0, 2), e=round(max(w["e"], s0 + 0.1), 2)))
        last = s0
    return out


def fit_words(words, fr, runs):
    """A timing for each word of the French as written. Whisper's own when it heard as many words;
    else, when its words are kept ("w"), each written word takes the time of Whisper's word at the
    same place in the sentence ("Je ne" lines up with "J'en"); else they're spread over the time he's
    actually speaking between the first word and the last."""
    written = fr.split()
    n = len(written)
    if len(words) == n:
        return words
    if all("w" in w for w in words):
        heard = " ".join(w["w"] for w in words)
        starts, pos = [], 0
        for w in words:
            starts.append(pos / max(1, len(heard)))
            pos += len(w["w"]) + 1
        out, pos, last = [], 0, -1.0
        line = " ".join(written)
        for word in written:
            rel = pos / max(1, len(line))
            k = max(i for i, x in enumerate(starts) if x <= rel + 0.03)
            s0 = max(words[k]["s"], last + 0.08)
            out.append({"s": round(s0, 2), "e": round(s0 + 0.2, 2)})
            last, pos = s0, pos + len(word) + 1
        return out
    a, b = words[0]["s"], words[-1]["e"]
    spans = [(max(a, x), min(b, y)) for x, y in runs if y > a and x < b] or [(a, b)]
    total = sum(y - x for x, y in spans)
    out = []
    for i in range(n):
        target, acc, s0 = total * i / n, 0.0, a
        for x, y in spans:
            if acc + (y - x) >= target:
                s0 = x + target - acc
                break
            acc += y - x
        out.append({"s": round(s0, 2), "e": round(s0 + 0.2, 2)})
    return out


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
    runs = voiced(clip, start)
    def snapped(ans):
        if not ans:
            return ans
        segs = ans if isinstance(ans, list) else [ans]
        segs = [dict(g, words=fit_words(snap_words(g["words"], runs), g["fr"], runs)) for g in segs]
        return segs if isinstance(ans, list) else segs[0]
    out = []
    for i, (q, s) in enumerate(keep):
        e_ = keep[i + 1][1] if i + 1 < len(keep) else s + STEP
        out.append({"fr": q["fr"], "en": q["en"], "start": round(s - start, 3), "end": round(e_ - start, 3),
                    "answer": snapped(q.get("answer"))})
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
    ov_id = e.call("addOverlay", path=str(movie), startSeconds=0, x=0.5, y=0.5, scale=1)["id"]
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
            "hashtags": ["#questionsrapides", "#parlerfrançais"]}
    t.save_json(folder / "edit.json", edit)
    write_caption(folder, edit)
    print(f"  → {folder}")
    return folder


def write_caption(folder, edit):
    import edits
    tags = edits.POST["base_tags"] + edit["hashtags"]
    line = edits.POST["line"].format(day=edit["day"])
    if edit["of_day"] > 1:
        line = line.replace(f"Jour {edit['day']} ", f"Jour {edit['day']} · N°{edit['of_day']} · ", 1)
    text = (f"{line} Questions rapides : {len(edit['questions'])} questions, 10 secondes chacune.\n\n"
            f"Questions rapides pour pratiquer mon français\n\n{' '.join(tags)}\n")
    (folder / "caption.txt").write_text(text)


def listen(clip_name):
    """Transcribe each answer on its own (the question as Whisper's context: the clock ticks throw a
    whole-clip pass), with word timings in video seconds, into rapid fire/.work/<clip>-answers.json,
    and print it. Claude then writes each question's "answer" in plan.json: his words as he said them
    (only mishearings fixed), split into segments of up to two lines for a long answer, with English."""
    import subprocess
    from faster_whisper import WhisperModel
    src = RF / f"{clip_name}.mov"
    start, end, qs = timeline(src, plan_for(clip_name))
    model = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")
    out = []
    for i, q in enumerate(qs):
        a = start + q["start"] + 0.15
        b = start + (qs[i + 1]["start"] if i + 1 < len(qs) else end - start)
        wav = RF / ".work" / "answer.wav"
        wav.parent.mkdir(exist_ok=True)
        subprocess.run([str(t.FFMPEG), "-v", "error", "-y", "-ss", str(a), "-to", str(b), "-i", str(src),
                        "-ac", "1", "-ar", "16000", "-af", "highpass=f=120,lowpass=f=4000", str(wav)], check=True)
        segs, _ = model.transcribe(str(wav), language="fr", word_timestamps=True, vad_filter=False,
                                   initial_prompt=q["fr"], condition_on_previous_text=False)
        words = []
        for sg in segs:
            for w in sg.words:
                txt = w.word.strip()
                if not txt:
                    continue
                if words and txt[0] in "'’-":  # "c" + "'est": one word
                    words[-1]["w"] += txt
                    words[-1]["e"] = round(a - start + w.end, 2)
                    continue
                words.append({"w": txt, "s": round(a - start + w.start, 2), "e": round(a - start + w.end, 2),
                              "p": round(w.probability, 2)})
        out.append({"q": q["fr"], "start": q["start"], "words": words})
        print(f"{i + 1}. {q['fr']}\n   " + " ".join(f"{w['w']}@{w['s']}" for w in words))
    wav.unlink(missing_ok=True)
    (RF / ".work" / f"{clip_name}-answers.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))


def cmd_listen(args):
    listen(Path(args[0]).stem)


def cmd_rapid(args):
    if not args:
        sys.exit("npm run tiktok -- rapid IMG_3125 --day 118 [--number 1]")
    day = t.require_day(args)
    number = int(args[args.index("--number") + 1]) if "--number" in args else 1
    build(Path(args[0]).stem, day, number)


if __name__ == "__main__":
    cmd_rapid(sys.argv[1:])
