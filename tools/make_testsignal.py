#!/usr/bin/env python3
"""Generate bitperfect48.wav: 24-bit / 48 kHz stereo test signal for the LG C6 tap."""
import numpy as np, wave
FS = 48000
FULL = 2**23 - 1
rng = np.random.default_rng(20261203)

def sil(sec): return np.zeros((int(sec*FS), 2), dtype=np.int64)

def chirp(sec=0.5, f0=200, f1=20000, dbfs=-6):
    t = np.arange(int(sec*FS))/FS
    k = (f1-f0)/sec
    y = np.sin(2*np.pi*(f0*t + 0.5*k*t*t)) * np.hanning(len(t))
    y = np.round(y * FULL * 10**(dbfs/20)).astype(np.int64)
    return np.stack([y, y], 1)

def noise(sec=5, dbfs=-20):
    n = rng.standard_normal((int(sec*FS), 2))
    n = np.clip(n, -4, 4) / 4                       # peak at dbfs, independent L/R
    return np.round(n * FULL * 10**(dbfs/20)).astype(np.int64)

def tone(sec, f, dbfs, right_f=None):
    t = np.arange(int(sec*FS))/FS
    l = np.sin(2*np.pi*f*t)
    r = np.sin(2*np.pi*(right_f or f)*t)
    a = FULL * 10**(dbfs/20)
    return np.round(np.stack([l, r], 1) * a).astype(np.int64)

def lsb_square(sec=1, period=48):
    n = int(sec*FS)
    s = np.where((np.arange(n)//(period//2)) % 2 == 0, 1, -1)
    return np.stack([s, -s], 1).astype(np.int64)    # +/-1 LSB, L/R opposite

segments = [
    ("silence_start", sil(1.0)),
    ("sync_A",        chirp()),
    ("gap",           sil(0.5)),
    ("noise_-20",     noise(5, -20)),
    ("gap",           sil(0.5)),
    ("tone_LR_1k_3k", tone(1.0, 1000, -20, right_f=3000)),  # channel map check
    ("gap",           sil(0.5)),
    ("tone_-100dB",   tone(1.0, 1000, -100)),
    ("lsb_square",    lsb_square(1.0)),
    ("gap",           sil(0.5)),
    ("tone_-1dB",     tone(2.0, 997, -1)),                  # clipping / limiter check
    ("gap",           sil(0.5)),
    ("noise_-1",      noise(2, -1)),                        # dense near-full-scale
    ("gap",           sil(0.5)),
    ("sync_B",        chirp(f0=20000, f1=200)),   # down-chirp, distinct from sync_A
    ("silence_end",   sil(1.0)),
]

data = np.concatenate([s for _, s in segments])
assert data.max() <= FULL and data.min() >= -FULL-1


b = (data.astype(np.int32).astype('<i4').view(np.uint8).reshape(-1, 4)[:, :3]).tobytes()
with wave.open("bitperfect48.wav", "wb") as w:
    w.setnchannels(2); w.setsampwidth(3); w.setframerate(FS); w.writeframes(b)
print("bitperfect48.wav: %.2f s, %d frames" % (len(data)/FS, len(data)))

