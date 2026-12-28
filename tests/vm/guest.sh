#!/bin/bash
# Runs as root inside the virtual machine. The test harness puts it on a small
# extra disk and types the command that starts it. Results go to that disk.
# Usage: guest.sh base|full|installed [secure]
# secure: Secure Boot must be on and the disk encrypted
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
if ! grep -q boot=live /proc/cmdline; then
    # Only an installed system has these.
    check boot_is_quiet grep -qw splash /proc/cmdline
    check user_in_sudo_group sh -c "id -nG $user | grep -qw sudo"
    check live_parts_removed sh -c '! dpkg -l | grep -E "^ii +(live-|calamares)" && [ ! -e /etc/calamares ]'
    check no_automatic_login sh -c '! grep -rhE "^[^#]*autologin(-user=.| )" /etc/lightdm /etc/systemd/system'
    check hostname_resolves getent hosts "$(hostname)"
fi
if [ -d /sys/firmware/efi ]; then say "firmware: uefi"; else say "firmware: bios"; fi

if [ "${1:-base}" = full ]; then
    check tools_installed tools_installed
    check promptfoo_blocked promptfoo_blocked
    as_user "phobos --version" > "$out/version.txt"
    check phobos_version grep -q 'PhobOS' "$out/version.txt"
    check phobos_doctor as_user "phobos doctor --json > /tmp/doctor.json"
    cp /tmp/doctor.json "$out/doctor.json"
    as_user "phobos doctor" > "$out/doctor.txt"
    say "smoke test started"
    check smoke_test as_user "python3 /usr/share/phobos/smoke.py --output /tmp/smoke.json"
    cp /tmp/smoke.json "$out/smoke.json"
    check lab_up as_user "phobos lab up"
    ss -Hltnp > "$out/lab-sockets.txt"
    check lab_only_on_loopback no_listeners
    check scan as_user "phobos scan http://127.0.0.1:8666 --yes-i-am-authorized --scanner builtin --output /tmp/scan"
    cp -r /tmp/scan "$out/scan"
    check lab_down as_user "phobos lab down"
fi
if [ "${1:-base}" = installed ]; then
    check phobos_doctor as_user "phobos doctor"
    check tools_installed tools_installed
    check promptfoo_blocked promptfoo_blocked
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
