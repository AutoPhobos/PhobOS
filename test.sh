#!/bin/bash
# Tests PhobOS: ./test.sh [repo|python|boot|guest|usb|install|all]
#
#   repo     spelling of the name, secrets, large files, shell syntax
#   python   unit tests of the phobos command
#   boot     boots the ISO in BIOS and UEFI mode and takes screenshots
#   guest    runs the smoke test, doctor, lab and scan inside the VM
#   usb      starts from USB sticks as Rufus writes them
#   install  installs to a virtual disk and boots the result
#
# Results are written to out/test-results/ as JSON and PNG files.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
what="${1:-all}"
results=out/test-results
mkdir -p "$results"

run_repo()   { bash scripts/check-repo.sh; }
run_python() { python3 -m unittest discover -s tests/python -t tests/python; }
run_vm()     { python3 scripts/test_iso.py "$1" --results "$results"; }

case "$what" in
    repo)   run_repo ;;
    python) run_python ;;
    boot|guest|usb|install) run_vm "$what" ;;
    all)    run_repo; run_python; run_vm boot; run_vm guest; run_vm usb; run_vm install ;;
    *)      sed -n '2,12p' "$0"; exit 2 ;;
esac
