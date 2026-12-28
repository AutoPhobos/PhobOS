#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Start the ISO from virtual USB sticks, written the two ways Rufus does it.

Used by test_iso.py.

    image  Rufus' "DD Image mode", also balenaEtcher and dd: the stick is an
           exact copy of the ISO.
    files  Rufus' "ISO Image mode", its default: a FAT32 stick with the files
           of the ISO, and SYSLINUX to start it on computers with a BIOS.
"""

import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from vm import with_second_try

START = 2048  # first sector of the partition, 1 MiB into the stick
MBR = "/usr/lib/syslinux/mbr/mbr.bin"
# Rufus writes such a file, so SYSLINUX finds the menu that is meant for CDs.
SYSLINUX_CFG = "DEFAULT loadconfig\nLABEL loadconfig\n  CONFIG /isolinux/isolinux.cfg\n  APPEND /isolinux/\n"


def run(*command, **options):
    subprocess.run([str(part) for part in command], check=True, **options)


def make_files_stick(iso, path):
    """Copy the files of the ISO to a FAT32 stick that starts on BIOS and UEFI."""
    path.unlink(missing_ok=True)
    with open(path, "wb") as stick:
        stick.truncate(4 * 1000 ** 3)  # a small "4 GB" stick
    run("sfdisk", "-q", path, input=f"label: dos\nstart={START}, type=c, bootable\n", text=True)
    sectors = path.stat().st_size // 512 - START
    part = f"{path}@@{START * 512}"
    run("mformat", "-i", part, "-F", "-T", sectors, "-H", START, "-v", "PHOBOS_0_1", "::")
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        files = Path(folder) / "files"
        run("xorriso", "-osirrox", "on", "-indev", iso, "-extract", "/", files,
            stderr=subprocess.DEVNULL)
        run("chmod", "-R", "u+w", files)
        (files / "syslinux.cfg").write_text(SYSLINUX_CFG)
        run("mcopy", "-s", "-i", part, *sorted(files.iterdir()), "::/")
    run("syslinux", "--install", "--offset", START * 512, path)
    # The first 440 bytes start the marked partition; the partition table follows.
    with open(path, "r+b") as stick:
        stick.write(Path(MBR).read_bytes()[:440])
    return path


def usb_test(iso, results):
    from test_iso import boot_test
    results.mkdir(parents=True, exist_ok=True)
    files = make_files_stick(iso, results / "stick.img")
    # Secure Boot is on for one of them: most new computers have it on.
    runs = [("usb-image-bios", "bios", iso, False), ("usb-files-bios", "bios", files, False),
            ("usb-image-uefi", "uefi", iso, False), ("usb-files-secure", "uefi", files, True)]

    def one(entry):
        name, firmware, stick, secure = entry
        return with_second_try(lambda: boot_test(
            firmware, None, results, "usb", 2, name=name, stick=stick, secure_boot=secure))

    with ThreadPoolExecutor(2) as pool:
        summary = list(pool.map(one, runs))
    files.unlink()
    return summary
