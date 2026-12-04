#!/usr/bin/env python3
"""Compare a capture of bitperfect48.wav from the LG C6 tap against the source.
usage: python3 analyze_bitperfect.py bitperfect48.wav capture.raw
capture.raw = arecord -D hw:0,13 -t raw -f S32_LE -r 48000 -c 2
"""
import sys, wave, numpy as np
from scipy.signal import fftconvolve, csd, welch
FS = 48000
SEG = [("silence_start",0,1),("sync_A",1,1.5),("noise_-20",2,7),("tone_LR_1k_3k",7.5,8.5),
       ("tone_-100dB",9,10),("lsb_square",10,11),("tone_-1dB",11.5,13.5),("noise_-1",14,16),
       ("sync_B",16.5,17),("silence_end",17,18)]

def load_src(p):
    with wave.open(p) as w:
        assert w.getframerate()==FS and w.getsampwidth()==3 and w.getnchannels()==2
        b = np.frombuffer(w.readframes(w.getnframes()), np.uint8).reshape(-1,3)
    v = b[:,0].astype(np.int32) | (b[:,1].astype(np.int32)<<8) | (b[:,2].astype(np.int32)<<16)
    v = np.where(v >= 1<<23, v - (1<<24), v)
    return v.reshape(-1,2).astype(np.int64)

def load_cap(p):
    r = np.fromfile(p, '<i4').reshape(-1,2)
    lowbyte = int(np.count_nonzero(r & 0xFF))
    return (r.astype(np.int64) >> 8), lowbyte

def find(src_seg, cap):
    c = fftconvolve(cap.astype(float), src_seg[::-1].astype(float), mode='valid')
    i = int(np.argmax(np.abs(c)))
    # sub-sample peak
    if 0 < i < len(c)-1:
        y0,y1,y2 = np.abs(c[i-1:i+2]); d = 0.5*(y0-y2)/(y0-2*y1+y2) if (y0-2*y1+y2)!=0 else 0
    else: d = 0
    return i, i+d, np.sign(c[i])

def db(x): return 20*np.log10(max(abs(x),1e-12))

src = load_src(sys.argv[1]); cap, lowbyte = load_cap(sys.argv[2])
print("capture: %.2f s, low-byte nonzero samples: %d %s" % (len(cap)/FS, lowbyte,
      "(24-bit padded)" if lowbyte==0 else "(MORE THAN 24 BITS?)"))

sA = src[int(1*FS):int(1.5*FS),0]; sB = src[int(16.5*FS):int(17*FS),0]
iA, fA, pol = find(sA, cap[:,0])
startB = iA + int(14*FS)
iB, fB, _ = find(sB, cap[startB:,0]); iB += startB; fB += startB
off = iA - int(1*FS)
drift = ((fB-fA) - 15.5*FS) / (15.5*FS) * 1e6
print("offset: source starts at capture sample %d (%.3f s)" % (off, off/FS))
print("clock: sync_B-sync_A = %.2f samples vs %d expected -> %+.2f ppm %s" %
      (fB-fA, int(15.5*FS), drift, "(locked to source)" if abs(drift)<0.5 else "(NOT locked: resampling/ASRC likely)"))
print("polarity:", "normal" if pol>0 else "INVERTED")
if off < 0 or off+len(src) > len(cap):
    sys.exit("capture doesn't contain the whole test signal - start capture earlier / record longer")

c = cap[off:off+len(src)]
# channel map
a,b = int(7.6*FS), int(8.4*FS)
m = np.array([[abs(np.corrcoef(src[a:b,i], c[a:b,j])[0,1]) for j in (0,1)] for i in (0,1)])
print("channel map:", "L->L R->R" if m[0,0]>m[0,1] and m[1,1]>m[1,0] else "SWAPPED or mixed", np.round(m,3).tolist())

diff = c - src
total_bad = int(np.count_nonzero(diff))
print("\n=== %s === (%d of %d samples differ)\n" % ("BIT-PERFECT" if total_bad==0 else "NOT bit-perfect", total_bad, diff.size))
print("%-14s %9s %10s %10s %12s %12s" % ("segment","differ","max|diff|","gain dB","resid dBFS","resid/gain"))
for name,t0,t1 in SEG:
    s = src[int(t0*FS):int(t1*FS)].astype(float); x = c[int(t0*FS):int(t1*FS)].astype(float)
    d = x - s; nd = int(np.count_nonzero(d))
    g = (s*x).sum()/(s*s).sum() if (s*s).sum()>0 else float('nan')
    rres = np.sqrt(np.mean(d**2))/2**23
    rg = np.sqrt(np.mean((x-g*s)**2))/2**23 if np.isfinite(g) else rres
    print("%-14s %9d %10d %10s %12.1f %12.1f" % (name, nd, int(np.abs(d).max()),
          ("%.4f"%db(g)) if np.isfinite(g) else "-", db(rres) if rres>0 else -999, db(rg) if rg>0 else -999))

if total_bad:
    s = src[int(2*FS):int(7*FS),0].astype(float); x = c[int(2*FS):int(7*FS),0].astype(float)
    f, Pxy = csd(s, x, FS, nperseg=8192); _, Pxx = welch(s, FS, nperseg=8192)
    H = Pxy/Pxx
    print("\nfrequency response from noise_-20 (L), relative to source:")
    for fq in [20,50,100,200,500,1000,2000,5000,10000,15000,18000,20000,22000,23500]:
        k = np.argmin(abs(f-fq)); print("  %6d Hz  %+7.2f dB  %+7.1f deg" % (fq, db(abs(H[k])), np.degrees(np.angle(H[k]))))
    lo = c[int(9*FS):int(10*FS),0].astype(float)
    print("\n-100 dBFS tone came out at %.1f dBFS RMS (source %.1f)" %
          (db(np.sqrt(np.mean(lo**2))/2**23), db(np.sqrt(np.mean(src[int(9*FS):int(10*FS),0].astype(float)**2))/2**23)))
    hi = c[int(11.5*FS):int(13.5*FS),0]
    print("-1 dBFS tone peak: %.2f dBFS (source -1.00)" % db(np.abs(hi).max()/2**23))
