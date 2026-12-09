"""Finds takes by ear, for clips filmed without the laptop in shot (since Jour 108).

Parlons plays synthesised cues (parlons/src/lib/sound.ts), loud enough for the phone to hear:
  reveal    520 Hz then 780 Hz 65 ms later, when the roulette lands (4.7 s after the spin starts)
  finished  660 Hz then 880 Hz 230 ms later, when the speaking timer runs out
Starting the timer makes no sound, so it's worked out backwards: the end chime minus the speaking
time (60 s). A spin with no end chime after it was stopped early or never answered.

The prompt can't be read off a screen, so it's heard instead: he reads it out after the reveal; that
stretch is transcribed and matched against the Parlons prompt bank (exact spelling from the bank).
"""
import subprocess

import numpy as np

SR = 16000
HOP = 0.005
SPEAKING = 60.0   # the timer he uses
SPIN = 4.7        # Parlons' spin, ending on the reveal chime
THRESHOLD = 0.18  # share of the sound in the cue's two notes (speech rarely holds both)


def audio(clip, ffmpeg):
    raw = subprocess.run([str(ffmpeg), "-loglevel", "error", "-i", str(clip), "-ac", "1", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def _tone(x, freq, win=0.05):
    """How much of the sound is this one frequency, every HOP seconds (0–~0.5)."""
    n, h = int(win * SR), int(HOP * SR)
    w = np.hanning(n) * np.exp(-2j * np.pi * freq * np.arange(n) / SR)
    frames = np.lib.stride_tricks.sliding_window_view(x, n)[::h]
    level = np.sqrt((frames ** 2).mean(1)) + 1e-6
    return np.abs(frames @ w) / n / level


def _pair(a, b, lag):
    """Both notes of a cue: the first now, the second `lag` seconds later (±15 ms)."""
    k = int(round(lag / HOP))
    m = len(a) - k - 4
    late = np.max(np.stack([b[k + d:k + d + m] for d in range(-3, 4)]), 0)
    return np.minimum(a[:m], late)


def _events(score, gap=1.0):
    out = []
    for i in np.where(score > THRESHOLD)[0]:
        t = i * HOP
        if out and t - out[-1] < gap:
            continue
        out.append(round(float(t), 2))
    return out


def find_cues(clip, ffmpeg):
    x = audio(clip, ffmpeg)
    r = {f: _tone(x, f) for f in (520, 780, 660, 880)}
    return {"reveal": _events(_pair(r[520], r[780], 0.065)),
            "finished": _events(_pair(r[660], r[880], 0.23)),
            "duration": round(len(x) / SR, 2)}


def takes_from_cues(name, cues):
    """One take per end chime: from the spin that landed last before the timer started, to the end
    chime. Spins before that one were re-spun (skipped prompts). Spins never followed by an end chime
    come back with no "end", so the backlog can say why they're left out."""
    takes, used = [], set()
    for fin in cues["finished"]:
        start = fin - SPEAKING
        before = [r for r in cues["reveal"] if r < start and r not in used]
        if not before:
            continue  # the chime Parlons plays when sound is switched on, or a timer with no spin
        reveal = before[-1]
        used.update(before)
        takes.append({"clip": name, "source": "audio", "start": round(max(0.0, reveal - SPIN - 0.3), 2),
                      "spin": round(reveal - SPIN, 2), "landed": reveal, "timer_start": round(start, 2),
                      "end": round(fin + 0.5, 2), "finished": fin, "prompt": ""})
    last = max([t["landed"] for t in takes], default=-1)
    stray = [r for r in cues["reveal"] if r > last and r not in used]
    if stray:  # a spin after the last timer, never timed through: not usable
        r = stray[-1]
        takes.append({"clip": name, "source": "audio", "start": round(max(0.0, r - SPIN - 0.3), 2),
                      "spin": round(r - SPIN, 2), "landed": r, "timer_start": None, "end": None,
                      "finished": None, "prompt": ""})
    return takes


def heard_prompt(clip, take, ffmpeg, work, transcribe, exact_prompt):
    """The prompt he read out between the reveal and the start of the timer, spelled as in Parlons."""
    end = take["timer_start"] if take["timer_start"] else take["landed"] + 15
    wav = work / "audio" / f"{clip.stem}-{take['landed']:.0f}-readout.wav"
    wav.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(ffmpeg), "-loglevel", "error", "-y", "-ss", str(take["landed"]), "-to",
                    str(min(end, take["landed"] + 20)), "-i", str(clip), "-ac", "1", "-ar", "16000", str(wav)],
                   check=True)
    said = " ".join(w["w"] for w in transcribe(wav, ""))
    return exact_prompt([said]), said
