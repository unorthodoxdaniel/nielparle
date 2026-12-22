"""Builds each take as a project in Edits for Mac (Instagram's editor), instead of rendering it here.

    npm run tiktok -- edits [N] --day D [--per-day 2]     make N Edits projects, 2 a day from Jour D
    npm run tiktok -- english <folder>                    put the English lines from edit.json into Edits
    npm run tiktok -- caption <folder>                    (re)write caption.txt, the post text

What a project gets (the look of the Jour 79 reference video):
  0–3.5 s   "Jour N de publications jusqu'à ce que je parle couramment français." (Advercase)
            "Day N of posting till I speak French fluently" (small, condensed sans)
  3.5–6.5 s "exercices de spontanéité" (Advercase)
  all along French captions from Edits' own auto-captions, exactly as said, just above the laptop,
            with the English meaning under each line (written by Claude into edit.json, then `english`)
  now and then a picture of what he's talking about (a console, a game's poster), top left, for a few
            seconds from when he says it (chosen by Claude into edit.json "pictures", then `english`)

Everything stays inside SAFE: the part of the frame TikTok, Reels and Shorts don't cover with their
own buttons and text.

Edits must be open. It can only read files in ~/Movies, so clips are hard-linked into ~/Movies/nielparle
(no extra disk space). The look is set in LOOK below.
"""
import datetime as dt
import os
import re
import sys
import time
from pathlib import Path

import tiktok as t
from edits_client import Edits, EditsError

MOVIES = Path.home() / "Movies" / "nielparle"

# The post text (caption.txt), written the way he writes his own posts
POST = {
    "line": "Jour {day} de publications jusqu'à ce que je parle couramment français. 🇫🇷",
    "format": "Exercices de spontanéité",
    # always these, then the 2 topic hashtags Claude puts in edit.json "hashtags" (5 in all)
    "base_tags": ["#apprendrelefrançais", "#français", "#francophone"],
}

# The part of the 9:16 frame no platform covers (canvas fractions), the strictest of TikTok, Instagram
# Reels and YouTube Shorts: top bar (Following / For you, Reels title), the like/comment/share column
# on the right, and the username, caption and music line at the bottom.
SAFE = {"top": 0.14, "bottom": 0.66, "left": 0.06, "right": 0.84}
SAFE_X = round((SAFE["left"] + SAFE["right"]) / 2, 3)  # text is centred on the safe area, not the frame

LOOK = {
    "title_font": "Advercase-Regular",
    "small_font": "IGSansCondensedGlobal-Regular",
    "title": ("Jour {day} de publications jusqu'à ce\nque je parle couramment français.", 17, 0.175),
    "title_en": ("Day {day} of posting till I speak French fluently", 11, 0.235),
    "format": ("exercices de spontanéité", 21, 0.20),
    # the day's second video (N°2) says so under the English line, with the titles, so the two that go
    # out under the same Jour read apart. N°1 has none: some days only one goes out. Pale yellow.
    "number": ("N°{number}", 15, 0.275),
    "number_colour": "#F6D98B",
    "title_time": (0.0, 3.5),
    "format_time": (3.5, 3.0),
    "caption_style": "Default",       # Edits' style: whole line at once, heavy white
    "caption_font": "BrittiSans-Bold",   # French captions and the English under them
    "english_font": "BrittiSans-Bold",
    "caption_size": 42,         # French captions (Edits' default is 60: too loud)
    "english_size": 10,
    "english_colour": "#F6D98B",  # pale yellow: tells the two languages apart at a glance
    # captions sit just above the laptop (canvas fractions): the French block's bottom edge this far
    # above the laptop's top edge (long lines wrap upwards), the English line's centre this far
    "fr_bottom_above_laptop": 0.043,
    "en_above_laptop": 0.024,
    "caption_row": 0.027,       # height of one row of French
    "caption_row_chars": 42,    # about this many characters fit on one row
    # Edits wraps captions at ~46 characters, wider than the safe area: longer captions are split in
    # time (at Edits' own word timings) until each is one row this long at most
    "caption_max_chars": 38,
    "laptop_top_default": 0.565,
    "tail": 2.0,         # seconds kept after the last word
    "past_timer": 25.0,  # how far past the timer to look for the end of the answer
    "done_gap": 4.0,     # after the timer, a silence this long means the answer is over
    # pictures: top left, over the empty part of the room (he sits on the right), never over the
    # titles. "width" is the picture's width as a share of the frame (Edits' overlay scale).
    "picture_x": 0.25, "picture_width": 0.38,
    "pair_x": (0.165, 0.37), "pair_width": 0.19,   # two at once (PS5 or Xbox?): side by side
    "picture_gap_above_captions": 0.09,  # picture bottom stays this far above the laptop's top edge
    "picture_time": 3.5,   # seconds on screen unless edit.json says otherwise
    "picture_corner": 0.06,
}


# Takes filmed without the laptop (since Jour 108): the roulette, the prompt and the countdown are drawn
# by overlay.py; captions sit just under his beard, found per clip from his face (face.swift).
NO_LAPTOP_LOOK = {
    "beard": 0.045,
    # bigger than over the laptop, with a black outline: plain white is lost on a light shirt
    "caption_size": 50, "caption_row": 0.032, "caption_row_chars": 35, "caption_max_chars": 32,          # below the face box's bottom edge (Vision stops at the chin)
    "caption_min": 0.61, "caption_max": 0.68,   # top of the French row stays in this band
    "en_gap": 0.006,         # between the French row(s) and the English line
    "en_row": 0.022, "english_size": 13,
    "picture_band": (0.29, 0.43), "picture_x": 0.2, "picture_width": 0.3,
}


def styled_text(e, text, at, dur, font, size, y, outline=False, colour="#FFFFFF"):
    el = e.call("addText", text=text, atSeconds=at, duration=dur)["id"]
    # Edits sometimes snaps a new text to the start of the one before it (seen when lines follow
    # each other closely): put it back where it was asked for
    got = e.call("getElement", id=el)
    got = got.get("element", got)
    if abs(got.get("startTime", at) - at) > 0.05:
        e.call("move", id=el, toSeconds=round(at, 3))
    e.call("setTextFont", id=el, family=font)
    e.call("setTextStyle", id=el, size=size, color=colour)
    e.call("setTextPosition", id=el, x=SAFE_X, y=y)
    if outline:
        e.call("setEmphasis", id=el, style="outline", color="#000000")
    return el


def generate_captions(e):
    """Edits' French auto-captions. Edits now runs this as a job: wait for it (jobStatus waits up to
    20 s itself), then read the captions."""
    for attempt in range(4):
        try:
            r = e.call("generateCaptions", source="video", language="fr", curseWords=True)
            for _ in range(60):
                if r.get("status") in (None, "done", "finished", "completed", "succeeded") or not r.get("jobId"):
                    break
                r = e.call("jobStatus", id=r["jobId"])
            return e.call("captions")["captions"]
        except EditsError as err:
            # a freshly linked clip sometimes isn't readable yet ("No clips had extractable audio")
            if "audio" not in str(err).lower() or attempt == 3:
                raise
            print("    captions: the clip's audio wasn't ready, trying again …")
            time.sleep(5 * (attempt + 1))


def open_project(e, pid, name):
    if e.call("appState").get("screen") == "editor":
        if e.call("state").get("title") == name:
            return
        e.call("closeProject")
    e.call("openProject", id=pid, name=name)


def laptop_top(clip: Path, timer_start: float) -> float:
    try:
        px = t.caption_y(clip, timer_start, 0)  # top of the laptop screen, px on 1920
    except Exception:
        px = 0
    return px / 1920 if px else LOOK["laptop_top_default"]


def rows(text, row_chars=None):
    row_chars = row_chars or LOOK["caption_row_chars"]
    n, width = 1, 0
    for w in text.split():
        if width and width + 1 + len(w) > row_chars:
            n, width = n + 1, len(w)
        else:
            width += (1 if width else 0) + len(w)
    return n


def speech_end(caps, timer_end):
    """Where the video ends: a few seconds after the last word of the answer. The answer can run past
    the timer; past it, a long silence means he's done (what follows is chatter, not the answer)."""
    last = None
    for c in caps:
        if last is not None and last > timer_end - 1 and c["startTime"] - last >= LOOK["done_gap"]:
            break
        last = c["endTime"]
    return None if last is None else last + LOOK["tail"]


def caption_positions(e, captions, top):
    """Pin each French caption by its bottom edge, so a 3-row line grows up, away from the English.
    After a split, Edits sometimes still lists a caption it has dropped: those are left out, and the
    captions that are really there are returned."""
    kept = []
    for c in captions:
        y = top - LOOK["fr_bottom_above_laptop"] - rows(c["text"]) * LOOK["caption_row"] / 2
        try:
            e.call("setTextFont", id=c["id"], family=LOOK["caption_font"])
        except EditsError as err:
            if "element not found" not in str(err):
                raise
            print(f"    Edits dropped «{c['text']}»: left out")
            continue
        kept.append(c)
        e.call("setTextStyle", id=c["id"], size=LOOK["caption_size"], color="#FFFFFF")
        e.call("setTextPosition", id=c["id"], x=SAFE_X, y=round(y, 4))
    return kept


def split_long(e, caps, limit=None):
    """Split captions longer than caption_max_chars in two (Edits snaps the cut to a word), until
    each fits on one row inside the safe area. Cut points are tried nearest the middle first; a
    caption Edits won't split anywhere is left as it is."""
    limit, stuck = limit or LOOK["caption_max_chars"], set()
    for _ in range(200):
        long_ = next((c for c in caps if len(c["text"]) > limit and c["id"] not in stuck), None)
        if not long_:
            break
        text, t0, t1 = long_["text"], long_["startTime"], long_["endTime"]
        cuts, at = [], 0
        for w in text.split()[:-1]:
            at += len(w) + 1
            cuts.append(at)
        cuts.sort(key=lambda c: abs(c - len(text) / 2))
        for cut in cuts[:6]:
            try:
                e.call("splitCaption", id=long_["id"], time=round(t0 + (t1 - t0) * cut / len(text), 3))
                break
            except EditsError:
                continue
        else:
            stuck.add(long_["id"])
            print(f"    couldn't split «{text}» (left on two rows)")
        caps = e.call("captions")["captions"]
    return caps


def face_box(clip: Path, t0: float, t1: float):
    """His face during the answer, as [left, top, right, bottom] fractions: the median box, with the
    bottom at its 85th percentile (he leans forward now and then)."""
    exe = t.WORK / "bin" / "face"
    src = Path(__file__).with_name("face.swift")
    if not exe.exists() or exe.stat().st_mtime < src.stat().st_mtime:
        exe.parent.mkdir(parents=True, exist_ok=True)
        t.run(["swiftc", "-O", "-suppress-warnings", src, "-o", exe])
    out = t.subprocess.run([str(exe), str(clip), str(t0), str(t1), "2"], capture_output=True, text=True, check=True)
    boxes = [f["face"] for f in map(t.json.loads, out.stdout.splitlines()) if f.get("face")]
    if not boxes:
        return [0.3, 0.42, 0.62, 0.6]
    col = lambda i: sorted(b[i] for b in boxes)
    med = lambda v: v[len(v) // 2]
    return [med(col(0)), med(col(1)), med(col(2)), col(3)[int(len(boxes) * 0.85)]]


def reel_texts(prompt):
    """Other prompts from the same Parlons theme, for the reel to flick through before it lands."""
    bank = t.prompt_bank()
    theme = next((p["theme"] for p in bank if p["text"] == prompt), None)
    same = [p["text"] for p in bank if p.get("lang") == "fr" and p["theme"] == theme and p["text"] != prompt]
    return same or [p["text"] for p in bank if p.get("lang") == "fr"][:80]


def build(e, take, day, number):
    if take.get("source") == "audio":
        return build_no_laptop(e, take, day, number)
    clip = t.UNUSED / take["clip"]
    MOVIES.mkdir(parents=True, exist_ok=True)
    linked = MOVIES / clip.name
    if not linked.exists():
        try:
            os.link(clip, linked)
        except OSError:  # another disk: copy instead
            import shutil
            shutil.copy2(clip, linked)

    prompt = t.exact_prompt([f["text"] for f in t.read_screen(clip)
                             if take["landed"] <= f["t"] <= take["end"] and f["text"]])
    folder = t.READY / f"jour-{day}" / f"{number}-{t.slug(prompt)}"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"Jour {day} · N°{number} · {prompt[:40]}"
    print(f"  building {name} …")

    if e.call("appState").get("screen") == "editor":
        e.call("closeProject")
    pid = e.call("newProject")["id"]
    e.call("setTitle", name=name)
    vid = e.call("importMedia", path=str(linked))["id"]
    full = e.call("clips")["clips"][0]["duration"]
    # Trim before adding any text (trimming deletes text in the cut part). Keep some time after the
    # timer, because the answer often carries on past it; the end is set from the captions below.
    later = [x["start"] for x in t.load_json(t.WORK / "takes.json", {}).get(take["clip"], [])
             if x["start"] > take["start"]]
    hard_end = min([full, take["end"] + LOOK["past_timer"]] + later)
    e.call("trim", id=vid, side="right", deltaSeconds=round(full - hard_end, 3))
    e.call("trim", id=vid, side="left", deltaSeconds=round(take["start"], 3))
    length = hard_end - take["start"]

    caps = generate_captions(e)
    end = speech_end(caps, take["end"] - take["start"])
    if end is not None and length - end > 0.1:
        e.call("trim", id=vid, side="right", deltaSeconds=round(length - end, 3))
        length = end
        caps = [c for c in e.call("captions")["captions"] if c["startTime"] < length]
    caps = split_long(e, caps)
    e.call("setCaptionStyle", style=LOOK["caption_style"])
    # captions sit just above the laptop, but never below the safe area (when the laptop is low in
    # the shot): the English line, the lowest, stays above SAFE bottom
    top = min(laptop_top(clip, take["timer_start"]), SAFE["bottom"] - 0.012 + LOOK["en_above_laptop"])
    caps = caption_positions(e, caps, top)

    ids = {}
    for key in ("title", "title_en", "format"):
        text, size, y = LOOK[key]
        at, dur = LOOK["format_time"] if key == "format" else LOOK["title_time"]
        font = LOOK["small_font"] if key == "title_en" else LOOK["title_font"]
        ids[key] = styled_text(e, text.format(day=day), at, dur, font, size, y)
    if number > 1:
        text, size, y = LOOK["number"]
        ids["number"] = styled_text(e, text.format(number=number), *LOOK["title_time"], LOOK["title_font"],
                                    size, y, colour=LOOK["number_colour"])
    e.call("saveProject")

    edit = {
        "status": "edits",  # edits (project made) → english (lines added) → posted
        "editor": "edits", "project_id": pid, "project_name": name,
        "date": dt.date.today().isoformat(), "day": day, "of_day": number,
        "clip": take["clip"], "source_start": take["start"], "source_end": round(take["start"] + length, 2),
        "prompt": prompt, "laptop_top": round(top, 3), "title_ids": ids,
        # Claude fills "en" (what was meant, in natural English) and, only for words Edits misheard,
        # "fr" (the corrected French; his own mistakes stay). Then `npm run tiktok -- english <folder>`.
        "captions": [{"id": c["id"], "start": round(c["startTime"], 2), "end": round(c["endTime"], 2),
                      "heard": c["text"], "fr": c["text"], "en": ""} for c in caps],
        "english_ids": [],
        # Claude: 2 hashtags about this prompt's topic, e.g. ["#films", "#séries"]
        "hashtags": [],
        # Claude, only where a picture helps (a console, a game's poster): files in pictures/,
        # e.g. {"file": "ps5.png", "at": 14.2, "slot": "left"} ("slot" only for two at once)
        "pictures": [], "picture_ids": [],
    }
    t.save_json(folder / "edit.json", edit)
    print(f"  → {folder}  ({len(caps)} caption lines, {length:.0f} s)")
    return folder


def link(clip: Path) -> Path:
    MOVIES.mkdir(parents=True, exist_ok=True)
    linked = MOVIES / clip.name
    if not linked.exists():
        try:
            os.link(clip, linked)
        except OSError:  # another disk: copy instead
            import shutil
            shutil.copy2(clip, linked)
    return linked


def caption_rows_no_laptop(e, captions, cap_top):
    """French captions pinned by their top edge just under his beard (long lines wrap downwards,
    away from his face). Same handling of captions Edits dropped as caption_positions."""
    L, kept = NO_LAPTOP_LOOK, []
    for c in captions:
        y = cap_top + rows(c["text"], L["caption_row_chars"]) * L["caption_row"] / 2
        try:
            e.call("setTextFont", id=c["id"], family=LOOK["caption_font"])
        except EditsError as err:
            if "element not found" not in str(err):
                raise
            print(f"    Edits dropped «{c['text']}»: left out")
            continue
        kept.append(c)
        e.call("setTextStyle", id=c["id"], size=L["caption_size"], color="#FFFFFF")
        e.call("setEmphasis", id=c["id"], style="outline", color="#000000")
        e.call("setTextPosition", id=c["id"], x=SAFE_X, y=round(y, 4))
    return kept


def draw_overlay(scene: dict, pictures, movie: Path):
    """Render overlay.py's layer for a no-laptop take, from edit.json "scene" (+ resolved pictures)."""
    import overlay
    overlay.fonts(t.WORK)
    sc = overlay.Scene(scene["prompt"], scene["day"], scene["number"], reveal=scene["reveal"],
                       timer_start=scene["timer_start"], timer_end=scene["timer_end"], length=scene["length"],
                       face=scene["face"], reel_texts=reel_texts(scene["prompt"]), seed=scene["seed"],
                       first_caption=scene.get("first_caption"), pictures=pictures)
    return overlay.render(sc, movie, t.FFMPEG)


def overlay_pictures(e, folder, edit):
    """No-laptop takes: the pictures are drawn into the overlay (animated cards), so the overlay is
    rendered again with them and swapped in. Entries: {"file", "at", "seconds"?, "label"?, "fit"?, "focus"?: [x, y], "zoom"?}."""
    pics = []
    for p in edit.get("pictures", []):
        src = folder / "pictures" / p["file"]
        if not src.exists():
            sys.exit(f"Missing picture: {src}")
        pics.append({"path": str(src), "at": p["at"], "seconds": p.get("seconds", LOOK["picture_time"]),
                     "label": p.get("label", ""), "fit": p.get("fit"),
                     "focus": p.get("focus"), "zoom": p.get("zoom", 1.0)})
    # a new file each time (Edits may keep the old one cached under its name)
    old = Path(edit["overlay"])
    edit["overlay_version"] = edit.get("overlay_version", 1) + 1
    movie = MOVIES / "overlays" / f"{edit['overlay_stem']}.{edit['overlay_version']}.mov"
    print(f"    drawing the overlay again with {len(pics)} pictures …")
    draw_overlay(edit["scene"], pics, movie)
    got = e.call("replaceElementMedia", id=edit["overlay_id"], path=str(movie))
    edit["overlay_id"] = got.get("id", edit["overlay_id"])
    if old != movie and old.exists():
        old.unlink()
    edit["overlay"] = str(movie)
    return pics


def build_no_laptop(e, take, day, number):
    """A take found by ear (no laptop in shot): the same cut and captions as build(), but the titles,
    roulette and countdown come from overlay.py as one transparent video, and the captions go under
    his face."""
    clip = t.UNUSED / take["clip"]
    linked = link(clip)
    prompt = take["prompt"]
    folder = t.READY / f"jour-{day}" / f"{number}-{t.slug(prompt)}"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"Jour {day} · N°{number} · {prompt[:40]}"
    print(f"  building {name} (no laptop) …")

    if e.call("appState").get("screen") == "editor":
        e.call("closeProject")
    pid = e.call("newProject")["id"]
    e.call("setTitle", name=name)
    vid = e.call("importMedia", path=str(linked))["id"]
    full = e.call("clips")["clips"][0]["duration"]
    later = [x["start"] for x in t.load_json(t.WORK / "takes.json", {}).get(take["clip"], [])
             if x["start"] > take["start"]]
    hard_end = min([full, take["end"] + LOOK["past_timer"]] + later)
    e.call("trim", id=vid, side="right", deltaSeconds=round(full - hard_end, 3))
    e.call("trim", id=vid, side="left", deltaSeconds=round(take["start"], 3))
    length = hard_end - take["start"]

    caps = generate_captions(e)
    end = speech_end(caps, take["end"] - take["start"])
    if end is not None and length - end > 0.1:
        e.call("trim", id=vid, side="right", deltaSeconds=round(length - end, 3))
        length = end
        caps = [c for c in e.call("captions")["captions"] if c["startTime"] < length]
    caps = split_long(e, caps, NO_LAPTOP_LOOK["caption_max_chars"])
    e.call("setCaptionStyle", style=LOOK["caption_style"])

    face = face_box(clip, take["timer_start"], take["end"])
    L = NO_LAPTOP_LOOK
    cap_top = min(L["caption_max"], max(L["caption_min"], face[3] + L["beard"]))
    caps = caption_rows_no_laptop(e, caps, cap_top)

    # the animated layer: titles, roulette, prompt, countdown (pictures come later, with `english`)
    s = take["start"]
    reveal = take["landed"] - s
    after = [c["startTime"] for c in caps if c["startTime"] >= reveal - 0.3]
    scene = {"prompt": prompt, "day": day, "number": number, "reveal": round(reveal, 3),
             "timer_start": round(take["timer_start"] - s, 3), "timer_end": round(take["finished"] - s, 3),
             "length": round(length, 3), "face": [round(v, 3) for v in face],
             "first_caption": round(after[0], 3) if after else None, "seed": int(take["landed"] * 100)}
    stem = f"jour-{day}-{number}-{t.slug(prompt, 24)}"
    print(f"    drawing the overlay ({length:.0f} s) …")
    movie = draw_overlay(scene, [], MOVIES / "overlays" / f"{stem}.mov")
    ov = e.call("addOverlay", path=str(movie), startSeconds=0, x=0.5, y=0.5, scale=1)["id"]
    # the countdown's sound: ticks, then the heartbeat and the drone in the last 10 s
    import sfx
    wav = sfx.countdown_track(scene["timer_start"], scene["timer_end"], length, MOVIES / "overlays" / f"{stem}.wav")
    alias = e.call("importToMediaBin", path=str(wav))
    alias = alias.get("aliasId") or alias.get("id")
    placed = e.call("addMediaPanelItemsToTimeline", aliasIds=[alias], startTime=0)
    ids = re.findall(r"'(?:id|elementId)': '([0-9A-F-]{36})'", str(placed))
    sound_id = ids[0] if ids else None
    e.call("saveProject")

    edit = {
        "status": "edits", "editor": "edits", "layout": "no-laptop", "project_id": pid, "project_name": name,
        "date": dt.date.today().isoformat(), "day": day, "of_day": number,
        "clip": take["clip"], "source_start": s, "source_end": round(s + length, 2),
        "prompt": prompt, "heard": take.get("heard", ""), "prompt_sure": take.get("prompt_sure", True),
        "cues": {"reveal": take["landed"], "timer_start": take["timer_start"], "finished": take["finished"]},
        "face": [round(v, 3) for v in face], "caption_top": round(cap_top, 4),
        "overlay": str(movie), "overlay_stem": stem, "overlay_id": ov, "scene": scene, "sound": str(wav), "sound_id": sound_id,
        "title_ids": {},
        "captions": [{"id": c["id"], "start": round(c["startTime"], 2), "end": round(c["endTime"], 2),
                      "heard": c["text"], "fr": c["text"], "en": ""} for c in caps],
        "english_ids": [], "hashtags": [], "pictures": [], "picture_ids": [],
    }
    t.save_json(folder / "edit.json", edit)
    print(f"  → {folder}  ({len(caps)} caption lines, {length:.0f} s)")
    return folder


def cmd_edits(args):
    """N projects from the backlog, per-day (default 2) a day starting at Jour --day D (required: the
    user confirms the number first; it follows posting, not the calendar). Each is named for its Jour."""
    count = int(args[0]) if args and args[0].isdigit() else 1
    day = t.require_day(args)
    per_day = int(args[args.index("--per-day") + 1]) if "--per-day" in args else 2
    picks = [x for x in t.available_takes() if not x["reason"]][:count]
    if not picks:
        sys.exit("No unused takes left. Record more, or check `npm run tiktok -- backlog`.")
    e = Edits()
    for take in picks:
        while True:
            number = len(list((t.READY / f"jour-{day}").glob("*/edit.json"))) + 1
            if number <= per_day:
                break
            day += 1
        build(e, take, day, number)


def write_caption(folder, edit):
    tags = POST["base_tags"] + [h for h in edit.get("hashtags", []) if h not in POST["base_tags"]]
    line = POST["line"].format(day=edit["day"])
    if edit.get("of_day", 1) > 1:  # his format for a Jour's second video
        line = line.replace(f"Jour {edit['day']} ", f"Jour {edit['day']} · N°{edit['of_day']} · ", 1)
    text = (f"{line} {edit['prompt']}\n\n"
            f"{POST['format']}\n\n{' '.join(tags)}\n")
    (folder / "caption.txt").write_text(text)
    return text


def picture_size(path: Path):
    """Pixel width and height of an image (sips ships with macOS)."""
    out = t.subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(path)],
                           capture_output=True, text=True).stdout
    vals = dict(l.split(":") for l in out.splitlines() if ":" in l and "pixel" in l)
    return int(vals["  pixelWidth"]), int(vals["  pixelHeight"])


def place_pictures(e, folder, edit):
    """Each entry of edit.json "pictures" ({"file", "at", "seconds"?, "slot"?: "left"/"right" for a
    pair}) goes on screen top left from "at" (video seconds) for a few seconds. Files are in the
    folder's pictures/; Edits can only read ~/Movies, so they're hard-linked there."""
    existing = {el["id"] for el in e.call("elements", fields=["id"], limit=1000)["elements"]}
    for old in edit.get("picture_ids", []):
        if old in existing:
            e.call("selectById", id=old, addToSelection=False)
            e.call("delete")
    ids = []
    titles_end = sum(LOOK["format_time"])
    length = edit["source_end"] - edit["source_start"]
    for pic in edit.get("pictures", []):
        src = folder / "pictures" / pic["file"]
        linked = MOVIES / "pictures" / f"{folder.parent.name}-{folder.name}-{pic['file']}"
        linked.parent.mkdir(parents=True, exist_ok=True)
        if linked.exists():
            linked.unlink()
        os.link(src, linked)
        slot = pic.get("slot")
        no_laptop = edit.get("layout") == "no-laptop"
        width = LOOK["pair_width"] if slot else (NO_LAPTOP_LOOK["picture_width"] if no_laptop else LOOK["picture_width"])
        x = LOOK["pair_x"][slot == "right"] if slot else (NO_LAPTOP_LOOK["picture_x"] if no_laptop else LOOK["picture_x"])
        w, h = picture_size(src)
        height = width * (h / w) * (9 / 16)  # as a share of the frame's height
        if no_laptop:  # left of his face, between the prompt title and the countdown ring
            top, bottom = NO_LAPTOP_LOOK["picture_band"]
        else:  # the free band between the top of the safe area and the captions: centred in it
            top, bottom = SAFE["top"] + 0.02, min(edit["laptop_top"] - LOOK["picture_gap_above_captions"], SAFE["bottom"])
        if height > bottom - top:  # too tall for the space: shrink it to fit
            width *= (bottom - top) / height
            height = bottom - top
        y = round((top + bottom) / 2, 4)
        at = max(pic["at"], titles_end)
        seconds = min(pic.get("seconds", LOOK["picture_time"]), length - at)
        if seconds < 1:
            continue
        el = e.call("addOverlay", path=str(linked), startSeconds=round(at, 2), x=x, y=y,
                    scale=round(width, 4))["id"]
        default = 3.0  # Edits gives a still 3 s
        if abs(seconds - default) > 0.05:
            e.call("trim", id=el, side="right", deltaSeconds=round(default - seconds, 3))
        e.call("setMask", id=el, shape="rectangle", sizeW=1, sizeH=1, centerX=0.5, centerY=0.5,
               cornerRadius=LOOK["picture_corner"])
        ids.append(el)
    edit["picture_ids"] = ids
    return ids


def cmd_caption(args):
    folder = Path(args[0]).resolve()
    edit = t.load_json(folder / "edit.json", None)
    print(write_caption(folder, edit))


def cmd_english(args):
    folder = Path(args[0]).resolve()
    edit = t.load_json(folder / "edit.json", None)
    if not edit or edit.get("editor") != "edits":
        sys.exit("Not an Edits project folder (make one with `npm run tiktok -- edits`).")
    missing = [c["heard"] for c in edit["captions"] if not c["en"].strip()]
    if missing:
        sys.exit(f"{len(missing)} lines have no English yet, e.g. «{missing[0]}».")
    e = Edits()
    open_project(e, edit["project_id"], edit["project_name"])
    existing = {el["id"] for el in e.call("elements", fields=["id"], limit=1000)["elements"]}
    # rerunnable: drop the English lines added last time
    for old in edit["english_ids"]:
        if old in existing:
            e.call("selectById", id=old, addToSelection=False)
            e.call("delete")
    new_ids = []
    top = edit.get("laptop_top")
    for c in edit["captions"]:
        if c["fr"] != c["heard"]:
            e.call("editCaption", id=c["id"], text=c["fr"])
        if edit.get("layout") == "no-laptop":  # under the French row(s)
            L = NO_LAPTOP_LOOK
            y = edit["caption_top"] + rows(c["fr"], L["caption_row_chars"]) * L["caption_row"] + L["en_gap"] + L["en_row"] / 2
        else:
            y = top - LOOK["en_above_laptop"]
        size = NO_LAPTOP_LOOK["english_size"] if edit.get("layout") == "no-laptop" else LOOK["english_size"]
        new_ids.append(styled_text(e, c["en"], c["start"], round(c["end"] - c["start"], 3),
                                   LOOK["english_font"], size,
                                   y, outline=True, colour=LOOK["english_colour"]))
    pics = overlay_pictures(e, folder, edit) if edit.get("layout") == "no-laptop" else place_pictures(e, folder, edit)
    e.call("saveProject")
    edit.update(english_ids=new_ids, status="english")
    t.save_json(folder / "edit.json", edit)
    print(f"  {len(new_ids)} English lines and {len(pics)} pictures added to «{edit['project_name']}» in Edits.")
    write_caption(folder, edit)
    print(f"  caption.txt written")


def cmd_renumber(args):
    """`renumber <folder> --day D --number N`: when posting slipped (he posted only one of a Jour's
    two), move a built video to another Jour/N°: folder, edit.json, Edits project name, the Jour title
    burned into the overlay (no-laptop takes) and caption.txt. Renumber the latest first so folders
    don't collide."""
    folder = Path(args[0]).resolve()
    day = int(args[args.index("--day") + 1])
    number = int(args[args.index("--number") + 1])
    edit = t.load_json(folder / "edit.json", None)
    if edit.get("status") == "posted":
        sys.exit("Already posted: leave it as it is.")
    dest = t.READY / f"jour-{day}" / f"{number}-{folder.name.split('-', 1)[1]}"
    taken = [f for f in dest.parent.glob(f"{number}-*") if f != folder] if dest.parent.exists() else []
    if taken:
        sys.exit(f"{taken[0]} holds Jour {day} N°{number}: renumber that one first.")
    if t.shutil.disk_usage(MOVIES).free < 300e6:
        sys.exit("Less than 300 MB free on the disk: free some space first (the overlay is redrawn).")
    name = f"Jour {day} · N°{number} · {edit['prompt'][:40]}"
    e = Edits()
    open_project(e, edit["project_id"], edit["project_name"])
    if edit.get("layout") != "no-laptop":
        sys.exit("Only no-laptop takes for now (the laptop layout's titles are Edits text: edit them there).")
    edit.update(day=day, of_day=number, project_name=name)
    edit["scene"].update(day=day, number=number)
    edit["overlay_stem"] = re.sub(r"^jour-\d+-\d+-", f"jour-{day}-{number}-", edit["overlay_stem"])
    overlay_pictures(e, folder, edit)
    e.call("renameProject", id=edit["project_id"], name=name)
    e.call("saveProject")
    t.save_json(folder / "edit.json", edit)
    write_caption(folder, edit)
    if dest != folder:
        dest.parent.mkdir(parents=True, exist_ok=True)
        folder.rename(dest)
        if not any(folder.parent.iterdir()):
            folder.parent.rmdir()
    print(f"  → {name}  ({dest.relative_to(t.READY)})")


if __name__ == "__main__":
    {"edits": cmd_edits, "english": cmd_english, "caption": cmd_caption, "renumber": cmd_renumber}[sys.argv[1]](sys.argv[2:])
