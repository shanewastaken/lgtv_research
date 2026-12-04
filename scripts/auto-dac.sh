#!/bin/sh
# auto-dac.sh - pipe the TV's internal mix to a USB DAC whenever the DAC is plugged in.
# Install to /home/root/auto-dac.sh; started at boot by /var/lib/webosbrew/init.d/99-autodac.

DAC_ID="DS2"            # card ID from /proc/asound/cards (in brackets, no spaces)
CAPTURE_DEV="hw:0,13"   # LG C6 (o26): hw:0,13. Realtek/MARS TVs: MARS CAPTURE_TEST, usually hw:0,13
BUFFER_SIZE="2048"      # frames; raise to 4096 if you get underruns
FMT="-t raw -f S32_LE -r 48000 -c 2 --buffer-size=${BUFFER_SIZE}"

while true; do
  if [ -e "/proc/asound/${DAC_ID}" ]; then
    killall arecord aplay >/dev/null 2>&1
    # ${FMT} is unquoted on purpose so it splits into separate flags
    arecord -q -D "${CAPTURE_DEV}" ${FMT} | aplay -q -D "plughw:${DAC_ID},0" ${FMT}
    killall arecord aplay >/dev/null 2>&1
  fi
  sleep 3
done
