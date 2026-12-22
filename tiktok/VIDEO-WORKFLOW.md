# TikTok prep: workflow

Turns raw roulette takes into finished, ready-to-post videos for @nielparle. You record, drop the
clips in a folder, and pick finished videos out of another folder to upload anywhere (TikTok,
Instagram, YouTube Shorts). No editing in the app.

## Folders (`video-content/`, in the main checkout, never in git)

| folder               | what's in it                                                                 |
|----------------------|------------------------------------------------------------------------------|
| `unused footage/`    | every clip you record, straight off the phone                                |
| `used footage/`      | clips that went out (moved there automatically by `scan`, `posted` and `skip`; `archive` does it on its own) |
| `not usable/`        | discarded clips, kept for you to look over: duds you skipped, spins you never answered (no timer), timers stopped early |
| `reference footage/` | videos that went live; used to know which prompts are already done            |
| `ready/jour-<N>/<n>-…/`| one folder per video: `caption.txt`, `edit.json` (and `video.mp4`, `captions.srt` from the render route) |
| `.work/`             | caches (screen readings, audio, fonts); safe to delete                        |

What's kept in git is [`ledger.json`](ledger.json): every prompt that's been posted, so a prompt is
never used twice. Parlons is only read from, never changed.

## Daily routine

1. Drop new clips into `unused footage/`, then `npm run tiktok -- scan`. It reads the laptop screen in
   every clip (Apple's text recognition) and finds each take: from the roulette spin that landed on
   the prompt to the end of the timer. Spins you skipped, timers you stopped early (under 20 s),
   prompts already posted and repeats in the backlog are left out.
2. Ask Claude: **"prep the TikToks"** (or run `npm run tiktok -- next 2 --day 83`, after confirming
   the Jour number, see below). That makes one folder per video in `ready/<today>/`, numbered N° 1, N° 2, … and transcribes it (Whisper, offline).
3. **Captions check.** Claude goes through `edit.json`: fixes Whisper's mishearings (your own French
   stays exactly as you said it), notes corrections for later (hidden while `caption.corrections`
   is 0 in `VIDEO-DESIGN.md`), and writes the comment question. You
   get a short list of the corrections in chat; say "ok" or change any of them. To read it yourself:
   `npm run tiktok -- review`.
4. `npm run tiktok -- render ready/<date>/<folder>` burns everything in (about 3–4 minutes a video).
5. Upload `video.mp4`, paste `caption.txt`. Then `npm run tiktok -- posted ready/<date>/<folder>`
   logs the prompt and moves the clip to `used footage/` once all its takes are used.

`scan`, `posted` and `skip` also clear out any other clip that's done with (no take left to use,
none still being edited), so `unused footage/` only ever holds what's left to post: to
`used footage/` if something from it went out, to `not usable/` if nothing did (every take skipped
or stopped early, or no take at all: a spin you never answered). A dud take that was never built
(phone died, nothing said): `npm run tiktok -- skip IMG_1234.MOV`.

`npm run tiktok -- backlog` shows what's left. Don't like a take? `npm run tiktok -- skip <folder>`
and it's never offered again. Posted the day's first video from the app? `next 1 --number 2` makes
the next one N° 2.

### Which Jour number? Always confirm first

Jour numbers follow **posting**, not the calendar: some days there's no post, or only one. The
ledger remembers the last posted number (`npm run tiktok -- day` shows it; `day 90` sets it if you
posted without the tool) and the next video is that + 1. The number is burned into the video, so it
is **never guessed**: `edits` and `next` refuse to run without `--day N`. Whoever runs this (you,
Claude, Codex) first says "next is Jour 83, right?" and waits for a yes. `posted` moves the last
number forward.

When posting slips (he posted only N°1 of a Jour, so the built videos after it are one slot ahead),
`npm run tiktok -- renumber <folder> --day D --number N` moves a built no-laptop video to another
Jour/N°: folder, `edit.json`, the Edits project name, the Jour title in the overlay and
`caption.txt`. Renumber the latest video first so folders don't collide. A Jour's N°2 post text
reads `Jour N · N°2 · de publications…`.

### In Edits (Instagram's editor on the Mac)

Keep Edits open (its automation setting on), then ask Claude: **"prep the TikToks in Edits"**.
Claude confirms the Jour number with you first (see above).

1. `npm run tiktok -- edits 6 --day 83` makes one Edits project per take, two per Jour from 83 (so 6
   takes = Jour 83, 84, 85), each named for the Jour it goes out: `Jour 83 · N°1 · prompt`,
   `Jour 83 · N°2 · …`. Folders are `ready/jour-83/…`.
   Each has the clip cut from the roulette spin to 2 s after your last word (past the timer if you
   kept talking), the Jour title in Advercase with the English line under it and, on a Jour's
   second video, "N°2" in pale yellow (none on N°1, in case only one goes out), "exercices de
   spontanéité", and French captions from Edits' own auto-captions (free, and exactly what you
   said), small and just above the laptop. `--per-day 1` for one a day.
2. Claude reads the captions in `ready/jour-<N>/<folder>/edit.json`, writes the English under each
   line (what you meant, short, natural English, in pale yellow so it reads apart from the white
   French) and fixes only words Edits misheard.
3. `npm run tiktok -- english <folder>` puts the English lines into the project and writes
   `caption.txt` next to it, ready to paste:
   `Jour N de publications jusqu'à ce que je parle couramment français. 🇫🇷 <prompt>`, then
   `Exercices de spontanéité`, then 5 hashtags (`#apprendrelefrançais #français #francophone` plus
   two about the prompt's topic, from `hashtags` in `edit.json`). `npm run tiktok -- caption
   <folder>` rewrites just the caption. The fixed parts are `POST` in [`edits.py`](edits.py).
   It also puts in any **pictures** listed in `edit.json` (see below).
4. Check the project in Edits, export or post from there, then `npm run tiktok -- posted <folder>`.

Edits can only open files in `~/Movies`, so clips are hard-linked into `~/Movies/nielparle` (no
extra disk space). Edits keeps a 1080p playback proxy of everything it imports in
`~/Movies/Edits/Libraries/…/Media/Proxies` (about 1 GB per overlay, ~400 MB per clip), and keeps it
even after the file is gone. So `english` and `renumber` only redraw an overlay when its scene,
pictures or `overlay.py` changed (`overlay_key` in `edit.json`), and deleting a project after posting
frees its proxies. The look (fonts, sizes, positions) is `LOOK` in [`edits.py`](edits.py).

**Safe zone.** TikTok, Reels and Shorts cover the top of the frame (tabs, Reels title), a column on
the right (like, comment, share) and the bottom (username, caption, music). Every title, caption and
picture stays inside `SAFE` in [`edits.py`](edits.py): 14% down from the top, 6% in from the left,
16% in from the right, and above the bottom 34%. Text is centred on that area, so it sits slightly
left of the frame's middle, clear of the buttons.

**Pictures.** Where it helps the point, a picture of what he's talking about: both consoles for
"PS5 or Xbox?", a game's poster when he names it. Since Jour 113 also everyday things he names
that a picture makes vivid (a dog, a baby, a phone, a diary), left to Claude's judgement: one or two
where they land, not every noun. Not every video needs one; never force it. They
go top left, over the room (he sits on the right), from the moment he says it, for about 3.5 s, never
during the opening titles, with rounded corners. Two named together sit side by side.

#### Without the laptop in shot (from Jour 108)

Takes filmed with the laptop out of frame are found **by ear**: `scan` reads the screen first and,
finding no timer, listens for Parlons' own chimes ([`cues.py`](cues.py)): the reveal (520→780 Hz)
when the roulette lands, and the end chime (660→880 Hz) when the minute is up. The timer start is
the end chime minus 60 s; the spin starts 4.7 s before the reveal. The prompt is what he reads out
after the reveal, transcribed and matched to the Parlons bank (`prompt_sure` in the take says whether
it matched; check `heard` if not). A spin with no end chime after it is left out (stopped early).

`edits` builds these differently ([`overlay.py`](overlay.py) draws one transparent HEVC layer that
Edits plays over the clip, and [`face.swift`](face.swift) finds his face to place things around it):

- **0 → reveal** (frame 0 is already mid-spin, a blur, so no prompt reads as the one he answers): the Jour title at the top (a Jour's second video reads "Jour 113 (N°2)", the N° in pale yellow
  beside the number); in the lower third, on a soft dark band, a reel
  of prompts from the same theme that clicks over with the app's 70 ticks, landing on the real prompt
  on the reveal chime.
- **reveal**: a small pop, a short hold while he reads it out (it leaves before his first caption
  arrives there), then it flies up and shrinks into the title slot (where the Jour title was), and
  stays for the whole video. "exercices de spontanéité" shows under it for 3 s.
- **the minute**: a countdown ring left of his face, over the wall: green → amber (from ~35 s) → red
  (from ~17 s), a pulse every 15 s, and in the last 10 s the number pops every second and the frame
  edges flush red; it shakes in the last 5 s and collapses at zero.
- **sound** ([`sfx.py`](sfx.py), one WAV added under the clip): a quiet clock tick each second that
  slowly gets louder, then in the last 10 s louder ticks, a heartbeat thump and a rising drone, ticks
  twice a second for the last 3 s, and silence at zero (the app's own chime is in the recording).
  Turn it down in Edits with the clip's volume if it fights his voice.
- **pictures**: as cards top left (rounded, labelled, popping in; one that arrives while another is
  up lands on top of it, e.g. the actor who replaced the first). They're drawn into the layer, so
  `english` draws the layer again with them and swaps it in. Same `pictures` entries as before, plus
  an optional `"label"` (shown under the card) and `"fit": "contain"` for logos (wide pictures get
  it anyway).
- **captions**: Edits' French auto-captions just under his beard (top of the row 4.5 % below the face
  box, kept between 61 % and 68 % of the frame), the English under them.

**From Jour 112 (4K, sat further back)** there's more room, so:

- everything is **centred on the frame** (not the safe area; `centre_x`), and bigger: "Jour N" large on
  its own line with the rest under it, the landed prompt at up to 60 px (long ones shrink to fit
  `title_max_h`).
- the roulette spins in a **Mac-style window card** (traffic-light dots; its title bar says the stakes:
  "question au hasard · 60 secondes"), so the reel needs no text shadows. On landing the card fades
  and the prompt flies up to the title slot, picking up its shadow as it reaches the video.
- **frame 0 is complete** (title and card already up, settling with a slight zoom), since it's the
  thumbnail in the feed.
- captions sit lower, at a fixed height over his arm and the desk (`caption_top_fixed`), centred.
- **zooms** on the video (`ZOOM` and `zoom_plan` in `edits.py`, keyframes on the clip, centred on his
  face): the first frame starts pushed in and eases out; a slow push during the spin and a punch on
  the reveal; while he talks, wide (1.0) and medium (1.10) framings alternate at the start of a phrase
  every 2.6–4.5 s with a slow drift; a pause of 1.4 s+ gets a slow push to his thinking face (at most
  every 7 s); an "euh"/"bah"/"ouf" a quick punch (at most every 8 s); the last 10 s of the minute a
  steady push to 1.16. Claude adds punches for a point that needs one in `edit.json` `"zooms"`:
  `{"at": 31.2, "scale": 1.25, "hold": 1.2}` (`english` applies them). Edits' caption words have
  no timings, so fillers are placed by their position in the caption.

The look is `NO_LAPTOP` in `overlay.py` and `NO_LAPTOP_LOOK` in `edits.py`. The fonts are Edits' own
(Advercase, Instagram Sans Condensed), copied from its cache into `video-content/.work/fonts`. The
layer can't be edited in Edits: change the look and run `edits` again for that take.

#### For an AI agent doing this (Claude, Codex, …)

"Prep the TikToks in Edits" means:

1. Check Edits is reachable: `.venv/bin/python tiktok/edits_client.py` prints `"home"` or
   `"editor"`. If it can't connect, ask for Edits to be opened. Outside Claude Code, set
   `EDITS_URL` (e.g. `http://127.0.0.1:19501/mcp`) and `EDITS_TOKEN` from Edits' connect command.
2. New clips in `unused footage/`? Run `npm run tiktok -- scan`. Then `npm run tiktok -- backlog`.
   **Ask him which Jour number to start at** (`npm run tiktok -- day` shows last posted + 1: say
   "next is Jour 83, right?") and wait for his yes. Never guess it. Then build what's asked:
   `npm run tiktok -- edits <N> --day <D>` (two per Jour; `--per-day 1` if he posts once a day).
3. For each new folder in `ready/jour-<N>/`, edit `edit.json` → `captions[]`:
   - `fr`: leave it as `heard`, except words the caption model clearly misheard (nonsense, or
     the on-screen prompt read aloud wrongly). **Never correct his French**: grammar mistakes,
     restarts and "euh" stay. Mistakes are left on purpose so native speakers correct them in
     the comments.
   - `en`: what he meant, in natural, casual English, one line per caption, about 45 characters
     at most (longer lines wrap onto the laptop). Keep hesitations light ("uh…"). Not word for
     word.
   - `hashtags`: two hashtags about the prompt's topic, in French (e.g. `["#cinéma", "#films"]`).
   - `pictures` (optional): for things he names that a picture makes clearer (consoles, games,
     films, and everyday nouns like a dog or a baby when they carry the story; your call), save an image in `<folder>/pictures/` (found anywhere on the web; posters
     and box art, or product shots on a transparent background; a logo with transparent
     text goes on a plain card, dark or light, whichever it reads on) and add
     `{"file": "ps5.png", "at": 14.2}`, `at` being when he first says it (the caption's `start`),
     optionally `"seconds"` (default 3.5) and `"slot": "left"`/`"right"` for two shown together.
     Leave it empty when nothing concrete comes up. No-laptop takes: add a `"label"` (the name), and
     for "X was replaced by Y" show both: Y's card arriving while X's is still up stacks on top.
     **Show the thing as it appears in what he's talking about**: an actor in the role (a film
     still, the character in costume, the poster), not a red-carpet photo. He's fine with copyrighted
     stills on Reels. **Search the whole web, not just wikis**: web-search e.g. "Liam Hemsworth
     Geralt still", open the news/entertainment articles it finds (PC Gamer, GamesRadar, Inverse…)
     and download their `og:image` (the article's lead image, usually an official press still at
     ~1200 px); Wikipedia's article images also work. Look at a contact sheet of the candidates
     before choosing (no split frames, the face visible). Some sites (fan wikis, TMDB) block
     scripts with a bot check: don't fight it, use another source, or as a last resort tell him
     which ones to drop into `pictures/` himself. `"focus": [x, y]` (0–1 in the picture) centres the crop on the
     person, `"zoom": 1.5` crops in tighter.
   - `zooms` (no-laptop takes, optional): a punch where an idea lands or a line is funny,
     `{"at": <caption start>, "scale": 1.25, "hold": 1.2}`. Two or three a video at most.
4. `npm run tiktok -- english <folder>` for each (it also writes `caption.txt`), then list the
   projects for review. Don't
   export or post: he reviews in Edits first.
5. Dud takes (phone died, a prompt he spun but never answered, nothing worth posting): after
   checking what was said, `npm run tiktok -- skip IMG_1234.MOV [start]`, which moves the clip to
   `not usable/` for him to look over. Mention them to him.
6. After he posts one: `npm run tiktok -- posted <folder>`. If he says a prompt went out
   without the tool, add it to `tiktok/ledger.json` → `covered` so it's never built again.

### Going back to the app

`render <folder> --clean` also writes `clean.mp4`: the same cut with no text. Upload that, paste
`caption.txt`, and add text and auto-captions in TikTok as before. `captions.srt` has the corrected
captions if a platform takes subtitle files (YouTube does).

## Design

Everything about how the videos look (colours, fonts, sizes, timings, the words on the cards) lives
in [`VIDEO-DESIGN.md`](VIDEO-DESIGN.md). The renderer reads it on every render, so edit it there.
What the project is for: [`VIDEO-PROJECT.md`](VIDEO-PROJECT.md).

## Setup (once per machine)

```
npm install
npm run tiktok:setup
```

Needs macOS (Apple text recognition, `swiftc`). Whisper's `large-v3-turbo` model (~1.6 GB)
downloads on first use. The parlons prompt bank is read with its public key from `~/parlons/.env`,
or from `PARLONS_SUPABASE_URL` / `PARLONS_SUPABASE_KEY`; it's only used to spell a prompt exactly.

### Rapid fire: "Questions rapides" (from Jour 118)

A series inside the series: from Jour 118 a Jour's N°1 is a Parlons *Questions rapides* session (10 s
per question) and N°2 a normal take, filmed in the same beanie. He doesn't read the questions out;
he screenshots Parlons' session history (questions, end time, speaking time), and the clips and
screenshots go in `video-content/rapid fire/` (not `unused footage/`, so `scan` leaves them alone).
`rapid fire/plan.json` lists each clip's questions in order with the English (from the screenshots,
matched by time). A clip with no clock ticks was recorded with Parlons' sound off: don't use it.

`npm run tiktok -- rapid IMG_3125 --day 118 [--number 1]` ([`rapid.py`](rapid.py)) finds each
question's start from Parlons' 740 Hz question beep (filling the ones his voice covers on the
10.04 s grid, checked against the plan's count), starts the video on the first question (no
countdown), leaves out a last question he stopped the recording in, and builds the Edits project:
the heading "Puis-je répondre en 10 secondes ? / Can I answer in French in 10 seconds?", a marquee "Jour N de publications…"
under it, the question and its English in the lower third straight on the video over a soft dark
fade (his pick over the roulette's window card, which `RAPID["card"]` brings back), a 10 s ring
left of his face with "3/7" under it (red flush and shake in the last 3 s), and a zoom punch on
each new question.

**His answers: the normal series' captions.** The build runs Edits' French auto-captions and sets
them under the question block. As for a normal video: check each line in `edit.json` (fix only
mishearings, and lines where he reads a question aloud to the question's wording), write the
English, then `npm run tiktok -- english <folder>`. (The custom word-by-word subtitles from Jour 118
are gone: they missed things he said.)

### Short roulette tests (from Jour 119)

- Rapid fire opens on a spin: the video starts `RAPID["spin"]` (3 s, the app's countdown) before
  question 1. From Jour 121 the reel whirls fast (`fast_gap`) for most of it, then a brief slow-down
  (`tail_gaps`) lands on question 1 on its beep (ring pops in then). His idea: the fast part is the
  intriguing one. The clip's audio is replaced until then by the app's own clicks, re-laid on the
  reel's ticks, and its landing chime (`tiktok/sounds/roulette-full.wav`, a full spin from a normal take).
  (Jour 119–120 used 2.2 s of the app's slow last clicks, `sounds/roulette-landing.wav`.)
- Normal videos keep the full 5 s roulette: Jour 119's 2.5 s cut dropped to ~300 views; Jour 120 with 5 s
  was back over 1k in 2 h.
- Heading: "Puis-je répondre en 10 secondes ?" / "Can I answer in French in 10 seconds?".
  `0` starts on the first beep as before.
- A normal video can start closer to the landing: `edits.LOOK["roulette_lead"] = 2.5` (seconds before
  the landing; the default `None` keeps the full 5 s). Jour 119 N°2 was built that way; its
  edit.json records `"roulette_lead"`.


## How the videos perform (Instagram export)

Request the data export from Instagram (HTML, any language: the parser expects the French labels it was
written for), then:

```
npm run tiktok -- instagram ~/Downloads/instagram-nielparle-<date>-<id>
```

[`instagram.py`](instagram.py) reads only the reel and story insights, the account totals and the
times of his own comments. Messages, searches, payment and login data are never opened, and other
people's usernames aren't kept. It writes `video-content/stats/instagram-posts.json` (per reel: Jour,
N°, format, topic, time posted in UTC, plays, reach, likes, comments with his own replies estimated
apart, shares, saves), `instagram-stories.json` and `instagram-account.json`. The analysis (baselines,
what made Jour 89 break out, the rapid-fire tests) is kept by hand in `video-content/stats/findings.md`:
read it before suggesting a test, and add to it when a result comes in. All of it stays outside git.
Don't upload the export or anything from it.
