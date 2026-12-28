#!/bin/bash
# Runs as the live user inside the virtual machine and installs PhobOS with the
# real installer window, using the mouse and keyboard the way a person would.
# Usage: install.sh PASSWORD-FOR-THE-NEW-USER [encrypt]
# With encrypt, the same password protects the disk.
password=$1
export DISPLAY=:0 XAUTHORITY="$HOME/.Xauthority"
say() { echo "$*" | sudo tee /dev/ttyS0 >/dev/null; }
pause=8 # seconds; emulated machines are slow

# The desktop is ready when the taskbar is visible and the installer icon exists.
icon="$(xdg-user-dir DESKTOP)/phobos-install.desktop"
for _ in $(seq 90); do
    [ -x "$icon" ] && xdotool search --onlyvisible --class xfce4-panel >/dev/null 2>&1 && break
    sleep 5
done
sleep 40
say "PHOBOS-SHOT desktop"

# Start exactly what the icon on the desktop starts.
command=$(sed -n 's/^Exec=//p' "$icon")
setsid sh -c "$command -d" >/tmp/installer.log 2>&1 &
for _ in $(seq 60); do
    window=$(xdotool search --onlyvisible --name 'PhobOS.* Installer' 2>/dev/null | head -1)
    [ -n "$window" ] && break
    sleep 5
done
[ -n "$window" ] || { tail -n 15 /tmp/installer.log | sudo tee /dev/ttyS0; say "PHOBOS-INSTALL-FAILED no window"; exit 1; }
sleep 20

# Positions are relative to the window, which opens with a fixed size.
click() { xdotool windowactivate --sync "$window" mousemove --window "$window" "$1" "$2" click 1; sleep "$pause"; }
# The mouse is safer than Alt+N: a slow machine sometimes loses the Alt key.
next() { click 893 616; }

next # welcome -> location
next # location -> keyboard
next # keyboard -> partitions
click 206 73 # erase disk
if [ "${2:-}" = encrypt ]; then
    click 206 433 # encrypt system; two password fields appear next to it
    for _ in 1 2; do
        xdotool key Tab; sleep 1
        xdotool type --delay 80 "$password"; sleep 1
    done
    sleep 5
fi
say "PHOBOS-SHOT partitions"; sleep 5
next
click 300 53 # full name; the login name and computer name fill in by themselves
xdotool type --delay 80 "Test User"; sleep 3
for _ in 1 2 3; do xdotool key Tab; sleep 1; done
xdotool type --delay 80 "$password"; xdotool key Tab; sleep 1
xdotool type --delay 80 "$password"; sleep 5
say "PHOBOS-SHOT users"; sleep 5
next
say "PHOBOS-SHOT summary"; sleep 5
next # now called Install; a question follows
xdotool key Return
for _ in $(seq 120); do mount | grep -q calamares-root && break; sleep 5; done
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
