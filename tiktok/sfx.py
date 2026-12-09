"""The countdown's sound, for takes filmed without the laptop: one WAV the length of the video, silent
except during the timer, put under the clip in Edits. Synthesised here (no sound library), so every
tick lands exactly on the ring's second.

  the minute      a quiet clock tick each second (tick / tock), slowly getting louder
  last 10 s       louder ticks, a low heartbeat thump with each, and a rising tension drone
  last 3 s        ticks twice a second
  zero            stops dead: Parlons' own end chime is in the recording

Levels sit well under his voice. The look of the countdown is in overlay.py; the levels are SFX below.
"""
import wave
from pathlib import Path

import numpy as np

SR = 48000
SFX = {
    "tick_db": (-36.0, -26.0),   # first tick → tick at 10 s left
    "panic_tick_db": -19.0,
    "thump_db": -17.0,
    "drone_db": (-42.0, -21.0),  # at 10 s left → at zero
    "panic": 10, "double_time": 3,
}


def db(x):
    return 10 ** (x / 20)


def _tick(high=True, bright=1.0):
    n = int(0.035 * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(7 if high else 11)
    noise = rng.uniform(-1, 1, n)
    # a band-limited click: noise through a crude resonator, plus a falling wooden tone
    f = (2300 if high else 1750) * bright
    tone = np.sin(2 * np.pi * f * t * (1 - 0.35 * t / t[-1]))
    env = np.exp(-t / 0.006)
    body = np.sin(2 * np.pi * (f / 3.2) * t) * np.exp(-t / 0.012)
    out = (0.55 * noise * env + 0.6 * tone * env + 0.35 * body)
    return out / np.max(np.abs(out))


def _thump():
    n = int(0.22 * SR)
    t = np.arange(n) / SR
    f = 62 * (1 + 0.6 * np.exp(-t / 0.03))  # a little pitch drop, like a kick
    out = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.07)
    # the heartbeat's second, softer beat
    k = int(0.16 * SR)
    out[k:] += 0.45 * out[:n - k]
    return out / np.max(np.abs(out))


def _drone(seconds):
    n = int(seconds * SR)
    t = np.arange(n) / SR
    x = t / seconds
    def saw(freq):
        ph = np.cumsum(freq) / SR
        return 2 * (ph % 1) - 1
    low = saw(np.full(n, 55.0)) + saw(np.full(n, 55.0 * 1.012))
    # a soft one-pole low-pass that opens up as time runs out
    cutoff = 180 + 1400 * x ** 2
    a = np.exp(-2 * np.pi * cutoff / SR)
    y = np.zeros(n)
    acc = 0.0
    for i in range(n):
        acc = a[i] * acc + (1 - a[i]) * low[i]
        y[i] = acc
    riser = np.sin(2 * np.pi * np.cumsum(220 * 2 ** (2 * x)) / SR) * 0.35
    out = y / (np.max(np.abs(y)) + 1e-9) + riser
    lo, hi = SFX["drone_db"]
    gain = db(lo + (hi - lo) * x ** 1.5)
    fade_in = np.minimum(1, t / 0.8)
    return out / np.max(np.abs(out)) * gain * fade_in


def countdown_track(timer_start, timer_end, length, out: Path):
    """Write the WAV (seconds are video-timeline times) and return its path."""
    total = int(np.ceil(length * SR))
    mix = np.zeros(total)

    def add(sig, at, gain):
        i = int(round(at * SR))
        if 0 <= i < total:
            j = min(total, i + len(sig))
            mix[i:j] += sig[:j - i] * gain

    seconds = int(round(timer_end - timer_start))
    lo, hi = SFX["tick_db"]
    for k in range(1, seconds):          # a tick as each number changes (none on 60 or 0)
        at = timer_start + k
        left = seconds - k
        if left > SFX["panic"]:
            x = (k - 1) / max(1, seconds - SFX["panic"] - 1)
            add(_tick(k % 2 == 0), at, db(lo + (hi - lo) * x))
        else:
            add(_tick(k % 2 == 0, 1.15), at, db(SFX["panic_tick_db"]))
            add(_thump(), at, db(SFX["thump_db"]))
            if left <= SFX["double_time"]:
                add(_tick(k % 2 == 1, 1.3), at + 0.5, db(SFX["panic_tick_db"] - 3))
    d = _drone(SFX["panic"])
    add(d, timer_end - SFX["panic"], 1.0)
    # stop dead at zero (the app's chime takes over), with a 5 ms ramp so it doesn't click
    z = int(round(timer_end * SR))
    if 0 < z < total:
        r = int(0.005 * SR)
        mix[z:z + r] *= np.linspace(1, 0, r)[: len(mix[z:z + r])]
        mix[z + r:] = 0
    pcm = (np.clip(mix, -1, 1) * 32767).astype("<i2")
    stereo = np.repeat(pcm[:, None], 2, axis=1)
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(stereo.tobytes())
    return out
