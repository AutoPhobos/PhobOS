# SPDX-License-Identifier: GPL-3.0-or-later
"""Find graphics cards and suggest AI models that fit."""

from phobos_cli import console

NVIDIA_QUERY = ["nvidia-smi", "--query-gpu=name,memory.total,driver_version",
                "--format=csv,noheader,nounits"]

# Rule of thumb for models in the usual 4-bit format: a model with N billion
# parameters needs roughly 0.7 x N GB, and about 1 GB more for the conversation.
# (needed memory in GB, model size)
MODEL_SIZES = [
    (24, "up to about 30 billion parameters"),
    (16, "up to about 20 billion parameters"),
    (11, "up to about 12 billion parameters"),
    (7, "up to about 8 billion parameters"),
    (3.5, "up to about 4 billion parameters"),
    (2, "up to about 1.5 billion parameters"),
]


def model_size_for(memory_gb):
    """Return the largest model size that fits, as text."""
    for needed, size in MODEL_SIZES:
        if memory_gb >= needed:
            return size
    return "less than 1 billion parameters"


def parse_lspci(output):
    """Return the names of the graphics cards from the output of lspci."""
    names = []
    for line in output.splitlines():
        # Example: 01:00.0 VGA compatible controller: NVIDIA Corporation TU117M (rev a1)
        slot_and_class, separator, name = line.partition(": ")
        if separator and any(kind in slot_and_class for kind in ("VGA", "3D", "Display")):
            names.append(name.strip())
    return names


def parse_nvidia_smi(output):
    """Return a list of cards with name, memory and driver version."""
    cards = []
    for line in output.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) == 3 and parts[1].isdigit():
            cards.append({"name": parts[0], "vram_gb": round(int(parts[1]) / 1024, 1),
                          "driver": parts[2]})
    return cards


def graphics_cards():
    return parse_lspci(console.run_program(["lspci"], timeout=10).output)


def nvidia_cards():
    """Cards that the NVIDIA driver can use. Empty without driver or card."""
    result = console.run_program(NVIDIA_QUERY, timeout=20)
    return parse_nvidia_smi(result.output) if result.exit_code == 0 else []


def has_nvidia(card_names):
    return any("nvidia" in name.lower() for name in card_names)
