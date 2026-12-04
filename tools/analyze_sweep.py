#!/usr/bin/env python3
"""Measure a captured log sine sweep: level of the sweep itself and of whatever
appears at its mirror frequency (Fm - f), plus an optional spectrogram.

Default parameters match the sweep in the README:
    sox -r 96000 -n -b 24 sweep96.wav synth 20 sine 20/47000 vol -20dB
captured with:
    arecord -D hw:0,13 -t raw -f S32_LE -r 96000 -c 2 -d 32 sweep96.raw

usage: python3 analyze_sweep.py sweep96.raw [--png sweep96.png]

needs numpy + scipy (and matplotlib for --png)
"""
import argparse, warnings, numpy as np
warnings.filterwarnings("ignore", category=RuntimeWarning)
from scipy.signal import butter, sosfiltfilt

ap = argparse.ArgumentParser()
ap.add_argument("raw")
ap.add_argument("--rate", type=int, default=96000, help="capture rate")
ap.add_argument("--channels", type=int, default=2)
ap.add_argument("--f1", type=float, default=20.0)
ap.add_argument("--f2", type=float, default=47000.0)
ap.add_argument("--dur", type=float, default=20.0, help="sweep length, s")
ap.add_argument("--sent", type=float, default=-20.0, help="sweep level sent, dBFS")
ap.add_argument("--mirror", type=float, default=48000.0, help="frequency to mirror around x2 (internal rate)")
ap.add_argument("--png", help="write a spectrogram here")
ap.add_argument("--title", default=None, help="spectrogram title")
a = ap.parse_args()

fs = a.rate
raw = np.fromfile(a.raw, "<i4").reshape(-1, a.channels)
x = raw[:, 0].astype(np.float64) / 2**31
print("capture %.2f s | L==R bit-identical: %s | low-byte non-zero: %d"
      % (len(x) / fs, np.array_equal(raw[:, 0], raw[:, -1]), np.count_nonzero(raw & 0xFF)))

nz = np.nonzero(np.abs(x) > 1e-5)[0]
s, e = nz[0], nz[-1]
print("sweep found %.3f -> %.3f s (%.3f s), peak %.2f dBFS" % (s / fs, e / fs, (e - s) / fs, 20 * np.log10(np.abs(x).max())))

K = a.f2 / a.f1
t = (np.arange(len(x)) - s) / fs
tt = np.clip(t, 0, a.dur)
phi = 2 * np.pi * a.f1 * a.dur / np.log(K) * (K ** (tt / a.dur) - 1)   # phase of the sent sweep
sos = butter(4, 150, fs=fs, output="sos")

def level(ph):
    z = x * np.exp(-1j * ph)
    return 2 * np.abs(sosfiltfilt(sos, z.real) + 1j * sosfiltfilt(sos, z.imag))

A_dir = level(phi)                              # content at f
A_mir = level(2 * np.pi * a.mirror * t - phi)   # content at mirror - f
db = lambda v: 20 * np.log10(v + 1e-12)

print("\n%8s  %12s  %14s  %10s" % ("f (Hz)", "at f (dBFS)", "at %gk-f (dBFS)" % (a.mirror / 1000), "mirror rel"))
for f in [100, 1000, 4000, 8000, 12000, 16000, 20000, 22000, 23000,
          25000, 26000, 28000, 30000, 32000, 35000, 38000, 40000, 44000, 46000]:
    if not (a.f1 <= f <= a.f2):
        continue
    i = s + int(a.dur * np.log(f / a.f1) / np.log(K) * fs)
    if i >= e:
        print("%8d  (not captured)" % f); continue
    sl = slice(i - 240, i + 240)
    d, m = db(np.median(A_dir[sl])), db(np.median(A_mir[sl]))
    print("%8d  %12.2f  %14.2f  %+10.1f" % (f, d, m, m - (d if f < a.mirror / 2 else a.sent)))
print("\n'mirror rel' = mirror level relative to the sweep below %gk, relative to the level sent above it"
      % (a.mirror / 2000))

if a.png:
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(14, 6.5), dpi=120)
    fig.patch.set_facecolor("black"); ax.set_facecolor("black")
    Pxx, freqs, bins, im = ax.specgram(x, NFFT=4096, Fs=fs, noverlap=3072, cmap="inferno",
                                       vmin=-150, vmax=-30, scale="dB", mode="psd")  # silence = -inf, harmless warning
    ax.set_ylim(0, fs / 2); ax.set_xlabel("time (s)", color="w"); ax.set_ylabel("frequency (Hz)", color="w")
    ax.axhline(a.mirror / 2, color="#4aa3ff", lw=0.8, ls="--")
    ax.text(0.3, a.mirror / 2 + 400, "%g kHz" % (a.mirror / 2000), color="#4aa3ff", fontsize=9)
    ax.tick_params(colors="w"); [sp.set_color("#555") for sp in ax.spines.values()]
    ax.set_title(a.title or a.png.rsplit("/", 1)[-1], color="w")
    cb = fig.colorbar(im, ax=ax, pad=0.01); cb.set_label("dB", color="w"); cb.ax.tick_params(colors="w")
    fig.tight_layout(); fig.savefig(a.png, facecolor="black")
    print("wrote", a.png)
