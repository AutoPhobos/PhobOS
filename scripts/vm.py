#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Drive a PhobOS virtual machine from outside, the way a person would.

The ISO contains no test account, agent or other back door. This module starts
QEMU, looks at the screen and types on the virtual keyboard. Test scripts reach
the machine on a small extra disk, and their results come back on it.
"""

import json
import shutil
import signal
import socket
import subprocess
import time
from pathlib import Path

OVMF_CODE = Path("/usr/share/OVMF/OVMF_CODE_4M.fd")
OVMF_VARS = Path("/usr/share/OVMF/OVMF_VARS_4M.fd")
# These start only signed boot loaders, like most computers in the shops.
SECURE_CODE = Path("/usr/share/OVMF/OVMF_CODE_4M.ms.fd")
SECURE_VARS = Path("/usr/share/OVMF/OVMF_VARS_4M.ms.fd")

# QEMU names keys by their position on a US keyboard.
PLAIN = {" ": "spc", "-": "minus", "=": "equal", "[": "bracket_left", "]": "bracket_right",
         ";": "semicolon", "'": "apostrophe", "`": "grave_accent", "\\": "backslash",
         ",": "comma", ".": "dot", "/": "slash", "\n": "ret", "\t": "tab"}
SHIFTED = {"!": "1", "@": "2", "#": "3", "$": "4", "%": "5", "^": "6", "&": "7", "*": "8",
           "(": "9", ")": "0", "_": "minus", "+": "equal", "{": "bracket_left",
           "}": "bracket_right", ":": "semicolon", '"': "apostrophe", "~": "grave_accent",
           "|": "backslash", "<": "comma", ">": "dot", "?": "slash"}


def keys_for(char):
    """Return the list of keys to press together for one character."""
    if char in PLAIN:
        return [PLAIN[char]]
    if char in SHIFTED:
        return ["shift", SHIFTED[char]]
    if char.isupper():
        return ["shift", char.lower()]
    return [char]


class EmulatorCrash(Exception):
    """QEMU itself crashed, which says nothing about PhobOS."""


def with_second_try(run):
    """Call run() again, once, if QEMU crashed. Emulation without KVM does that at times."""
    try:
        return run()
    except EmulatorCrash as problem:
        print(f"{problem}, starting this machine once more", flush=True)
        return run()


class VM:
    """One running virtual machine. Use it in a `with` block so it always stops."""

    def __init__(self, folder, firmware="bios", iso=None, disk=None, share=None,
                 memory=4096, cpus=4, network=True, secure_boot=False, second_disk=None,
                 stick=None):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.serial_log = self.folder / "serial.log"
        self.serial_log.write_text("")
        self.qmp_path = self.folder / "qmp.sock"
        self.qmp_path.unlink(missing_ok=True)

        # KVM makes the machine about ten times faster, but cloud machines
        # often lack it. Everything here also works with plain emulation.
        self.kvm = Path("/dev/kvm").exists()
        accel = ["-accel", "kvm", "-cpu", "host"] if self.kvm else \
                ["-accel", "tcg,thread=multi,tb-size=1024", "-cpu", "max"]

        cmd = ["qemu-system-x86_64", "-machine", "q35,smm=on" if secure_boot else "q35", *accel,
               "-m", str(memory), "-smp", str(cpus),
               "-display", "none", "-device", "VGA,xres=1280,yres=800,edid=on",
               "-serial", f"file:{self.serial_log}",
               "-qmp", f"unix:{self.qmp_path},server=on,wait=off",
               "-device", "qemu-xhci", "-device", "usb-tablet",
               "-device", "virtio-rng-pci"]
        if network:
            cmd += ["-nic", "user,model=virtio-net-pci"]
        else:
            cmd += ["-nic", "none"]
        if firmware == "uefi":
            # UEFI saves its settings, so each machine gets its own copy.
            variables = self.folder / "uefi-vars.fd"
            if not variables.exists():
                shutil.copy(SECURE_VARS if secure_boot else OVMF_VARS, variables)
            if secure_boot:
                cmd += ["-global", "driver=cfi.pflash01,property=secure,value=on"]
            code = SECURE_CODE if secure_boot else OVMF_CODE
            cmd += ["-drive", f"if=pflash,format=raw,readonly=on,file={code}",
                    "-drive", f"if=pflash,format=raw,file={variables}"]
        if disk:
            cmd += ["-drive", f"file={disk},if=none,id=main,format=qcow2,cache=unsafe",
                    "-device", "virtio-blk-pci,drive=main,serial=phobosdisk"]
        if share:
            cmd += ["-drive", f"file={share},if=none,id=share,format=raw,cache=writethrough",
                    "-device", "virtio-blk-pci,drive=share,serial=phobosshare"]
        if stick:
            # The stick stays as it was: changes go to a temporary file.
            cmd += ["-drive", f"file={stick},if=none,id=stick,format=raw,snapshot=on",
                    "-device", "usb-storage,drive=stick,removable=on,bootindex=0"]
        if second_disk:
            cmd += ["-drive", f"file={second_disk},if=none,id=second,format=raw",
                    "-device", "virtio-blk-pci,drive=second,serial=phobossecond"]
        if iso:
            cmd += ["-cdrom", str(iso), "-boot", "d"]
        self.cmd = cmd
        self.process = None
        self.qmp = None

    def __enter__(self):
        errors = open(self.folder / "qemu.log", "w")
        self.process = subprocess.Popen(self.cmd, stdout=errors, stderr=errors)
        for _ in range(100):
            if self.qmp_path.exists():
                break
            if self.process.poll() is not None:
                raise RuntimeError((self.folder / "qemu.log").read_text())
            time.sleep(0.1)
        self.socket = socket.socket(socket.AF_UNIX)
        self.socket.connect(str(self.qmp_path))
        self.qmp = self.socket.makefile("rw")
        self.qmp.readline()  # greeting
        self.command("qmp_capabilities")
        return self

    def __exit__(self, *_):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(20)
            except subprocess.TimeoutExpired:
                self.process.kill()

    def command(self, name, **arguments):
        """Send one command to QEMU and return its answer."""
        try:
            self.qmp.write(json.dumps({"execute": name, "arguments": arguments}) + "\n")
            self.qmp.flush()
            return self._answer()
        except (BrokenPipeError, ConnectionResetError, json.JSONDecodeError):
            time.sleep(1)
            if self.process.poll() == -signal.SIGSEGV:
                raise EmulatorCrash(f"{self.folder.name}: QEMU crashed") from None
            raise

    def _answer(self):
        while True:
            reply = json.loads(self.qmp.readline())
            if "return" in reply:
                return reply["return"]
            if "error" in reply:
                raise RuntimeError(reply["error"]["desc"])
            # Anything else is an event, such as a reset. Skip it.

    def screenshot(self, name):
        path = self.folder / f"{name}.png"
        self.command("screendump", filename=str(path), format="png")
        return path

    def press(self, *keys, hold=80):
        self.command("send-key", keys=[{"type": "qcode", "data": k} for k in keys],
                     **{"hold-time": hold})
        time.sleep(hold / 1000 + 0.05)

    def type(self, text):
        for char in text:
            self.press(*keys_for(char), hold=40)

    def click(self, x, y, width=1280, height=800, times=1):
        """Click at a point, given in pixels of a screen of width x height."""
        # QEMU counts both directions from 0 to 32767, whatever the resolution.
        position = [{"type": "abs", "data": {"axis": "x", "value": x * 32767 // width}},
                    {"type": "abs", "data": {"axis": "y", "value": y * 32767 // height}}]
        self.command("input-send-event", events=position)
        time.sleep(0.3)
        for down in (True, False) * times:
            self.command("input-send-event",
                         events=[{"type": "btn", "data": {"button": "left", "down": down}}])
            time.sleep(0.05)

    def serial(self):
        return self.serial_log.read_text(errors="replace")

    def alive(self):
        return self.process.poll() is None

    def wait_serial(self, marker, timeout):
        """Wait until the machine prints `marker` on its serial port."""
        end = time.time() + timeout
        while time.time() < end:
            if marker in self.serial():
                return True
            if not self.alive():
                return False
            time.sleep(1)
        return False

    def wait_console(self, timeout, login=None):
        """Wait until text console 2 answers.

        In the live system that console is logged in already. On an installed
        system, pass login=(user, password).
        """
        end = time.time() + timeout
        attempt = 0
        while time.time() < end:
            attempt += 1
            marker = f"CONSOLE-{attempt}-OK"
            self.press("ctrl", "alt", "f2")
            time.sleep(3)
            if login:
                self.type(login[0] + "\n")
                time.sleep(6)
                self.type(login[1] + "\n")
                time.sleep(8)
            # The marker is split, so the echoed command cannot match it.
            command = f"echo CONSOLE-{attempt}-'OK' | sudo tee /dev/ttyS0"
            self.type(command + "\n")
            if login:
                time.sleep(4)
                self.type(login[1] + "\n")
            if self.wait_serial(marker, 15):
                return True
            self.screenshot("waiting")  # shows what went wrong if nothing answers
        return False


def make_share(path, files, size_mb=64):
    """Create the small exchange disk and copy `files` (paths) onto it."""
    path = Path(path)
    path.unlink(missing_ok=True)
    with open(path, "wb") as f:
        f.truncate(size_mb * 1024 * 1024)
    subprocess.run(["mkfs.vfat", "-n", "PHOBOSTEST", str(path)], check=True,
                   stdout=subprocess.DEVNULL)
    for file in files:
        subprocess.run(["mcopy", "-i", str(path), str(file), "::/"], check=True)
    return path


def make_windows_disk(path, size_mb=128):
    """Create a disk that looks to os-prober as if Windows were installed on it.

    It only has an EFI partition with two files of the right names, no Windows.
    """
    path = Path(path)
    path.unlink(missing_ok=True)
    with open(path, "wb") as f:
        f.truncate(size_mb * 1024 * 1024)
    subprocess.run(["sfdisk", "-q", str(path)], input="label: gpt\nstart=2048, type=uefi\n",
                   text=True, check=True)
    part = f"{path}@@1M"
    # Leaves room for the copy of the partition table at the end of the disk.
    subprocess.run(["mformat", "-i", part, "-F", "-T", str((size_mb - 2) * 2048), "::"], check=True)
    for folder in ("EFI", "EFI/Microsoft", "EFI/Microsoft/Boot"):
        subprocess.run(["mmd", "-i", part, f"::/{folder}"], check=True)
    for name in ("bootmgfw.efi", "BCD"):
        subprocess.run(["mcopy", "-i", part, "-", f"::/EFI/Microsoft/Boot/{name}"],
                       input=b"Windows Boot Manager", check=True)
    return path


def read_share(path, folder):
    """Copy everything on the exchange disk to `folder`."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mcopy", "-s", "-n", "-o", "-i", str(path), "::/*", str(folder)], check=True)
    return folder
