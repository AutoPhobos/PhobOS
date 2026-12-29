# STATUS

For whoever continues the build. Rewrite this file, do not append to it.

## Done
- `./build.sh` builds the full ISO (about 2 GB) in a container, also from a fresh clone; `./test.sh` tests it.
- Boots in BIOS and UEFI to the desktop; the full test in the live system passes, with 54 of 54 tools.
- Starts from USB sticks written like Rufus does it (ISO and DD mode, Secure Boot on); a persistent partition keeps files.
- Installs in UEFI, in BIOS, and encrypted with Secure Boot on; each installed system boots and passes its checks. A Windows disk shows up in the boot menu.
- `windows/PhobOS-USB.cmd` gets the ISO and Rufus, checks both and opens Rufus. GitHub tests it on a real Windows at every change.
- An independent tester built it from a fresh clone and installed it by hand; its findings are fixed.
- Desktop: taskbar, Start menu, launcher, snapping, terminal, widget. Seen in virtual machines.
- `phobos` command and lab: 70 unit tests, and doctor, lab and scan pass in the virtual machine.

## Next
1. Try it on real hardware: desktop effects, Wi-Fi, NVIDIA setup, Secure Boot.
2. Try `phobos setup model` and scan a real local model with garak.
3. Try the ISO with the real Rufus, then create the release v0.1.0 on GitHub with the ISO, its `.sha256` and `PhobOS-USB.cmd`: only the owner does that.
4. After building a new ISO, put its name, size, address and checksum into `windows/PhobOS-USB.cmd`.

## Known problems
- Not tested: a stick written by Rufus itself, real hardware, VirtualBox, VMware, dual boot with a real Windows, desktop blur and animations, `phobos setup nvidia`, ollama with a real model.
- No KVM on the build machine: virtual machines run in slow emulation, all tests take about three hours.
- garak runs without PyTorch, so detectors that are Hugging Face models are skipped.
- `promptfoo view` listens on all interfaces and cannot be told otherwise; the firewall covers it.
- An encrypted disk is unlocked by GRUB, which assumes a US keyboard when asking for the passphrase.

## Key decisions
- One tool list, `tools/tools.toml`, feeds the build, `phobos tools`, `phobos doctor` and the smoke test: nothing is named twice.
- No test back door in the ISO: the harness types on the virtual keyboard and reads results from an extra disk.
- ufw as the firewall: easy for users, and it drops all incoming traffic by default.
- `ID=phobos` with `VERSION_CODENAME=trixie` in os-release: own name, and software that looks for Debian still works.
- squashfs with zstd instead of xz: larger, but starts much faster. Level 19, 1 MB blocks and only one copy of the initrd keep the ISO below GitHub's limit of 2 GiB per file; the build stops above it.
- Rufus writes its own SYSLINUX 6.04-pre1 to the stick, not Debian's: tried by hand with its files and installer code, starts in BIOS mode.
- The Windows helper is a batch file: readable, no installation, no PowerShell policy in the way. It never writes to a disk itself.
- systemd-timesyncd with Debian's time servers: a wrong clock breaks TLS and scan reports.
- A VM test starts over once if QEMU itself crashes, never for a failed check.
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
- In Calamares `luksbootkeyfile` runs before `fstab`: otherwise crypttab names no key and an encrypted system cannot boot.
- The boot image of installed systems is readable by root only: on an encrypted disk it contains the key.
