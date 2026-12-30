"""Synthesize a single-grid 120 BPM D-minor launch track + SFX for Visualec."""

from __future__ import annotations

import math
import pathlib
import wave
import numpy as np

SR = 48_000
BPM = 120.0
BEAT = 60.0 / BPM  # 0.5 s exact
DURATION = 20.0    # 40 beats = 10 bars @ 120 BPM
N = int(SR * DURATION)

rng = np.random.default_rng(2026)


def midi_to_hz(note: float) -> float:
    return 440.0 * (2.0 ** ((note - 69.0) / 12.0))


def add_stereo(buf: np.ndarray, start_s: float, sig_l: np.ndarray, sig_r: np.ndarray | None = None, gain: float = 1.0) -> None:
    if sig_r is None:
        sig_r = sig_l
    i0 = int(round(start_s * SR))
    if i0 >= N or i0 + len(sig_l) <= 0:
        return
    src0 = max(0, -i0)
    dst0 = max(0, i0)
    length = min(len(sig_l) - src0, N - dst0)
    if length > 0:
        buf[dst0:dst0 + length, 0] += sig_l[src0:src0 + length] * gain
        buf[dst0:dst0 + length, 1] += sig_r[src0:src0 + length] * gain


def one_pole_lp(x: np.ndarray, cutoff_hz: float) -> np.ndarray:
    alpha = math.exp(-2.0 * math.pi * cutoff_hz / SR)
    y = np.empty_like(x)
    # Vectorized-ish chunk via recursive IIR? Small helper in pure float via scipy-free loop?
    # Better: FFT lowpass filter for super fast clean analog rolloff!
    freqs = np.fft.rfftfreq(len(x), d=1.0 / SR)
    spec = np.fft.rfft(x)
    # Smooth 2nd-order Butterworth-like rolloff
    gain = 1.0 / np.sqrt(1.0 + (freqs / max(cutoff_hz, 20.0)) ** 4)
    return np.fft.irfft(spec * gain, n=len(x))


def one_pole_bp(x: np.ndarray, low_hz: float, high_hz: float) -> np.ndarray:
    freqs = np.fft.rfftfreq(len(x), d=1.0 / SR)
    spec = np.fft.rfft(x)
    lp = 1.0 / np.sqrt(1.0 + (freqs / max(high_hz, 30.0)) ** 4)
    hp = 1.0 / np.sqrt(1.0 + (max(low_hz, 15.0) / np.maximum(freqs, 1.0)) ** 4)
    return np.fft.irfft(spec * lp * hp, n=len(x))


def make_reverb_impulse(seconds: float = 1.8) -> np.ndarray:
    n = int(SR * seconds)
    t = np.arange(n) / SR
    ir_l = rng.standard_normal(n) * np.exp(-t * 3.4)
    ir_r = rng.standard_normal(n) * np.exp(-t * 3.2)
    ir_l = one_pole_bp(ir_l, 180.0, 5200.0)
    ir_r = one_pole_bp(ir_r, 180.0, 5000.0)
    # Gentle pre-delay (~18 ms) for clarity
    pre = int(SR * 0.018)
    out = np.zeros((n, 2), dtype=np.float64)
    out[pre:, 0] = ir_l[:-pre]
    out[pre:, 1] = ir_r[:-pre]
    peak = np.max(np.abs(out)) + 1e-9
    return out / (peak * 6.0)


def apply_reverb(wet_bus: np.ndarray, mix: float = 0.24) -> np.ndarray:
    ir = make_reverb_impulse(1.85)
    fft_len = 1 << (N + len(ir) - 1).bit_length()
    out = np.zeros((N, 2), dtype=np.float64)
    for ch in range(2):
        s_fft = np.fft.rfft(wet_bus[:, ch], n=fft_len)
        i_fft = np.fft.rfft(ir[:, ch], n=fft_len)
        conv = np.fft.irfft(s_fft * i_fft, n=fft_len)[:N]
        out[:, ch] = conv * mix
    return out


def synth_kick(dur: float = 0.34, f_start: float = 132.0, f_end: float = 42.0) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n) / SR
    freq = f_end + (f_start - f_end) * np.exp(-t * 28.0)
    phase = 2.0 * math.pi * np.cumsum(freq) / SR
    body = np.sin(phase) * np.exp(-t * 9.5)
    click = one_pole_lp(rng.standard_normal(n), 2400.0) * np.exp(-t * 170.0) * 0.14
    return (body + click) * (1.0 - np.exp(-t * 900.0))


def synth_hat(dur: float = 0.065, open_hat: bool = False) -> np.ndarray:
    n = int(SR * (0.20 if open_hat else dur))
    t = np.arange(n) / SR
    noise = rng.standard_normal(n)
    noise = one_pole_bp(noise, 6200.0, 13800.0)
    decay = 14.0 if open_hat else 58.0
    env = np.exp(-t * decay) * (1.0 - np.exp(-t * 1200.0))
    return noise * env


def synth_rim(dur: float = 0.09) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n) / SR
    tone = np.sin(2.0 * math.pi * 587.33 * t) * np.exp(-t * 72.0)  # D5
    snap = one_pole_bp(rng.standard_normal(n), 1500.0, 4800.0) * np.exp(-t * 110.0)
    return 0.45 * tone + 0.55 * snap


def synth_bass(midi: float, dur: float, cutoff: float = 460.0) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n) / SR
    f = midi_to_hz(midi)
    # Warm sub + slightly detuned saw harmonics
    sub = np.sin(2.0 * math.pi * f * t)
    saw = sum(np.sin(2.0 * math.pi * f * k * t) / k for k in range(1, 9))
    saw = one_pole_lp(saw * 0.55, cutoff)
    env = (1.0 - np.exp(-t * 140.0)) * np.exp(-t * 3.8)
    fade_out = np.clip((dur - t) / 0.025, 0.0, 1.0)
    return (0.68 * sub + 0.38 * saw) * env * fade_out


def synth_pad_chord(notes: list[float], dur: float, cutoff: float = 1150.0, attack: float = 0.28, release: float = 0.45) -> tuple[np.ndarray, np.ndarray]:
    n = int(SR * dur)
    t = np.arange(n) / SR
    l_sum = np.zeros(n, dtype=np.float64)
    r_sum = np.zeros(n, dtype=np.float64)
    for idx, note in enumerate(notes):
        f = midi_to_hz(note)
        det = 1.0035 if idx % 2 == 0 else 0.9965
        # Soft lush detuned sine/triangle voices panned across stereo
        voice_a = np.sin(2.0 * math.pi * f * t) + 0.28 * np.sin(2.0 * math.pi * f * 2.0 * t)
        voice_b = np.sin(2.0 * math.pi * f * det * t + 0.3 * idx) + 0.20 * np.sin(2.0 * math.pi * f * det * 3.0 * t) / 3.0
        pan = 0.25 + 0.5 * (idx / max(1, len(notes) - 1))
        l_sum += voice_a * (1.0 - pan * 0.55) + voice_b * 0.45
        r_sum += voice_b * (0.45 + pan * 0.55) + voice_a * 0.45
    l_sum = one_pole_lp(l_sum / len(notes), cutoff)
    r_sum = one_pole_lp(r_sum / len(notes), cutoff)
    atk = np.clip(t / max(attack, 0.01), 0.0, 1.0) ** 1.4
    rel = np.clip((dur - t) / max(release, 0.02), 0.0, 1.0) ** 1.6
    env = atk * rel
    return l_sum * env, r_sum * env


def synth_pluck(midi: float, dur: float = 0.32, bright: float = 2800.0) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n) / SR
    f = midi_to_hz(midi)
    sig = (
        0.65 * np.sin(2.0 * math.pi * f * t)
        + 0.26 * np.sin(2.0 * math.pi * f * 2.0 * t) * np.exp(-t * 9.0)
        + 0.14 * np.sin(2.0 * math.pi * f * 3.0 * t) * np.exp(-t * 16.0)
    )
    sig = one_pole_lp(sig, bright)
    env = (1.0 - np.exp(-t * 500.0)) * np.exp(-t * 9.5)
    return sig * env


def synth_whoosh(dur: float = 0.42, f0: float = 240.0, f1: float = 1900.0) -> tuple[np.ndarray, np.ndarray]:
    n = int(SR * dur)
    t = np.arange(n) / SR
    env = np.sin(np.pi * np.clip(t / dur, 0.0, 1.0)) ** 1.7
    noise_l = rng.standard_normal(n)
    noise_r = rng.standard_normal(n)
    # Crossfade low band -> high band for clean sweeping motion
    low_l = one_pole_bp(noise_l, 160.0, f0 + 480.0)
    high_l = one_pole_bp(noise_l, f0 + 400.0, f1)
    low_r = one_pole_bp(noise_r, 160.0, f0 + 480.0)
    high_r = one_pole_bp(noise_r, f0 + 400.0, f1)
    sweep = t / dur
    l = (low_l * (1.0 - sweep) + high_l * sweep) * env
    r = (low_r * (1.0 - sweep) + high_r * sweep) * env
    return l, r


def synth_sub_drop(dur: float = 1.15, midi_top: float = 50.0, midi_bot: float = 38.0) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n) / SR
    f_top, f_bot = midi_to_hz(midi_top), midi_to_hz(midi_bot)
    freq = f_bot + (f_top - f_bot) * np.exp(-t * 5.8)
    phase = 2.0 * math.pi * np.cumsum(freq) / SR
    env = (1.0 - np.exp(-t * 120.0)) * np.exp(-t * 3.1)
    return np.sin(phase) * env


def synth_ui_click(midi: float = 86.0, dur: float = 0.055) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n) / SR
    f = midi_to_hz(midi)
    body = np.sin(2.0 * math.pi * f * t) * np.exp(-t * 95.0)
    return body * (1.0 - np.exp(-t * 1200.0))


def synth_relay_clack(on: bool = True) -> np.ndarray:
    """Realistic electromechanical sugar-cube relay click (coil thud + contact snap + micro bounce)."""
    n = int(SR * 0.14)
    t = np.arange(n) / SR
    # Primary mechanical contact snap (sharp high-mid impulse)
    snap1 = one_pole_bp(rng.standard_normal(n), 2100.0 if on else 1600.0, 6800.0) * np.exp(-t * 280.0)
    # Coil / armature resonance body
    body_f = 240.0 if on else 185.0
    body = np.sin(2.0 * math.pi * body_f * t) * np.exp(-t * 68.0) * 0.52
    # Secondary contact bounce (~11 ms later, quieter)
    bounce_t = np.maximum(t - 0.011, 0.0)
    bounce_mask = (t >= 0.011).astype(np.float64)
    snap2 = one_pole_bp(rng.standard_normal(n), 2600.0, 6200.0) * np.exp(-bounce_t * 360.0) * bounce_mask * 0.38
    return (0.68 * snap1 + body + snap2) * (1.0 - np.exp(-t * 2200.0))


def synth_mouse_switch(down: bool = True) -> np.ndarray:
    """Subtle Omron micro-switch mouse click."""
    n = int(SR * 0.032)
    t = np.arange(n) / SR
    f_lo, f_hi = (1900.0, 5200.0) if down else (2400.0, 5800.0)
    click = one_pole_bp(rng.standard_normal(n), f_lo, f_hi) * np.exp(-t * 420.0)
    thump = np.sin(2.0 * math.pi * (380.0 if down else 460.0) * t) * np.exp(-t * 240.0) * 0.25
    return (click + thump) * (1.0 - np.exp(-t * 3000.0))


def synth_latch(dur: float = 0.45) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n) / SR
    # Grounded D2 lock tone + muted metallic relay-bank drop
    low = np.sin(2.0 * math.pi * midi_to_hz(38) * t) * np.exp(-t * 10.5)
    fifth = np.sin(2.0 * math.pi * midi_to_hz(45) * t) * np.exp(-t * 14.0) * 0.45
    click = one_pole_bp(rng.standard_normal(n), 900.0, 3200.0) * np.exp(-t * 140.0) * 0.32
    return (low + fifth + click) * (1.0 - np.exp(-t * 800.0))


def main() -> None:
    dry = np.zeros((N, 2), dtype=np.float64)
    wet = np.zeros((N, 2), dtype=np.float64)
    kick_env = np.ones(N, dtype=np.float64)
    music_pad = np.zeros((N, 2), dtype=np.float64)
    music_bass = np.zeros((N, 2), dtype=np.float64)

    # 1. Chord progression across 10 bars (40 beats @ 120 BPM)
    # Key: D minor
    chords = [
        # (start_beat, dur_beats, bass_midi, pad_midis, cutoff)
        (0.0,  6.0, 38, [50, 57, 60, 64, 65], 760.0),   # Hook: Dm9 atmospheric
        (6.0,  4.0, 34, [50, 53, 57, 62],     1120.0),  # Reveal: BbMaj7
        (10.0, 3.0, 31, [50, 53, 58, 62],     1080.0),  # Gm7 lift into pipeline
        (13.0, 5.0, 38, [50, 57, 60, 65, 69], 1320.0),  # Highlight 1: Dm9 drive
        (18.0, 4.0, 33, [52, 55, 60, 64],     1260.0),  # Am7 glide
        (22.0, 4.0, 41, [53, 57, 60, 64],     1300.0),  # Highlight 2: Fmaj7 Zone Studio
        (26.0, 3.0, 31, [50, 55, 58, 62],     1200.0),  # Gm7 transition
        (29.0, 3.0, 33, [52, 55, 58, 62],     1060.0),  # Highlight 3: Em7b5/A tension
        (32.0, 3.0, 33, [52, 57, 61, 64],     980.0),   # A7 resolve
        (35.0, 5.0, 38, [50, 57, 62, 65, 69], 1450.0),  # Outro: lush Dm9 bloom
    ]

    for sb, db, _bm, notes, cut in chords:
        pl, pr = synth_pad_chord(notes, db * BEAT + 0.18, cutoff=cut, attack=0.16 if sb > 0 else 0.08, release=0.55 if sb >= 35 else 0.25)
        gain = 0.24 if sb >= 35 else 0.17
        add_stereo(music_pad, sb * BEAT, pl, pr, gain=gain)
        add_stereo(wet, sb * BEAT, pl, pr, gain=gain * 0.95)

    # 2. Kick drum (exact 120 BPM grid) + sidechain envelope
    kick_beats = (
        [0.0, 3.0] +                         # Subtle hook pulse
        [6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0] +  # Reveal groove
        list(np.arange(13.0, 29.0, 1.0)) +   # Driving Highlights 1 & 2
        [29.0, 30.5, 32.0, 33.5] +           # Staccato safety-tier kicks
        [35.0]                               # Final grounded outro downbeat
    )
    kick_sample = synth_kick()
    duck_len = int(SR * 0.26)
    duck_curve = 1.0 - 0.52 * np.exp(-np.arange(duck_len) / (SR * 0.075))
    for kb in kick_beats:
        k_gain = 0.48 if kb >= 6 and kb < 29 else (0.44 if kb in (0.0, 35.0) else 0.36)
        add_stereo(dry, kb * BEAT, kick_sample, kick_sample, gain=k_gain)
        i0 = int(round(kb * BEAT * SR))
        end = min(N, i0 + duck_len)
        if i0 < N:
            kick_env[i0:end] = np.minimum(kick_env[i0:end], duck_curve[:end - i0])

    # 3. Bassline (warm D-minor rhythmic pulse)
    for sb, db, bm, _notes, _cut in chords:
        if sb < 6.0:
            b = synth_bass(bm, 1.35, cutoff=280.0)
            add_stereo(music_bass, sb * BEAT, b, b, gain=0.34)
        elif sb >= 35.0:
            b = synth_bass(bm, 2.35, cutoff=360.0)
            add_stereo(music_bass, sb * BEAT, b, b, gain=0.38)
        elif sb >= 29.0:
            for off in (0.0, 1.5):
                if sb + off < 35.0:
                    b = synth_bass(bm, 0.55, cutoff=420.0)
                    add_stereo(music_bass, (sb + off) * BEAT, b, b, gain=0.32)
        else:
            step = 0.5
            n_steps = int(db / step)
            for s in range(n_steps):
                t_b = sb + s * step
                # Crisp octave bounce on energetic bars
                note = bm + (12 if (s % 4 == 2 and sb >= 13.0) else 0)
                b = synth_bass(note, 0.24, cutoff=560.0 if sb >= 13.0 else 440.0)
                add_stereo(music_bass, t_b * BEAT, b, b, gain=0.25 if s % 2 == 0 else 0.16)

    # 4. Hats & soft rim groove (cleanly tucked back in the mix)
    hat_closed = synth_hat(open_hat=False)
    hat_open = synth_hat(open_hat=True)
    rim = synth_rim()
    for b in np.arange(6.0, 34.0, 0.5):
        if b in (6.0, 13.0, 22.0, 29.0):
            continue
        is_off = abs((b % 1.0) - 0.5) < 1e-6
        if 29.0 <= b < 34.0 and not is_off:
            continue
        h = hat_open if (b % 4.0 == 3.5 and 13.0 <= b < 29.0) else hat_closed
        h_gain = 0.085 if is_off else 0.036
        # Slight stereo offset via gain pan
        pan = 0.42 if int(b * 2) % 2 == 0 else 0.58
        add_stereo(dry, b * BEAT, h * (1.0 - pan * 0.5), h * (0.5 + pan * 0.5), gain=h_gain)

    for b in (7.0, 9.0, 11.0, 14.0, 16.0, 18.0, 20.0, 23.0, 25.0, 27.0):
        add_stereo(dry, b * BEAT, rim, rim, gain=0.075)
        add_stereo(wet, b * BEAT, rim, rim, gain=0.055)

    # 5. Glass telemetry arpeggio (D minor pentatonic / Dm9, stereo ping-pong)
    arp_patterns = {
        "reveal":   [62, 65, 69, 72, 69, 65],
        "pipeline": [62, 69, 74, 72, 69, 65, 64, 69],
        "zones":    [65, 69, 72, 76, 72, 69, 65, 72],
    }
    for b_idx, b in enumerate(np.arange(6.0, 29.0, 0.5)):
        pat = arp_patterns["reveal"] if b < 13.0 else (arp_patterns["pipeline"] if b < 22.0 else arp_patterns["zones"])
        note = pat[b_idx % len(pat)]
        plk = synth_pluck(note, dur=0.30, bright=2600.0 if b >= 13.0 else 1900.0)
        pan_l = 0.72 if b_idx % 2 == 0 else 0.28
        pan_r = 1.0 - pan_l
        g = 0.11 if b >= 13.0 else 0.08
        add_stereo(dry, b * BEAT, plk * pan_l, plk * pan_r, gain=g)
        add_stereo(wet, b * BEAT, plk * pan_l, plk * pan_r, gain=g * 1.15)

    # Final outro shimmering chord plucks (17.5s -> 19.0s)
    for i, note in enumerate([62, 69, 74, 77, 81, 86]):
        plk = synth_pluck(note, dur=1.4, bright=3200.0)
        t_hit = (35.0 + i * 0.25) * BEAT
        pan = 0.2 + 0.6 * (i / 5.0)
        add_stereo(dry, t_hit, plk * (1.0 - pan * 0.5), plk * (0.5 + pan * 0.5), gain=0.10)
        add_stereo(wet, t_hit, plk * (1.0 - pan * 0.5), plk * (0.5 + pan * 0.5), gain=0.22)

    # 6. Key-matched SFX on exact cut & UI beats (soft, blended into mix space)
    # Hook ignition (beat 0)
    sd = synth_sub_drop(1.1, 50, 38)
    add_stereo(dry, 0.0, sd, sd, gain=0.36)
    wl, wr = synth_whoosh(0.55, 220, 1400)
    add_stereo(wet, 0.0, wl, wr, gain=0.14)

    # "No fake frames." beat 2.0
    t_tick = synth_ui_click(74, 0.08)
    add_stereo(wet, 2.0 * BEAT, t_tick, t_tick, gain=0.14)

    # Scene 2 reveal whoosh (into beat 6.0)
    wl, wr = synth_whoosh(0.45, 260, 2100)
    add_stereo(wet, 5.55 * BEAT, wl, wr, gain=0.16)
    add_stereo(wet, 6.0 * BEAT, synth_pluck(74, 0.9, 2800.0), synth_pluck(81, 0.9, 2800.0), gain=0.11)

    # Scene 3 pipeline reveal (beat 13.0)
    wl, wr = synth_whoosh(0.42, 320, 2400)
    add_stereo(wet, 12.6 * BEAT, wl, wr, gain=0.14)
    # Latency bar drop lock: 299 -> 148 ms (beat 16.0)
    add_stereo(wet, 16.0 * BEAT, synth_sub_drop(0.45, 57, 45), synth_sub_drop(0.45, 57, 45), gain=0.20)
    add_stereo(wet, 16.1 * BEAT, synth_pluck(74, 0.55, 3100.0), synth_pluck(81, 0.55, 3100.0), gain=0.13)
    # 4 metric card micro-ticks
    for i, mnote in enumerate([74, 77, 81, 84]):
        ck = synth_ui_click(mnote, 0.06)
        add_stereo(wet, (17.5 + i * 0.5) * BEAT, ck, ck, gain=0.075)

    # Scene 4 Zone Studio (beat 22.0), mouse drag press (11.75s), Save click + physical Relay 1 solenoid snap (13.0s)
    wl, wr = synth_whoosh(0.38, 280, 1800)
    add_stereo(wet, 21.65 * BEAT, wl, wr, gain=0.11)
    ms_down = synth_mouse_switch(down=True)
    ms_up = synth_mouse_switch(down=False)
    add_stereo(dry, 11.75, ms_down, ms_down * 0.85, gain=0.16)
    add_stereo(dry, 12.55, ms_up * 0.85, ms_up, gain=0.12)
    add_stereo(dry, 26.0 * BEAT, ms_down, ms_down, gain=0.19)
    relay_on = synth_relay_clack(on=True)
    add_stereo(dry, 26.06 * BEAT, relay_on * 0.9, relay_on, gain=0.34)
    add_stereo(wet, 26.06 * BEAT, relay_on, relay_on, gain=0.11)
    add_stereo(wet, 26.08 * BEAT, synth_pluck(74, 0.55, 2900.0), synth_pluck(86, 0.55, 2900.0), gain=0.095)

    # Scene 5: 4-tier safety locks on exact beats (29, 30.5, 32, 33.5)
    for b, note, g in [(29.0, 62, 0.11), (30.5, 64, 0.11), (32.0, 65, 0.12)]:
        ck = synth_pluck(note, 0.25, 2200.0)
        add_stereo(wet, b * BEAT, ck, ck, gain=g)
    # Tier 1 Emergency Stop NVS Latch + triple relay drop-out!
    latch = synth_latch(0.55)
    relay_off = synth_relay_clack(on=False)
    add_stereo(dry, 33.5 * BEAT, latch, latch, gain=0.30)
    add_stereo(dry, 33.5 * BEAT, relay_off, relay_off * 0.9, gain=0.36)
    add_stereo(dry, 33.5 * BEAT + 0.022, relay_off * 0.8, relay_off, gain=0.22)
    add_stereo(wet, 33.5 * BEAT, latch, latch, gain=0.14)

    # Subtle authentic dark-room air floor (-46 dBFS) so transitions never sound digitally sterile
    room_l = one_pole_bp(rng.standard_normal(N), 90.0, 620.0)
    room_r = one_pole_bp(rng.standard_normal(N), 90.0, 620.0)
    dry[:, 0] += room_l * 0.0055
    dry[:, 1] += room_r * 0.0055

    # Scene 6 Outro swell (beat 35.0)
    wl, wr = synth_whoosh(0.5, 200, 1600)
    add_stereo(wet, 34.55 * BEAT, wl, wr, gain=0.15)
    add_stereo(dry, 35.0 * BEAT, synth_sub_drop(1.6, 50, 38), synth_sub_drop(1.6, 50, 38), gain=0.34)

    # Combine sidechained pad + bass + dry + reverb tail
    sidechain = kick_env[:, None]
    mix = dry + music_pad * sidechain + music_bass * (0.45 + 0.55 * sidechain) + apply_reverb(wet, mix=0.28)

    # Gentle fade-in (12 ms) and smooth outro fade-out (18.8s -> 20.0s)
    t_all = np.arange(N) / SR
    fade_in = np.clip(t_all / 0.012, 0.0, 1.0)
    fade_out = np.clip((DURATION - t_all) / 1.15, 0.0, 1.0) ** 1.6
    mix *= (fade_in * fade_out)[:, None]

    # Soft-knee master glue & normalize cleanly to -1.0 dBFS peak
    mix = np.tanh(mix * 1.18) / np.tanh(1.18)
    peak = float(np.max(np.abs(mix))) + 1e-9
    target_peak = 10.0 ** (-1.0 / 20.0)  # -1.0 dBFS
    mix *= target_peak / peak

    pcm = np.clip(np.round(mix * 32767.0), -32768, 32767).astype("<i2")
    out_path = pathlib.Path(__file__).resolve().parent / "audio.wav"
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())

    rms_db = 20.0 * math.log10(float(np.sqrt(np.mean(mix ** 2))) + 1e-9)
    print(f"Wrote {out_path} ({DURATION:.1f}s, {SR}Hz stereo, peak=-1.0 dBFS, rms={rms_db:.1f} dBFS)")


if __name__ == "__main__":
    main()
