#!/bin/sh
# survey.sh - inventory the audio capture devices on a rooted LG webOS TV.
#
#   survey.sh                    info only: opens NO audio devices (safe on any TV)
#   survey.sh probe 0,13 0,10    3 s signal check on the listed devices only
#
# Play something on the TV before probing. Opening the wrong device can crash
# the TV (hw:1,1 SpeakerFeedback did on an LG C6), so probe only what you mean to,
# and probe devices nobody has tested one at a time.

echo "## $(nyx-cmd DeviceInfo query device_name 2>/dev/null)  $(nyx-cmd DeviceInfo query model_name 2>/dev/null)"
echo "kernel: $(uname -r) $(uname -m)"
echo "webOS: $(nyx-cmd OSInfo query webos_release 2>/dev/null) $(nyx-cmd OSInfo query webos_build_id 2>/dev/null)"
echo; echo "### cards"; cat /proc/asound/cards
echo; echo "### capture devices"
arecord -l | sed -n 's/^card \([0-9]*\): [^,]*, device \([0-9]*\): \(.*\)$/hw:\1,\2  \3/p'
arecord -l | grep -q CAPTURE_TEST && echo "MARS: yes (Realtek)" || echo "MARS: no"

if [ "$1" = probe ]; then
  shift; echo; echo "### signal check (3 s, S16 stereo, 576000 = full)"
  for dev in "$@"; do
    c=${dev%,*}; d=${dev#*,}
    name=$(arecord -l | sed -n "s/^card $c: [^,]*, device $d: //p")
    case "$name" in
      "") echo "hw:$dev  not found"; continue;;
      *Mic*|*MIC*|*Feedback*|*FARFIELD*|*WoV*|*PDM*) echo "hw:$dev  [$name]  REFUSED (mic/feedback)"; continue;;
    esac
    n=$(timeout 5 arecord -q -D plughw:$c,$d -f S16_LE -r 48000 -c 2 -d 3 -t raw 2>/dev/null | tr -d '\000' | wc -c)
    echo "hw:$dev  [$name]  $n"
  done
fi
