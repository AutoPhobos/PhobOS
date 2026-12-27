# STATUS

For whoever continues the build. Rewrite this file, do not append to it.

## Done
- Build pipeline: `build.sh` (Docker container, live-build), stages `minimal` and `full`. Not run yet.
- VM harness: `scripts/vm.py` types and takes screenshots through QEMU. Tried on bare BIOS and UEFI firmware.
- Test runner: `test.sh`, repo check: `scripts/check-repo.sh` (passes).
- Installer configuration for Calamares, written but never run.

## Next
1. Merge the artwork, the `phobos` command with the lab, and the tool list with its installer script.
2. Build the minimal ISO and boot it, then the full one.
3. Write `scripts/install_test.py` (drives Calamares by mouse and keyboard); `test_iso.py install` needs it.
4. README, screenshots, clean build, independent test.

## Known problems
- The Debian mirrors are not reachable from the cloud machine used so far, so no ISO exists yet.
- No KVM there either: virtual machines run in slow emulation.

## Key decisions
- One tool list, `tools/tools.toml`, feeds the build, `phobos tools`, `phobos doctor` and the smoke test: nothing is named twice.
- No test back door in the ISO: the harness types on the virtual keyboard and reads results from an extra disk.
- ufw as the firewall: easy for users, and it drops all incoming traffic by default.
- `ID=phobos` with `VERSION_CODENAME=trixie` in os-release: own name, and software that looks for Debian still works.
- squashfs with zstd instead of xz: larger, but starts much faster.
- Calamares makes no GeoIP or internet check: installing contacts nobody.
- Commits use GitHub's no-reply address: the repo is public.
