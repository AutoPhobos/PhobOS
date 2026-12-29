#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Boot the PhobOS ISO in QEMU and check that it works.

    test_iso.py boot     BIOS and UEFI, desktop and security defaults
    test_iso.py guest    every tool, plus phobos doctor, lab and scan
    test_iso.py usb      start from USB sticks, written the two ways Rufus does it
    test_iso.py install  install to a virtual disk and boot the result
"""

import argparse
import json
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from vm import VM, make_share, read_share, with_second_try

REPO = Path(__file__).resolve().parent.parent
GUEST_SCRIPT = REPO / "tests/vm/guest.sh"


def newest_iso():
    images = sorted((REPO / "out").glob("phobos-os-*.iso"), key=lambda p: p.stat().st_mtime)
    if not images:
        sys.exit("No ISO in out/. Run ./build.sh first.")
    return images[-1]


def run_guest(vm, share, mode, timeout):
    """Type the command that starts guest.sh, then wait for it to finish."""
    vm.type(f"sudo mount /dev/disk/by-id/virtio-phobosshare /mnt && sudo bash /mnt/guest.sh {mode}\n")
    finished = vm.wait_serial("PHOBOS-TEST-DONE", timeout)
    time.sleep(5)
    return finished


def boot_test(firmware, iso, results, mode, cpus, name=None, **machine):
    """Boot once and return a summary dictionary. `machine` goes to the VM class."""
    folder = results / (name or f"{mode}-{firmware}")
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    share = make_share(folder / "share.img", [GUEST_SCRIPT])
    started = time.time()
    with VM(folder, firmware=firmware, iso=iso, share=share, cpus=cpus, **machine) as vm:
        # The boot menu waits a few seconds; catch it, then the boot splash.
        for second in range(4, 41, 4):
            time.sleep(4)
            vm.screenshot(f"boot-{second:02}")
        slow = 1 if vm.kvm else 6
        ready = vm.wait_console(300 * slow)
        boot_seconds = round(time.time() - started)
        finished = ready and run_guest(vm, share, mode, 900 * slow)
        vm.press("ctrl", "alt", "f7")
        time.sleep(15 * slow)  # without KVM the wallpaper needs a minute longer
        vm.screenshot("desktop")
    summary = {"firmware": name or firmware, "console_reached": ready, "finished": bool(finished),
               "seconds_to_console": boot_seconds, "checks": []}
    if finished:
        read_share(share, folder)
        report = json.loads((folder / "results/checks.json").read_text())
        summary["checks"] = report["checks"]
    share.unlink()
    summary["ok"] = bool(finished) and all(c["ok"] for c in summary["checks"])
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("what", choices=["boot", "guest", "usb", "install"])
    parser.add_argument("--iso", type=Path)
    parser.add_argument("--results", type=Path, default=REPO / "out/test-results")
    args = parser.parse_args()
    iso = args.iso or newest_iso()
    args.results.mkdir(parents=True, exist_ok=True)

    if args.what == "boot":
        # Both machines run side by side with half of the processors each.
        with ThreadPoolExecutor(2) as pool:
            runs = list(pool.map(lambda f: with_second_try(
                lambda: boot_test(f, iso, args.results, "base", 2)),
                                 ["bios", "uefi"]))
    elif args.what == "guest":
        runs = [with_second_try(lambda: boot_test("uefi", iso, args.results, "full", 4))]
    elif args.what == "usb":
        from usb_test import usb_test
        runs = usb_test(iso, args.results)
    else:
        from install_test import install_test
        runs = install_test(iso, args.results)

    (args.results / f"{args.what}.json").write_text(
        json.dumps({"iso": iso.name, "runs": runs}, indent=2, ensure_ascii=False) + "\n")
    for run in runs:
        print(f"{run['firmware']}: {'passed' if run['ok'] else 'FAILED'}")
        for check in run["checks"]:
            if not check["ok"]:
                print(f"  failed: {check['name']}: {check['output']}")
    sys.exit(0 if all(run["ok"] for run in runs) else 1)


if __name__ == "__main__":
    main()
