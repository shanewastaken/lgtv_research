# LG webOS TV → USB DAC: internal audio tap findings

Getting a rooted LG TV's own audio mix out to a USB DAC, and then measuring exactly what comes out.

**Headline result:** on a 2026 **LG OLED C6** (SoC `o26`), the internal capture device `hw:0,13` is a **bit-perfect, 24-bit / 48 kHz copy of the TV's final mix**, HDMI inputs included. It's taken before the volume control and the clock is locked to the HDMI source. The upstream project lists this chip family as unsupported, but it works anyway.

> [!WARNING]
> This needs a **rooted** TV. Root access can brick a TV if misused. Never write to system partitions (kernel, rootfs, tvservice). Opening the wrong ALSA device can **crash the TV**: see [Do not open](#do-not-open). Everything here is at your own risk.

---

## Why this exists

I have an Insignia stereo amp in the gaming room and didn't want to permanently give up an optical DAC to it. I also own about seven USB DACs. So the question became: can the TV feed a USB DAC directly? That led to [AQ999222/webos-usb-dac-audio](https://github.com/AQ999222/webos-usb-dac-audio), which pipes the TV's internal audio to a USB DAC on Realtek-based LG TVs. My C6 isn't Realtek and has no `MARS` driver, so the README says it shouldn't work. It does, and then I got curious about how *well* it works.

## Results at a glance (LG C6, `o26`)

| Question | Answer |
|---|---|
| Is there a usable tap without MARS? | Yes: unnamed `hw:0,13` on card `lg115x` |
| Does it carry HDMI audio? | Yes (tested with a PS5 and a Mac over HDMI) |
| Before or after volume? | **Before.** Full level even with TV volume at 0 and speakers muted |
| Real bit depth | **24-bit** (delivered as S32_LE, bottom 8 bits always zero) |
| Internal sample rate | **48 kHz.** The driver accepts 8–384 kHz, but captures above 48k are upsampled |
| Bit-perfect at 48k? | **Yes.** 0 of 1,728,000 samples differ, including ±1 LSB and −100 dBFS test signals |
| Clock | **Locked to the HDMI source** (0.00 ppm between sync markers 15.5 s apart) |
| 96 kHz input over HDMI | Proper anti-alias filter, a bit relaxed near 24k; aliases more than 105 dB down from 35 kHz up |

## Tested TVs

| TV | SoC | webOS | Kernel | MARS | Tap | Status |
|---|---|---|---|---|---|---|
| LG OLED42C6PUA | `o26` (LG) | 11.2.0 build 3519 (webOS 26) | 6.12.44 | no | `hw:0,13` | ✅ working, **bit-perfect** at 24/48 |
| LG B5 (48") | `k24n` (Realtek) | 10.1.0 build 38 (webOS 25) | 5.4.268 | yes | `hw:0,13` `MARS CAPTURE_TEST` (expected) | 🔍 survey done, capture not tested yet |
| LG C5 | ? | ? | ? | ? | ? | ⏳ not surveyed yet |

Surveyed a TV of your own? Open an issue or PR with the output of `scripts/survey.sh` (and a probe, if you're feeling brave).

---

## Quick start (when the tap is known)

**You need:** a rooted TV with [webosbrew](https://www.webosbrew.org/) Homebrew Channel and root SSH, a class-compliant USB DAC, and SSH/scp from a computer.

1. Plug in the DAC and find its card ID:
   ```sh
   cat /proc/asound/cards     # the ID in [brackets], e.g. DS2
   ```
2. Edit `DAC_ID` (and `CAPTURE_DEV`, if your TV needs a different tap) at the top of `scripts/auto-dac.sh`.
3. Install it and start it:
   ```sh
   scp scripts/auto-dac.sh root@<tv-ip>:/home/root/
   scp scripts/99-autodac  root@<tv-ip>:/var/lib/webosbrew/init.d/
   ssh root@<tv-ip> 'chmod +x /home/root/auto-dac.sh /var/lib/webosbrew/init.d/99-autodac && /var/lib/webosbrew/init.d/99-autodac'
   ```
4. Check it's running:
   ```sh
   ps | grep -E 'auto-dac|arecord|aplay' | grep -v grep
   ```

The loop starts the pipe whenever `/proc/asound/<DAC_ID>` exists and retries every 3 s, so you can hot-plug the DAC. The pipeline is:

```sh
arecord -q -D hw:0,13 -t raw -f S32_LE -r 48000 -c 2 --buffer-size=2048 | aplay -q -D plughw:DS2,0 -t raw -f S32_LE -r 48000 -c 2 --buffer-size=2048
```

Raw mode (`-t raw`) avoids the 2 GB WAV-header limit, which would otherwise restart the stream about every 3 hours.

> [!CAUTION]
> **The tap is before the volume control.** The TV remote does nothing. The DAC's (or your amp's) volume is the only control, so start low before putting headphones on.

**Stop / uninstall:**
```sh
killall auto-dac.sh arecord aplay                       # stop
rm -f /var/lib/webosbrew/init.d/99-autodac /home/root/auto-dac.sh && killall auto-dac.sh arecord aplay   # uninstall
```

---

## Finding the tap on your TV

`scripts/survey.sh` has two modes:

```sh
./survey.sh                      # info only: model, chip, kernel, webOS, ALSA cards, capture devices. Opens NO audio devices.
./survey.sh probe 0,13 0,12      # 3 s signal check on the devices you list (play something first)
```

- Info mode is safe on any TV. Run it first.
- Probe mode refuses anything named like a mic or feedback device (`Mic`, `FARFIELD`, `WoV`, `PDM`, `Feedback`). Even so, **probe devices nobody has tested one at a time**, because a crash is a hard reset.
- 3 s of S16 stereo at 48 kHz is 576,000 bytes, so a count near that means a busy, full-level signal. Zero means silent, busy, or unused. Non-zero doesn't prove it's the mix: **listen** to the best candidates:
  ```sh
  for d in 0,13 0,12 0,10; do echo ">>> hw:$d"; timeout 8 arecord -q -D plughw:$d -f S16_LE -r 48000 -c 2 | aplay -q -D plughw:<DAC_ID>,0; sleep 1; done
  ```
  (`timeout` wraps `arecord` so `aplay` exits cleanly. Wrapping both in `sh -c` leaves orphaned processes holding the devices.)

On Realtek TVs, look for `MARS CAPTURE_TEST` (usually `hw:0,13`), or `MARS DSNOOP` (`hw:0,12`) on some older models. On the C6, the tap has no name, which is why the scan exists.

---

## LG C6 (`o26`) findings

### Capture devices

| Device | Name | Signal (probe) | Notes |
|---|---|---|---|
| **`hw:0,13`** | `lg115x.13` | 566,840 | **The final mix.** HDMI included, pre-volume, survives speaker mute |
| `hw:0,10` | `lg115x.10` | 567,167 | full-level signal; plays as static when read as S16 stereo (multichannel candidate) |
| `hw:0,12` | `lg115x.12` | 567,581 | same as above |
| `hw:0,14` | `lg115x.14` | 427,672 | lower-level feed |
| `hw:1,2` | `MixerCapture` | 427,565 | lower-level feed; nearly identical count to 0,14 and 1,4 (probably the same signal) |
| `hw:1,4` | `BluetoothCapture` | 427,477 | same as above |
| `hw:1,3` | `SoundEngineCapture` | 0 (383,089 in an earlier scan) | goes silent depending on something, possibly LG's sound processing being off |
| `hw:0,11`, `hw:0,15` | `lg115x.11`, `.15` | 0 | unused |
| `hw:1,0` | `WoV PDM Mic` | n/a | **voice mic, don't use** |
| `hw:1,1` | `SpeakerFeedback` | n/a | **⚠️ crashed the TV when opened** |

#### Do not open
- **`hw:1,1` SpeakerFeedback** crashed the TV, forcing a hard reboot. It was the device being captured when the TV went down.
- After that crash, the Homebrew Channel skipped the startup scripts on the next boot (its failsafe), so the daemon didn't come back until it was started by hand. If your daemon disappears after a crash, check the Homebrew Channel app.

### Native parameters of `hw:0,13`

```
FORMAT:      S16_LE S32_LE
CHANNELS:    [1 11]           (FRAME_BITS up to 352 = 11 x 32)
RATE:        [8000 384000]    (accepted, not real: see below)
PERIOD_SIZE: [0 1024]         PERIOD_BYTES max 2048 -> 256 frames/period at S32 stereo
BUFFER_SIZE: [0 65536]
```

### Bit depth: real 24-bit

In an S32 capture, **99.6% of samples carry data below the top 16 bits and none below the top 24.** So it's a 24-bit bus padded to 32. Capture as `S32_LE`, not `S16_LE`.

```sh
arecord -q -D hw:0,13 -t raw -f S32_LE -r 48000 -c 2 -d 3 | od -An -v -tx4 | awk '{for(i=1;i<=NF;i++){t++; if(substr($i,5,4)!="0000")a++; if(substr($i,7,2)!="00")b++}} END{print t" samples, "a" use >16 bits, "b+0" use >24 bits"}'
```

### Internal rate is 48 kHz: what a 96k capture really is

Capturing `hw:0,13` at 96 kHz returns the 48 kHz bus **upsampled with a weak filter**. Every tone at *f* gets a mirror image at **48 kHz − f**. Measured from a log sweep (`tools/analyze_sweep.py`):

| Tone at | 1 kHz | 4k | 8k | 12k | 16k | 20k | 22k |
|---|---|---|---|---|---|---|---|
| Mirror at 48k − f, relative to the tone | −59 dB | −35 | −23 | −15 | −9.5 | −4.6 | −2.3 |

That's roughly what simple linear interpolation would produce. A 96k capture also droops at high frequencies (about −1.3 dB at 8k, −3.4 dB at 16k, −4.9 dB at 20k). **Capture at 48 kHz:** that's every real sample there is, with no mirrors and no droop.

### 96 kHz input over HDMI: the TV's anti-alias filter

A Mac sent a 20 Hz–47 kHz log sweep at −20 dBFS over HDMI at 96 kHz. The TV converts it to its 48k bus, so anything above 24 kHz can only appear as an alias at 48k − f:

| Input | Alias lands at | Level relative to input |
|---|---|---|
| 23 kHz | (still in band) | input itself down 16 dB, filter rolling off |
| 25 kHz | 23 kHz | −33 dB |
| 26 kHz | 22 kHz | −39 dB |
| 28 kHz | 20 kHz | −50 dB |
| 30 kHz | 18 kHz | −61 dB |
| 32 kHz | 16 kHz | −77 dB |
| 35–47 kHz | 13–1 kHz | below the noise floor (more than 105 dB down) |

So it's a proper filter that lets a little through right above 24 kHz. The only aliases that reach the audible band come from inputs above about 28 kHz, and those are already 50+ dB down. **Sending the TV 96k doesn't hurt, but it doesn't help either**, since everything is mixed at 48k.

![Log sweep 20 Hz-47 kHz sent at 96 kHz over HDMI, captured at 96 kHz](docs/img/sweep96-c6-hdmi96k.png)

*The rising curve is the sweep. The falling curve above it is the 96k capture's mirror (48k − f). They cross at exactly 24 kHz. Past the crossing, content above 24k fades quickly into the floor: that's the TV's input filter. The faint V shapes touching 0 Hz are 3rd harmonics folding at 48k, at about −110 dBFS. The vertical line at the end is the click from the sweep stopping abruptly.*

![20 kHz tone sent at 96 kHz, captured at 96 kHz: tone at 20 kHz, mirror at 28 kHz](docs/img/tone20k-c6.png)

*A 20 kHz tone (legal at 48k, so nothing is folded on the way in) shows up at 20 kHz **and** at 28 kHz (48 − 20). That mirror is the giveaway that the 96k capture is a 48k stream upsampled.*

### Bit-perfect at 24/48

The test signal `bitperfect48.wav` (generated by `tools/make_testsignal.py`, 18 s, 24-bit / 48 kHz) contains:

- up and down sync chirps 15.5 s apart, for alignment and clock drift
- seeded white noise at −20 and −1 dBFS, independent L/R
- 1 kHz left / 3 kHz right, to check the channel mapping
- a 1 kHz tone at −100 dBFS, a ±1 LSB square wave, a 997 Hz tone at −1 dBFS, and digital silence

Played from a Mac over HDMI (Audio MIDI Setup at 48,000 Hz, 2ch 24-bit Integer, LG sound processing off) and captured on `hw:0,13`:

```
capture: 25.00 s, low-byte nonzero samples: 0 (24-bit padded)
clock: sync_B-sync_A = 744000.00 samples vs 744000 expected -> +0.00 ppm (locked to source)
polarity: normal
channel map: L->L R->R
=== BIT-PERFECT === (0 of 1728000 samples differ)
```

Every segment matches exactly, including the ±1 LSB square, the −100 dBFS tone, and the −1 dBFS and near-full-scale material. So there's no dither, no noise gate, no limiter, and no gain change, and the TV runs from the HDMI source's clock rather than resampling to its own.

**What this doesn't cover yet:** LG's sound modes or AI Sound turned on, Dolby/DTS decoding, multichannel PCM, and the TV's own apps as the source.

### Notes from the driver log

`dmesg` on the C6 shows LG's sound-output driver (`alsasndout`) logging its state:

| Log line | Reading |
|---|---|
| `sndout_gain_input … gain 8388608` | 0x800000 = **exactly 1.0** in 24-bit fixed point: unity input gain, which fits the bit-perfect result |
| `sndout_gain_output … gain 0x73bbd6` | ≈ 0.904, about **−0.9 dB** on the output side (after the tap, so captures don't see it) |
| `sndout_spdif_copy_protection … optic 1, arc 1` | the SCMS "do not copy" flag is set on optical and ARC output (DACs ignore it) |
| `sndout_audio_latency_time_get … acmod:0x2 … delay:69` | `acmod` 2 = stereo (Dolby terminology); probably **69 ms** of output latency reported for lip-sync |
| `sndout_mute_input 1` → `0` ~270 ms apart | short mute while something switches (pop suppression) |

### The DAC side (Fosi DS2)

`/proc/asound/DS2/stream0` shows the DS2 running on **altset 3 = S32_LE natively** (async USB with a feedback endpoint, 44.1–384 kHz, plus native DSD). So `plughw` does no format conversion, and the 24-bit samples reach the DAC chip untouched. The kernel reports `Momentary freq = 48000 Hz (0x6.0000)`, a feedback value that stayed perfectly flat over about 100 s.

---

## Reproducing the measurements

You'll need SoX on the Mac (`brew install sox`), and Python 3 with numpy and scipy (plus matplotlib for plots) wherever you analyse. **Stop the daemon before any capture test**, since it holds `hw:0,13` open:

```sh
killall auto-dac.sh arecord aplay      # before
/var/lib/webosbrew/init.d/99-autodac   # after
```

### Sweeps and tones (Mac → HDMI at 96 kHz)

> [!IMPORTANT]
> **`-r` has to come before `-n`.** In `sox -n -r 96000 out.wav synth …`, the rate applies to the *output*, and the generator runs at the default 48k. Anything above 24 kHz then folds back down **inside the file** before it ever leaves the Mac. That mistake produced a fake "alias" in my first round of tests. Check the source file's spectrogram before blaming the TV.

```sh
# Mac: generate (check source.png actually reaches 47 kHz)
sox -r 96000 -n -b 24 sweep96.wav synth 20 sine 20/47000 vol -20dB     # "/" = log sweep, ":" = linear
sox sweep96.wav -n remix 1 spectrogram -x 1600 -y 900 -z 130 -o source.png

# TV: start capture first (headphones unplugged: ultrasonics still reach the drivers)
arecord -D hw:0,13 -t raw -f S32_LE -r 96000 -c 2 -d 32 /tmp/sweep96.raw

# Mac: play within a few seconds; set the LG device to 96,000 Hz in Audio MIDI Setup first,
# or macOS will filter the ultrasonics out and it'll look like the TV did it
afplay sweep96.wav

# Mac: fetch and analyse
scp root@<tv-ip>:/tmp/sweep96.raw .
python3 tools/analyze_sweep.py sweep96.raw --png sweep96.png
```

The SoX spectrogram uses a short analysis window, which draws a pulsing haze below about 2 kHz during the slow bass part of a log sweep. It shows up in the source file too, so it's a plotting artifact.

### Bit-perfect test (Mac → HDMI at 48 kHz)

1. Audio MIDI Setup → LG device → **48,000 Hz, 2ch 24-bit Integer**. Output volume at 100% if it's adjustable. Keep everything else on the Mac silent.
2. TV:
   ```sh
   arecord -D hw:0,13 -t raw -f S32_LE -r 48000 -c 2 -d 25 /tmp/bp.raw
   ```
3. Mac, within about 5 s:
   ```sh
   afplay bitperfect48.wav
   ```
4. Fetch and analyse:
   ```sh
   scp root@<tv-ip>:/tmp/bp.raw .
   python3 tools/analyze_bitperfect.py bitperfect48.wav bp.raw
   ```
5. Clean up: `rm /tmp/bp.raw` on the TV.

If it isn't bit-perfect, the script reports gain per segment, the frequency response (from the noise segment), how the −100 dBFS tone and ±1 LSB patterns survived, and the peak of the −1 dBFS tone (to catch limiting). The clock line tells you whether the TV resamples: 0 ppm means locked to the source. I tested the script against simulated captures: perfect, filtered, and with 100 ppm drift.

`make_testsignal.py` uses a fixed seed, so it always regenerates the same `bitperfect48.wav`.

---

## Gotchas I hit

- **`timeout` + `sh -c` leaves orphans.** `timeout 8 sh -c "arecord … | aplay …"` kills the shell but not the pipe. The leftover `arecord`/`aplay` keep the devices open, and every later test fails with "Device or resource busy". Wrap `arecord` itself in `timeout`.
- **SoX `-r` placement** (see above): the generator silently runs at 48k.
- **Non-zero bytes ≠ audio.** Hiss and mics also produce non-zero bytes, so always listen.
- **The daemon holds `hw:0,13`.** Stop it before testing.
- **Crashes trigger the Homebrew Channel failsafe**, and startup scripts don't run on the next boot.
- **`/tmp` is RAM.** Clean up captures, since Quick Start+ means the TV rarely does a full reboot.

---

## Roadmap / open questions

- [ ] **B5 (`k24n`, Realtek):** probe `0,12`/`0,13` (known safe upstream), then `0,10` `MARS PCM`, `0,11` `MARS ES` (maybe a compressed elementary stream?) and `0,14` `MARS WOWCAST` (LG's wireless soundbar stream, possibly multichannel?) one at a time. Then the bit-perfect test.
- [ ] **C5:** survey.
- [ ] **Multichannel:** do `hw:0,10` / `0,12` on the C6 carry 5.1/7.1 before the downmix? Try `-c 6` / `-c 8` at S32 with a surround source.
- [ ] **Clock drift TV ↔ DAC:** the capture follows the HDMI source and the DAC follows its own crystal, and `arecord | aplay` has no rate adjustment. Count xruns over an hour without `-q`.
- [ ] **Latency:** capture buffer + playback buffer + the pipe (up to 64 KB ≈ 170 ms at S32 stereo). A single-process C bridge with adaptive resampling would fix drift and latency together.
- [ ] **Bit-perfect with LG processing on:** sound modes and AI Sound. The analysis script will plot what changes.
- [ ] **Remote volume:** read the TV volume over Luna and map it to the DAC's hardware volume.
- [ ] **Optical out:** is it bit-perfect too? (Needs something that can record optical input.)

---

## Repo layout

```
scripts/
  survey.sh             capture-device inventory + opt-in signal probe
  auto-dac.sh           the capture -> DAC loop (edit DAC_ID / CAPTURE_DEV)
  99-autodac            webosbrew init hook that starts auto-dac.sh at boot
tools/
  make_testsignal.py    generates bitperfect48.wav (seeded, reproducible)
  analyze_bitperfect.py compares a capture to the test signal: bit-exactness, drift, channel map, gain/FR
  analyze_sweep.py      level of a captured log sweep and its mirror vs frequency, plus spectrogram
docs/img/               measurement plots
```

## Credits

- [AQ999222/webos-usb-dac-audio](https://github.com/AQ999222/webos-usb-dac-audio): the original capture-to-USB-DAC method and the init-hook pattern. This project started as "does that work on a C6?"
- [nickvsnetworking/webos-audiostream-remote](https://github.com/nickvsnetworking/webos-audiostream-remote): credited upstream for documenting `hw:0,13`.
- throwaway96's webos-kernel-drivers: chip identification.
- The [webosbrew](https://www.webosbrew.org/) team: Homebrew Channel and root tooling.

Not affiliated with LG. webOS is a trademark of LG Electronics.
