#!/bin/bash
# Runs as root inside the virtual machine. The test harness puts it on a small
# extra disk and types the command that starts it. Results go to that disk.
# Usage: guest.sh base|full|usb|installed [secure|windows]
# secure: Secure Boot must be on and the disk encrypted
# windows: a second disk looks like one with Windows on it
exec 2>&1
out=/mnt/results
mkdir -p "$out"
say() { echo "$*" | tee -a "$out/guest.txt" > /dev/ttyS0; }
user=$(id -nu 1000)
as_user() { runuser -l "$user" -c "$*"; }

# check NAME COMMAND...: run a command and note whether it succeeded.
echo '{"checks": [' > "$out/checks.json"; first=1
check() {
    name=$1; shift
    if output=$("$@" 2>&1); then ok=true; else ok=false; fi
    [ "$first" = 1 ] || echo ',' >> "$out/checks.json"; first=0
    python3 -c 'import json,sys; print(json.dumps({"name": sys.argv[1], "ok": sys.argv[2] == "true", "output": sys.argv[3][-600:]}))' \
        "$name" "$ok" "$output" >> "$out/checks.json"
    say "check $name: $ok"
}

desktop_running()  { pgrep -x xfce4-panel && pgrep -x xfdesktop; }
# A failed panel plugin or a crashed part of the look shows up as a dialog or a gap.
look_complete() {
    for p in picom conky xcape; do
        for _ in $(seq 24); do pgrep -x "$p" >/dev/null && break; sleep 5; done
        pgrep -x "$p" || { echo "$p is not running"; return 1; }
    done
    display=$(as_user "DISPLAY=:0 XAUTHORITY=\$HOME/.Xauthority wmctrl -l"); echo "$display"
    ! echo "$display" | grep -qi 'failure\|error'
}
firewall_on()      { ufw status | grep -q 'Status: active'; }
firewall_drops()   { nft list ruleset | grep -qi 'hook input.*policy drop'; }
no_ssh_server()    { ! command -v sshd && ! ss -ltn | grep -q ':22 '; }
root_locked()      { passwd -S root | grep -q ' L '; }
# Only loopback may listen. DHCP and IPv6 autoconfiguration clients are not services.
no_listeners() {
    open=$(ss -Hlntu | awk '{print $5}' | grep -vE '^(127\.|\[::1\]|[^ ]*%lo)' | grep -vE ':(68|546)$')
    echo "$open"; [ -z "$open" ]
}
no_failed_units()  { failed=$(systemctl --failed --no-legend --plain); echo "$failed"; [ -z "$failed" ]; }
name_correct() {
    grep -E '^(PRETTY_NAME|NAME|ID)=' /etc/os-release
    grep -q '^PRETTY_NAME="PhobOS™' /etc/os-release &&
        grep -qx 'NAME="PhobOS"' /etc/os-release && grep -qx 'ID=phobos' /etc/os-release
}

# Nothing from the machine that built the image may be left in it.
no_build_traces() {
    found=$(grep -rlE '127\.0\.0\.1:3142|phobos-build-ca|agent-proxy' /etc /usr/local /usr/share/phobos 2>/dev/null
            env | grep -i '_proxy=')
    echo "$found"; [ -z "$found" ] && [ ! -e /var/cache/phobos-downloads ]
}
sources_are_debian() { grep -rhE '^(deb |URIs:)' /etc/apt/sources.list /etc/apt/sources.list.d/ | tee /dev/stderr | grep -qE 'deb\.debian\.org'; }
promptfoo_blocked()  { getent hosts r.promptfoo.app | tee /dev/stderr | grep -qE '^(0\.0\.0\.0|::) '; }
secure_boot_on()     { dmesg | grep -i 'secure boot enabled'; }
disk_encrypted()     { lsblk -o NAME,TYPE,FSTYPE,MOUNTPOINTS; findmnt -no SOURCE / | grep /dev/mapper/; swapon --show; }
# The boot image contains the key of the disk, so only root may read it.
disk_key_private()   { stat -c '%a %n' /boot/initrd.img-* /crypto_keyfile.bin; [ -z "$(find /boot/initrd.img-* /crypto_keyfile.bin -perm /077)" ]; }
started_from_usb()   { source=$(findmnt -no SOURCE,FSTYPE /run/live/medium); echo "$source"; lsblk -no TRAN "/dev/$(lsblk -no PKNAME "${source%% *}" | head -n 1)" | grep -m1 usb; }
time_is_kept()       { systemctl is-active systemd-timesyncd; }
# Every kind of file opens in the program a beginner expects.
file_types() {
    wrong=0
    while read -r kind program; do
        found=$(as_user "xdg-mime query default $kind")
        echo "$kind $found"; [ "$found" = "$program.desktop" ] || wrong=1
    done <<EOF
text/html firefox-esr
x-scheme-handler/https firefox-esr
application/pdf firefox-esr
text/plain org.xfce.mousepad
image/png org.xfce.ristretto
inode/directory thunar
EOF
    return $wrong
}
# A normal user can record network traffic.
capture_works() {
    as_user "rm -f /tmp/lo.pcapng; (sleep 6; ping -c 4 127.0.0.1) >/dev/null & dumpcap -q -i lo -a duration:20 -w /tmp/lo.pcapng && tshark -r /tmp/lo.pcapng -Y icmp | grep -m1 'Echo (ping) request'"
}
hosts_name_matches() { grep "^127.0.1.1 $(hostname)\$" /etc/hosts; }
windows_in_boot_menu() { grep -i 'menuentry.*windows' /boot/grub/grub.cfg; }
# Other tools than the smoke test's version checks: each one has to do its job.
real_work() {
    as_user "bash -s" <<'EOF'
cd "$(mktemp -d)" || exit 1
. /etc/environment  # the PATH that a logged-in user has
export PATH
bad=0
does() { name=$1; if "${@:2}" > log 2>&1; then echo "$name ok"; else echo "$name FAILED: $(tail -n 2 log)"; bad=1; fi; }
printf 'x:%s\n' "$(openssl passwd -1 -salt ab dragon)" > hash; echo dragon > words
does john sh -c 'john --wordlist=words hash; john --show hash | grep "^x:dragon"'
python3 -c 'import os,pickle
class Bad:
    def __reduce__(self): return os.system, ("id",)
pickle.dump(Bad(), open("bad.pkl", "wb"))'
does picklescan sh -c 'picklescan --path bad.pkl | grep "Infected files: 1"'
python3 -c 'import pickle; pickle.dump([1, 2], open("good.pkl", "wb"))'
does fickling sh -c 'fickling --check-safety good.pkl && ! fickling --check-safety bad.pkl'
does exiftool sh -c 'exiftool /usr/share/phobos/artwork/phobos-wordmark.png | grep "Image Width"'
does checksec sh -c 'checksec --file=/usr/bin/ls | grep -i "relro"'
echo 'rule r { strings: $a = "dragon" condition: $a }' > r.yar
does yara sh -c 'yara r.yar words | grep "r words"'
does rizin sh -c 'rizin -q -c "pd 3 @ entry0" /usr/bin/ls | grep 0x'
does nmap sh -c 'nmap -Pn -p 8666 127.0.0.1 | grep "8666/tcp open"'
does whatweb sh -c 'whatweb --color=never http://127.0.0.1:8666 | grep "200 OK"'
exit $bad
EOF
}
tools_installed()    { python3 -c 'import json; d=json.load(open("/usr/share/phobos/install-results.json")); print(d["failed"]); raise SystemExit(bool(d["failed"]))'; }
# Every place where the name can be seen in menus and dialogs.
spelling_correct() {
    wrong=$(grep -rhoiE 'phobos ?os|phob0s'"|PhobOS$(printf '\302\256')" /usr/share/applications /usr/share/desktop-directories /etc/issue /etc/calamares 2>/dev/null)
    marked=$(grep -rlE '™' /etc/hostname /etc/hosts /usr/share/phobos/tools.toml 2>/dev/null)
    echo "$wrong$marked"; [ -z "$wrong$marked" ]
}

for _ in $(seq 60); do desktop_running >/dev/null && break; sleep 5; done
check desktop_running desktop_running
sleep 15; check look_complete look_complete
check firewall_on firewall_on
check firewall_drops_input firewall_drops
check no_ssh_server no_ssh_server
check no_network_listeners no_listeners
check root_account_locked root_locked
check no_failed_units no_failed_units
check name_correct name_correct
check no_build_traces no_build_traces
check sources_are_debian sources_are_debian
check spelling_correct spelling_correct
check time_is_kept time_is_kept
if ! grep -q boot=live /proc/cmdline; then
    # Only an installed system has these.
    check boot_is_quiet grep -qw splash /proc/cmdline
    check user_in_sudo_group sh -c "id -nG $user | grep -qw sudo"
    check live_parts_removed sh -c '! dpkg -l | grep -E "^ii +(live-|calamares)" && [ ! -e /etc/calamares ]'
    check no_automatic_login sh -c '! grep -rhE "^[^#]*autologin(-user=.| )" /etc/lightdm /etc/systemd/system'
    check hosts_name_matches hosts_name_matches
    check hostname_resolves getent hosts "$(hostname)"
fi
if [ -d /sys/firmware/efi ]; then say "firmware: uefi"; else say "firmware: bios"; fi

if [ "${1:-base}" = usb ]; then check started_from_usb started_from_usb; fi
if [ "${1:-base}" = full ]; then
    check tools_installed tools_installed
    check promptfoo_blocked promptfoo_blocked
    as_user "phobos --version" > "$out/version.txt"
    check phobos_version grep -q 'PhobOS' "$out/version.txt"
    check phobos_doctor as_user "phobos doctor --json > /tmp/doctor.json"
    cp /tmp/doctor.json "$out/doctor.json"
    as_user "phobos doctor" > "$out/doctor.txt"
    say "smoke test started"
    check file_types file_types
    check capture_works capture_works
    check smoke_test as_user "python3 /usr/share/phobos/smoke.py --output /tmp/smoke.json"
    cp /tmp/smoke.json "$out/smoke.json"
    check lab_up as_user "phobos lab up"
    ss -Hltnp > "$out/lab-sockets.txt"
    check lab_only_on_loopback no_listeners
    check real_work real_work
    check scan as_user "phobos scan http://127.0.0.1:8666 --yes-i-am-authorized --scanner builtin --output /tmp/scan"
    cp -r /tmp/scan "$out/scan"
    check lab_down as_user "phobos lab down"
fi
if [ "${1:-base}" = installed ]; then
    check phobos_doctor as_user "phobos doctor"
    check tools_installed tools_installed
    check promptfoo_blocked promptfoo_blocked
    check file_types file_types
    check capture_works capture_works
    if [ "${2:-}" = windows ]; then check windows_in_boot_menu windows_in_boot_menu; fi
    if [ "${2:-}" = secure ]; then
        check secure_boot_on secure_boot_on
        check disk_encrypted disk_encrypted
        check disk_key_private disk_key_private
    fi
fi
echo ']}' >> "$out/checks.json"
systemd-analyze > "$out/boot-time.txt"
free -m > "$out/memory.txt"
journalctl -b -p err --no-pager > "$out/errors.txt"
sync
say "PHOBOS-TEST-DONE"
