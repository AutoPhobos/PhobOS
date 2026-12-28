# STATUS

For whoever continues the build. Rewrite this file, do not append to it.

## Done
- `./build.sh` builds the full ISO (about 2.2 GB) in a container; `./test.sh` tests it in virtual machines.
- Boots in BIOS and UEFI to the desktop; all 21 checks in the full guest test pass, with 54 of 54 tools.
- Desktop: taskbar, Start menu, launcher, snapping, terminal, widget. Seen in a BIOS virtual machine.
- `phobos` command and lab: 70 unit tests, and doctor, lab and scan tried in the virtual machine.
- Installer test for UEFI and BIOS (`scripts/install_test.py`), without workarounds. Running, not passed yet.

## Next
1. Installer test passes in both modes, including the boot of the installed disks.
2. Build from a clean checkout, repeat every test, independent test, then `main`.
3. Try it on real hardware: desktop effects, Wi-Fi, NVIDIA setup, Secure Boot.

## Known problems
- Not tested: real hardware, desktop blur and animations, `phobos setup nvidia`, Secure Boot, encrypted installs.
- No KVM on the build machine: virtual machines run in slow emulation, tests take over an hour.
- garak runs without PyTorch, so detectors that are Hugging Face models are skipped.
- `promptfoo view` listens on all interfaces and cannot be told otherwise; the firewall covers it.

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
- `phobos-hidpi` is a second window theme: Xfce cannot scale window frames, and 4K screens need them.
- Virtual machines get simple shadows and no blur: software rendering is too slow for the full effects.
- The live system never locks by itself, installed systems do. The live password is `live`.
- The wallpaper wordmark sits at the lower left, 13 % or more from every edge, so no screen shape crops it.
- `prefer_grub_d: false` in Calamares: otherwise it writes its boot options to a file GRUB does not read.
- The installer test clicks instead of using Alt+N: slow machines lose the Alt key.
