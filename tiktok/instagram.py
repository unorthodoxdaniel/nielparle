"""`instagram <export folder>`: read an Instagram data export (HTML, French) and write the
posts' and stories' numbers to video-content/stats/ (outside git).

Only the reel and story insights and the times of his own comments are read: messages, searches,
payment and login data are never opened, and other people's usernames are not kept.

- instagram-posts.json: per reel: Jour, N°, format, topic, posted (UTC), plays, reach, likes,
  comments (total, his own replies estimated, others'), shares, saves, caption.
- instagram-stories.json: per story: reach, impressions, taps forward/back, exits, profile visits…
- instagram-account.json: the account-wide totals and audience (aggregates only).

The export doesn't say which post a comment is on: each of his replies is given to the latest post
before it, so `my_replies_est` is an estimate. The export shows times at UTC−8 (its header's
<time datetime> is UTC); they're stored in UTC. The analysis itself lives in stats/findings.md.
"""
import bisect
import html
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

import tiktok as t

STATS = t.CONTENT / "stats"
MONTHS = {"jan": 1, "janv": 1, "fév": 2, "févr": 2, "feb": 2, "mar": 3, "mars": 3, "avr": 4, "apr": 4,
          "mai": 5, "may": 5, "juin": 6, "jun": 6, "juil": 7, "jul": 7, "aoû": 8, "août": 8, "aug": 8,
          "sep": 9, "sept": 9, "oct": 10, "nov": 11, "déc": 12, "dec": 12}
REEL_FIELDS = {"Horodatage d’importation": "posted", "Durée": "seconds", "Comptes atteints": "reach",
               "Lectures sur Instagram": "plays", "Mentions J’aime sur Instagram": "likes",
               "Commentaires sur Instagram": "comments", "Partages sur Instagram": "shares",
               "Enregistrements sur Instagram": "saves"}
STORY_FIELDS = {"Timestamp de la création": "posted", "Comptes touchés": "reach", "Impressions": "impressions",
                "Navigation": "navigation", "Avances": "forwards", "Retour": "backs",
                "Story suivante": "next_story", "Abandons": "exits", "Partages": "shares",
                "Réactions": "reactions", "Visites du profil": "profile_visits", "Réponses": "replies",
                "Followers en plus": "follows", "Appuis sur des liens externes": "link_taps"}
ACCOUNT_PAGES = ("profiles_reached", "content_interactions", "audience_insights")


def text(path):
    """The page's text, cells separated by |."""
    page = path.read_text()
    page = re.sub(r"<style.*?</style>|<script.*?</script>", "", page, flags=re.S)
    return re.sub(r"\|+", "|", html.unescape(re.sub(r"<[^>]+>", "|", page)))


def utc_offset(path):
    """Hours to add to the export's shown times to get UTC (from its header's <time>)."""
    page = path.read_text()
    m = re.search(r'<time datetime="(\d{4}-\d\d-\d\dT\d\d:\d\d)Z">[^<]*?(\d+):(\d\d) \(UTC\)', page)
    if not m:
        return 8
    real = datetime.fromisoformat(m.group(1))
    return round(((real.hour - int(m.group(2))) % 24 + (real.minute - int(m.group(3))) / 60))


def when(shown, offset):
    m = re.match(r"(\w+)\.? (\d+), (\d{4}) (\d+):(\d+) (am|pm)", shown.strip())
    mon, day, year, hour, minute, ampm = m.groups()
    hour = int(hour) % 12 + (12 if ampm == "pm" else 0)
    return datetime(int(year), MONTHS[mon.lower()], int(day), hour, int(minute)) + timedelta(hours=offset)


def number(s):
    digits = re.sub(r"[^\d]", "", s)
    return int(digits) if digits else None


def pairs(parts, names):
    return {names[p]: parts[i + 1] for i, p in enumerate(parts[:-1]) if p in names}


def topic(caption):
    if "Questions rapides" in caption:
        m = re.search(r"(\d+) questions", caption)
        return f"Questions rapides ({m.group(1) if m else '?'} questions)"
    body = re.sub(r"Jour \d+[^\n]*?de publications jusqu'à ce que je parle couramment français\.\s*🇫🇷?", "", caption)
    body = re.sub(r"#\S+|(?i:exercices de spontanéité)|Day \d+ of posting till I speak French fluently\.|"
                  r"Jour \d+\s*[·:.]?\s*(N°\d\s*[·.]?)?|N°\d|Source audio:.*", "", body)
    return " ".join(body.split()) or None


def reels(root, offset):
    out = []
    for block in text(root / "logged_information/past_instagram_insights/reels.html").split("|Miniature du média|")[1:]:
        parts = block.split("|")
        caption = parts[parts.index("Légende") + 1].strip() if "Légende" in parts else ""
        f = pairs(parts, REEL_FIELDS)
        r = {"posted": when(f.pop("posted"), offset), "caption": caption}
        r.update({k: number(v) for k, v in f.items()})
        out.append(r)
    return sorted(out, key=lambda r: r["posted"])


def stories(root, offset):
    out = []
    for block in text(root / "logged_information/past_instagram_insights/stories.html").split("|Miniature du média|")[1:]:
        f = pairs(block.split("|"), STORY_FIELDS)
        s = {"posted_utc": when(f.pop("posted"), offset).isoformat(timespec="minutes")}
        s.update({k: number(v) for k, v in f.items()})
        out.append(s)
    return sorted(out, key=lambda s: s["posted_utc"])


def my_comment_times(root, offset, me):
    page = root / "your_instagram_activity/comments/post_comments_1.html"
    if not page.exists():
        return []
    times = []
    for block in text(page).split("|Comment|")[1:]:
        f = pairs(block.split("|"), {"Media Owner": "owner", "Time": "time"})
        if f.get("owner") == me and "time" in f:
            times.append(when(f["time"], offset))
    return sorted(times)


def account(root):
    """Account-wide label/value pairs (aggregates only)."""
    out = {}
    for name in ACCOUNT_PAGES:
        page = root / f"logged_information/past_instagram_insights/{name}.html"
        if page.exists():
            parts = text(page).split("|")
            start = parts.index("Période") if "Période" in parts else 0
            out[name] = dict(zip(parts[start:-1:2], parts[start + 1::2]))
    return out


def cmd_instagram(args):
    if not args:
        sys.exit("usage: instagram <export folder> [--me nielparle]")
    root = Path(args[0]).expanduser().resolve()
    me = args[args.index("--me") + 1] if "--me" in args else "nielparle"
    reels_page = root / "logged_information/past_instagram_insights/reels.html"
    if not reels_page.exists():
        sys.exit(f"No reel insights in {root} (expected the HTML export).")
    offset = utc_offset(reels_page)
    rs = reels(root, offset)
    times = [r["posted"] for r in rs]
    replies = [0] * len(rs)
    for c in my_comment_times(root, offset, me):
        i = bisect.bisect_right(times, c) - 1
        if i >= 0:
            replies[i] += 1
    posts = []
    for i, r in enumerate(rs):
        cap = r["caption"]
        jour = re.search(r"Jour (\d+)", cap)
        jour = int(jour.group(1)) if jour else None
        n = re.search(r"N°\s*(\d)", cap)
        second = bool(n and n.group(1) == "2") or (i and jour and posts[-1]["jour"] == jour)
        comments = r.get("comments")
        posts.append({
            "jour": jour, "number": 2 if second else 1,
            "format": "rapid fire" if "Questions rapides" in cap else "shadowing" if "hadowing" in cap else "normal",
            "posted_utc": r["posted"].isoformat(timespec="minutes"),
            "hours_since_previous_post": round((r["posted"] - times[i - 1]).total_seconds() / 3600, 1) if i else None,
            "topic": topic(cap),
            **{k: r.get(k) for k in ("seconds", "reach", "plays", "likes")},
            "comments_total": comments, "my_replies_est": replies[i],
            "comments_from_others_est": None if comments is None else max(0, comments - replies[i]),
            **{k: r.get(k) for k in ("shares", "saves")},
            "caption": cap,
        })
    STATS.mkdir(parents=True, exist_ok=True)
    source = f"Instagram data export in {root.name}"
    notes = ["plays = 'Lectures sur Instagram'; the app's view count runs a little higher and keeps growing",
             "my_replies_est: his own comments, each given to the latest post before it (the export doesn't say which post)",
             "numbers are as of the export: a video posted the day before is still growing"]
    t.save_json(STATS / "instagram-posts.json", {"source": source, "notes": notes, "posts": posts})
    t.save_json(STATS / "instagram-stories.json", {"source": source, "stories": stories(root, offset)})
    t.save_json(STATS / "instagram-account.json", {"source": source, **account(root)})
    normals = sorted(p["plays"] for p in posts if p["format"] == "normal" and p["plays"] and (p["jour"] or 0) >= 66)
    print(f"  {len(posts)} reels, {len(stories(root, offset))} stories → {STATS}")
    if normals:
        print(f"  normal videos since Jour 66: median {normals[len(normals) // 2]} plays ({len(normals)} videos)")
    print("  Add what you learn to stats/findings.md.")


if __name__ == "__main__":
    cmd_instagram(sys.argv[1:])
