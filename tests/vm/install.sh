#!/bin/bash
# Runs as the live user inside the virtual machine and installs PhobOS with the
# real installer window, using the mouse and keyboard the way a person would.
# Usage: install.sh PASSWORD-FOR-THE-NEW-USER
password=$1
export DISPLAY=:0 XAUTHORITY="$HOME/.Xauthority"
say() { echo "$*" | sudo tee /dev/ttyS0 >/dev/null; }
pause=8 # seconds; emulated machines are slow

for _ in $(seq 60); do pgrep -x xfce4-panel >/dev/null && break; sleep 5; done
sleep 20

# Start exactly what the icon on the desktop starts.
command=$(sed -n 's/^Exec=//p' "$(xdg-user-dir DESKTOP)/phobos-install.desktop")
setsid sh -c "$command -d" >/tmp/installer.log 2>&1 &
window=$(timeout 180 xdotool search --sync --onlyvisible --name 'PhobOS.* Installer' | head -1)
[ -n "$window" ] || { say "PHOBOS-INSTALL-FAILED no window"; exit 1; }
sleep 20

press() { xdotool windowactivate --sync "$window" key --clearmodifiers "$1"; sleep "$pause"; }
# Positions are relative to the window, which opens with a fixed size.
click() { xdotool windowactivate --sync "$window" mousemove --window "$window" "$1" "$2" click 1; sleep "$pause"; }

press alt+n # welcome -> location
press alt+n # location -> keyboard
press alt+n # keyboard -> partitions
click 206 73 # erase disk
say "PHOBOS-SHOT partitions"; sleep 5
press alt+n
click 300 53 # full name; the login name and computer name fill in by themselves
xdotool type --delay 80 "Test User"; sleep 3
for _ in 1 2 3; do xdotool key Tab; sleep 1; done
xdotool type --delay 80 "$password"; xdotool key Tab; sleep 1
xdotool type --delay 80 "$password"; sleep 5
say "PHOBOS-SHOT users"; sleep 5
press alt+n
say "PHOBOS-SHOT summary"; sleep 5
press alt+i # install; a question follows
xdotool key Return
sleep 60
mount | grep -q calamares-root || { say "PHOBOS-INSTALL-FAILED did not start"; tail -n 15 /tmp/installer.log | sudo tee /dev/ttyS0; exit 1; }
say "PHOBOS-SHOT installing"
while mount | grep -q calamares-root; do sleep 5; done
sleep 10
say "PHOBOS-SHOT finished"; sleep 5
if grep -qi 'installation failed\|ERROR: Installation' /tmp/installer.log; then
    tail -n 40 /tmp/installer.log | sudo tee /dev/ttyS0
    say "PHOBOS-INSTALL-FAILED"
else
    say "PHOBOS-INSTALL-DONE"
fi
