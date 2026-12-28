#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Install PhobOS to a virtual disk, then boot that disk without the ISO.

Used by test_iso.py. "secure" is UEFI with Secure Boot and an encrypted disk.
The "uefi" machine has a second disk that looks like one with Windows, which
has to turn up in the boot menu. Two machines run side by side.
"""

import json
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from vm import VM, make_share, make_windows_disk, read_share, with_second_try

VM_SCRIPTS = Path(__file__).resolve().parent.parent / "tests/vm"
LOGIN = ("testu", "Mars-Orbit-77")  # exists only on the throwaway virtual disk
MOUNT = "sudo mount /dev/disk/by-id/virtio-phobosshare /mnt"


def install(vm, slow, encrypt):
    """Run the installer and take a picture whenever the script asks for one."""
    time.sleep(40)  # keys pressed in the boot menu would stop its countdown
    if not vm.wait_console(300 * slow):
        return False
    vm.type(f"{MOUNT}; bash /mnt/install.sh {LOGIN[1]}{' encrypt' if encrypt else ''}\n")
    time.sleep(3)
    vm.press("ctrl", "alt", "f7")
    seen = 0
    end = time.time() + 1500 * slow
    while time.time() < end and vm.alive():
        shots = [line.split()[-1] for line in vm.serial().splitlines()
                 if line.startswith("PHOBOS-SHOT")]
        for name in shots[seen:]:
            time.sleep(2)
            vm.screenshot(f"install-{seen + 1}-{name}")
            seen += 1
        if "PHOBOS-INSTALL-FAILED" in vm.serial():
            return False
        if "PHOBOS-INSTALL-DONE" in vm.serial():
            vm.press("ctrl", "alt", "f2")
            time.sleep(4)
            vm.type("sync; sudo poweroff\n")
            vm.process.wait(300)
            return True
        time.sleep(1)
    return False


def boot_installed(vm, slow, encrypt, extra):
    """Log in on the login screen and on a console, then run the checks."""
    if encrypt:
        time.sleep(20)
        vm.screenshot("installed-0-passphrase")
        vm.type(LOGIN[1] + "\n")
    # The menu stays for five seconds; when it appears depends on the firmware.
    for number in range(1, 6):
        time.sleep(3)
        vm.screenshot(f"installed-1-boot-menu-{number}")
    time.sleep(25 if vm.kvm else 45)
    vm.screenshot("installed-2-splash")
    # Nothing is typed before this picture: it has to show the login screen.
    time.sleep(25 * slow)
    vm.screenshot("installed-3-login")
    vm.type(LOGIN[1] + "\n")
    time.sleep(15 * slow)
    vm.screenshot("installed-4-desktop")
    if not vm.wait_console(200 * slow, login=LOGIN):
        return False
    vm.type(f"{MOUNT}; sudo bash /mnt/guest.sh installed {extra}\n")
    return vm.wait_serial("PHOBOS-TEST-DONE", 300 * slow)


def one_variant(variant, iso, results):
    secure = variant == "secure"
    firmware = "uefi" if secure else variant
    folder = results / f"install-{variant}"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    disk = folder / "disk.qcow2"
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", str(disk), "40G"], check=True)
    share = make_share(folder / "share.img", [VM_SCRIPTS / "guest.sh", VM_SCRIPTS / "install.sh"])
    windows = make_windows_disk(folder / "windows.img") if variant == "uefi" else None
    extra = {"secure": "secure", "uefi": "windows"}.get(variant, "")
    summary = {"firmware": variant, "installed": False, "booted": False, "checks": [], "ok": False}

    started = time.time()
    with VM(folder, firmware=firmware, iso=iso, disk=disk, share=share, cpus=2,
            secure_boot=secure, second_disk=windows) as vm:
        slow = 1 if vm.kvm else 6
        summary["installed"] = install(vm, slow, secure)
        summary["install_minutes"] = round((time.time() - started) / 60)
        if not summary["installed"]:
            vm.screenshot("install-problem")
    if summary["installed"]:
        shutil.copy(folder / "serial.log", folder / "serial-install.log")
        with VM(folder, firmware=firmware, disk=disk, share=share, cpus=2,
                secure_boot=secure, second_disk=windows) as vm:
            finished = boot_installed(vm, slow, secure, extra)
            vm.screenshot("installed-5-end")
            summary["booted"] = finished
            time.sleep(5)
        if finished:
            read_share(share, folder)
            summary["checks"] = json.loads((folder / "results/checks.json").read_text())["checks"]
            summary["ok"] = all(check["ok"] for check in summary["checks"])
    share.unlink()
    if windows:
        windows.unlink()
    if summary["ok"]:
        disk.unlink()  # keep the disk only when somebody has to look into it
    return summary


def install_test(iso, results, variants=("uefi", "bios", "secure")):
    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(lambda variant: with_second_try(
            lambda: one_variant(variant, iso, results)), variants))
