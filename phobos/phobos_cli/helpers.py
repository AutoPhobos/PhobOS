# SPDX-License-Identifier: GPL-3.0-or-later
"""`phobos setup`: optional downloads that are too big or too special for the ISO.

Nothing here happens by itself. Both helpers explain first and then ask.
"""

import json
import os
import re
import subprocess
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

from phobos_cli import console, doctor, gpu
from phobos_cli.console import PhobosError

# --- NVIDIA driver ----------------------------------------------------------

NVIDIA_PACKAGES = ["linux-headers-amd64", "nvidia-driver", "firmware-misc-nonfree"]
SOURCES_FILE = Path("/etc/apt/sources.list.d/phobos-nvidia.sources")
# Debian keeps programs without source code in separate sections.
SOURCES_TEXT = """Types: deb
URIs: http://deb.debian.org/debian
Suites: trixie trixie-updates
Components: contrib non-free non-free-firmware
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg
"""

NVIDIA_EXPLANATION = """This installs NVIDIA's own driver from Debian's package archive.
  - The driver is proprietary: its source code is not public.
  - It needs about 1.5 GB of disk space and a restart.
  - With Secure Boot on, the driver only loads after you enrolled a key
    (https://wiki.debian.org/SecureBoot explains how).
  - To go back: sudo apt purge '*nvidia*' and restart.
"""


def driver_available():
    """True if apt already knows the driver package."""
    policy = console.run_program(["apt-cache", "policy", "nvidia-driver"], timeout=60).output
    candidate = re.search(r"Candidate: (\S+)", policy)
    return candidate is not None and candidate.group(1) != "(none)"


def run_nvidia(options):
    print(NVIDIA_EXPLANATION)
    needs_source = not driver_available()
    commands = [["apt-get", "update"], ["apt-get", "install", *NVIDIA_PACKAGES]]
    print("Steps:")
    if needs_source:
        print(f"  write {SOURCES_FILE} (adds Debian's contrib and non-free sections)")
    for command in commands:
        print("  " + " ".join(command))
    print()
    if options.dry_run:
        print("Dry run: nothing was changed.")
        return console.OK

    if doctor.is_live():
        raise PhobosError("This is the live system. The driver needs a restart, which would "
                          "undo the installation. Install the system to a disk first.")
    if not gpu.has_nvidia(gpu.graphics_cards()):
        raise PhobosError("No NVIDIA graphics card was found, so there is nothing to install.")
    if os.geteuid() != 0:
        raise PhobosError("This needs administrator rights: sudo phobos setup nvidia")
    if not confirmed("Install the driver now?"):
        return console.PROBLEM

    if needs_source:
        SOURCES_FILE.write_text(SOURCES_TEXT)
    for command in commands:
        # apt talks to the user directly and asks its own questions.
        if subprocess.run(command, check=False).returncode != 0:
            print(f"This step failed: {' '.join(command)}")
            return console.PROBLEM
    print("The driver is installed. Restart the computer, then run: phobos doctor")
    return console.OK


def confirmed(question):
    """Only a typed "yes" counts. No terminal means no."""
    answer = console.ask(question + " Type yes to continue: ")
    if answer is None or answer.lower() != "yes":
        print("Nothing was changed.")
        return False
    return True


# --- Local AI model ---------------------------------------------------------

OLLAMA_ADDRESS = "127.0.0.1:11434"
OLLAMA_START_TIMEOUT = 20

# Download sizes as listed in the ollama library. Both models have the
# Apache-2.0 license.
GPU_MODEL = {"name": "qwen3:4b", "size_gb": 2.5, "license": "Apache-2.0",
             "reason": "fits a graphics card with 4 GB"}
CPU_MODEL = {"name": "qwen2.5:1.5b", "size_gb": 1.0, "license": "Apache-2.0",
             "reason": "small enough to run on the processor"}


def suggest_model(vram_gb):
    # Cards sold with 4 GB report a little less than that.
    return GPU_MODEL if vram_gb >= 3.5 else CPU_MODEL


def run_model(options):
    vram = max([card["vram_gb"] for card in gpu.nvidia_cards()], default=0)
    suggestion = suggest_model(vram)
    name = options.name or suggestion["name"]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]*", name):
        raise PhobosError(f"'{console.printable(name)}' is not a valid model name.")

    known = {model["name"]: model for model in (GPU_MODEL, CPU_MODEL)}
    print(f"Graphics memory: {vram} GB" if vram else "No usable NVIDIA card: processor only.")
    if name in known:
        model = known[name]
        print(f"Model:    {name} ({model['reason']})")
        print(f"Download: about {model['size_gb']} GB from ollama.com")
        print(f"License:  {model['license']}")
        check_space(model["size_gb"])
    else:
        print(f"Model:    {name}")
        print(f"Download: size and license are listed at https://ollama.com/library/{name}")
    if doctor.is_live():
        print("Note: in the live system the model is kept in memory and lost at shutdown.")
    if options.dry_run:
        print("Dry run: nothing was downloaded.")
        return console.OK

    if console.find_program("ollama") is None:
        raise PhobosError("ollama is not installed.")
    if not confirmed("Download it now?"):
        return console.PROBLEM
    with ollama_server():
        if subprocess.run([console.find_program("ollama"), "pull", name], check=False).returncode:
            print("The download failed.")
            return console.PROBLEM
    print("\nTry it. ollama has to run in one terminal while you use another:")
    print("  ollama serve")
    print(f"  phobos lab up --ollama-model {name}")
    return console.OK


def check_space(size_gb):
    free = doctor.check_disk()["data"]["free_gb"]
    if free < size_gb * 1.2:
        raise PhobosError(f"Not enough disk space: {free} GB are free.")


def ollama_answers():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://{OLLAMA_ADDRESS}/api/version", timeout=2) as response:
            return "version" in json.loads(response.read(10_000))
    except (OSError, ValueError, TypeError):
        return False


@contextmanager
def ollama_server():
    """Make sure that ollama runs, and stop it again if it was started here.

    It is not a permanent service: nothing should listen without a reason.
    """
    if ollama_answers():
        yield
        return
    server = subprocess.Popen(
        [console.find_program("ollama"), "serve"],
        env=dict(os.environ, OLLAMA_HOST=OLLAMA_ADDRESS),
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + OLLAMA_START_TIMEOUT
        while not ollama_answers():
            if server.poll() is not None or time.monotonic() > deadline:
                raise PhobosError("ollama did not start. Try `ollama serve` to see why.")
            time.sleep(0.2)
        yield
    finally:
        server.terminate()
        server.wait()
