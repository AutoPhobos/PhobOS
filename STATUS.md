# STATUS

For whoever continues the build. Rewrite this file, do not append to it.

## Done
- Build pipeline: `build.sh` (Docker container, live-build), stages `minimal` and `full`. Not run yet.
- VM harness and test runner: `scripts/vm.py`, `test.sh`. Tried on bare BIOS and UEFI firmware only.
- `phobos` command and lab: 70 unit tests pass, also tried with real garak and promptfoo.
- Tools: 54 in `tools/tools.toml`. All upstream tools installed and passed their smoke test in a container.
- Artwork in `branding/`, connected by `scripts/stage-full.sh` and the hooks. Not seen on Debian 13 yet.
- Installer configuration for Calamares, written but never run.

## Next
1. Needs the Debian mirror: check the package names marked "confirm in trixie", build the minimal ISO, boot it.
2. Boot menus of the ISO: adapt live-build's GRUB and syslinux templates to `branding/grub` and `branding/isolinux`.
3. Full ISO, then `test.sh boot` and `test.sh guest`.
4. Write `scripts/install_test.py` (drives Calamares by mouse and keyboard); `test_iso.py install` needs it.
5. README, screenshots, clean build, independent test.

## Known problems
- The Debian mirrors were not reachable from the cloud machine used so far, so no ISO exists yet.
- No KVM there either: virtual machines run in slow emulation.
- garak runs without PyTorch, so detectors that are Hugging Face models are skipped.
- `promptfoo view` listens on all interfaces and cannot be told otherwise; the firewall covers it.
- Model names and sizes in `phobos setup model` are not checked against the ollama library yet.

## Key decisions
- One tool list, `tools/tools.toml`, feeds the build, `phobos tools`, `phobos doctor` and the smoke test: nothing is named twice.
- No test back door in the ISO: the harness types on the virtual keyboard and reads results from an extra disk.
- ufw as the firewall: easy for users, and it drops all incoming traffic by default.
- `ID=phobos` with `VERSION_CODENAME=trixie` in os-release: own name, and software that looks for Debian still works.
- squashfs with zstd instead of xz: larger, but starts much faster.
- Calamares makes no GeoIP or internet check: installing contacts nobody.
- Commits use GitHub's no-reply address: the repo is public.
- promptfoo pings its maker even with telemetry off, so `/etc/hosts` in the image sends that name nowhere.
- Boot entry is called `phobos`, with a copy of grub.cfg in `EFI/debian`, where Debian's signed GRUB looks for it.
- picklescan and fickling instead of modelscan: it missed 5 of 9 malicious samples.
