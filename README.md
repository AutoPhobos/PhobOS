<p align="center"><img src="branding/logo/phobos-logo-128.png" alt="PhobOS logo: the cratered moon Phobos"></p>

# PhobOS™

A bootable Linux distribution for cybersecurity **and AI security**, based on Debian 13. Classic security tools are included, and testing language models and AI applications is a core feature instead of an afterthought.

![The PhobOS desktop with a clock, system values and a centred taskbar](branding/screenshots/desktop.jpg)

This is a hobby project. Use it to learn, and test only systems you own or are authorized to test.

## What is in it

- **54 tools, all covered by an automatic test**, for recon, web, networks, passwords, reverse engineering, forensics, exploitation and AI security.
- **AI security ready to use:** garak, PyRIT, promptfoo, AI-Infra-Guard, picklescan, fickling, the Adversarial Robustness Toolbox, JupyterLab and ollama.
- **The `phobos` command**, which ties it together (see below).
- **A practice lab:** an AI assistant that is vulnerable on purpose, reachable only from your own computer.
- **Secure defaults:** firewall on, no listening network services, no SSH server, no telemetry, no default password on installed systems.
- **No GPU needed.** AI models are not included; you download one on demand.
- **A desktop that feels familiar:** laid out like Windows, finished like a well-kept Arch Linux setup (see below).
- Graphical installer for UEFI and legacy BIOS, with optional disk encryption. Works with Secure Boot on.

## The desktop

Xfce with a centred taskbar, a Start menu, window snapping, blur, rounded corners, a styled terminal and a keyboard launcher. The full effects need a graphics card with working OpenGL; virtual machines automatically get a lighter version.

| Start menu | Terminal |
|---|---|
| ![Start menu with search and large icons](branding/screenshots/start-menu.jpg) | ![Terminal with system information and a styled prompt](branding/screenshots/terminal.jpg) |

| Keys | Action |
|---|---|
| Super | Start menu |
| Alt+Space | Launcher: programs, windows, commands |
| Super+E, Super+I, Ctrl+Alt+T | Files, settings, terminal |
| Super+arrows, or drag to an edge | Snap windows to halves and corners |
| Super+D, Super+Tab, Alt+Tab | Show desktop, window overview, switch windows |
| Super+Shift+S, Print | Screenshot of an area, of the screen |
| Super+V, Super+. | Clipboard history, emoji and symbols |
| Super+X, Super+L, Ctrl+Shift+Esc | Quick menu, lock, task manager |

## The `phobos` command

| Command | What it does |
|---|---|
| `phobos doctor` | Checks hardware, graphics card, firewall, open ports and every tool |
| `phobos tools [words]` | Lists and searches the tools by category |
| `phobos lab up` / `phobos lab down` | Starts and stops the practice lab |
| `phobos scan <target>` | Tests an AI application and writes a readable report |
| `phobos setup nvidia` | Installs the NVIDIA driver (optional, installed systems only) |
| `phobos setup model` | Downloads a small local AI model (optional) |

A first try, without any AI model or internet connection:

```bash
phobos lab up
phobos scan http://127.0.0.1:8666
phobos lab down
```

![Report of a scan: weaknesses found in 7 of 7 areas of the practice lab](branding/screenshots/scan-report.jpg)

`phobos scan` asks you to confirm that you are authorized to test the target. Its built-in tests cover areas of the OWASP Top 10 for LLM Applications 2025; `--scanner garak` or `--scanner promptfoo` runs those tools too. Findings are hints that a person should confirm.

## Build it

Ready-made ISOs appear on the [Releases page](https://github.com/AutoPhobos/PhobOS/releases), together with their checksum. To build the ISO yourself, you need Linux or WSL2, Docker, about 40 GB of free disk space and an internet connection.

```bash
git clone https://github.com/AutoPhobos/PhobOS.git
```

```bash
cd PhobOS
```

```bash
./build.sh
```

The ISO and its checksum appear in `out/`. Everything is built in a container; your disks and boot loader are not touched. The folder `work/` only speeds up the next build; delete it if you need the 15 GB back. To test the ISO you also need QEMU, OVMF, mtools and fdisk:

```bash
./test.sh
```

## Try it in a virtual machine

```bash
qemu-system-x86_64 -enable-kvm -cpu host -smp 4 -m 8G -vga virtio -cdrom out/phobos-os-0.1.0-amd64.iso
```

VirtualBox and VMware work the same way: a 64-bit Debian machine with at least 4 GB of memory, and the ISO as its CD. The live system logs in by itself; if you lock it, the password is `live`. To install it, open **Install PhobOS™** on the desktop. The installer needs at least 25 GB of disk space.

## Start it from a USB stick

You need a USB stick with at least 4 GB. **Everything on the stick will be deleted.**

**On Windows 10 or 11, the easy way:** download [`PhobOS-USB.cmd`](https://github.com/AutoPhobos/PhobOS/releases/latest/download/PhobOS-USB.cmd) from the [Releases page](https://github.com/AutoPhobos/PhobOS/releases) and double-click it. It downloads PhobOS and [Rufus](https://rufus.ie), checks that both are complete and unchanged, and opens Rufus with everything chosen except your stick. Then:

1. Under **Device**, check that your stick is chosen.
2. Click **START** and accept what Rufus suggests: **ISO Image mode**, **Yes** to a small download, then **OK**.
3. When the bar says **READY**, close Rufus.

Windows may warn about the file because it has no paid signature. It is a short text file: right-click it and choose **Edit** to read what it does.

**By hand, also on Linux and macOS:** download the ISO from the [Releases page](https://github.com/AutoPhobos/PhobOS/releases) and write it with Rufus or [balenaEtcher](https://etcher.balena.io). To check that the ISO is complete, compare the result of this command in the Windows terminal with the `.sha256` file:

```powershell
certutil -hashfile phobos-os-0.1.0-amd64.iso SHA256
```

**Then start the computer from the stick:**

- The Windows computer you are using: hold **Shift**, click **Restart** in the Start menu, then choose **Use a device** and your stick.
- Any other computer: plug in the stick, switch the computer on and press the key for its boot menu right away, often F12, F9, F11 or Esc.

Choose **PhobOS™ Live**. Secure Boot can stay on. The live system runs from the stick and does not change the computer. It forgets everything when you switch it off, unless you give it room to keep things: with a larger stick, move the slider **Persistent partition size** in Rufus before you click START. Files kept that way are not encrypted. PhobOS has only been tested in virtual machines so far, so back up your data before you install it on a real computer.

## Good to know

- **Disk encryption:** the passphrase prompt at startup assumes a US keyboard. Choose a passphrase whose characters are in the same place on yours; on a German keyboard, avoid Y, Z, umlauts and most symbols.
- Installed systems get the time from Debian's public time servers and updates from Debian. Nothing else is contacted by itself.
- garak runs without PyTorch to keep the ISO small. It skips the few detectors that need a Hugging Face model on your computer.
- nuclei comes without templates. Get them with `nuclei -update-templates`.
- `promptfoo view` listens on all network interfaces. The firewall blocks access from outside.
- promptfoo contacts its maker even with telemetry switched off, so PhobOS blocks that address in `/etc/hosts`.

## Trademark

PhobOS™ is a trademark of Simon Mayer.

The code license does not grant any rights to the name PhobOS or the logo. You may use, change and share the code under its license, but give a changed version its own name and its own logo.

Debian is a trademark of Software in the Public Interest, Inc. PhobOS is based on Debian, but it is not affiliated with or endorsed by Debian or any of the projects listed here.

## Licenses

The code in this repository is licensed under the [GNU GPL 3.0](LICENSE) or later. The wordmark uses shapes of the font Inter (SIL Open Font License 1.1).

Debian packages keep their own licenses, which are in `/usr/share/doc/<package>/copyright` on the system. Based on Tencent Zhuque Lab [AI-Infra-Guard](https://github.com/Tencent/AI-Infra-Guard).

<details><summary>Licenses of the included tools</summary>

<!-- tools: written by scripts/license_table.py -->
| Tool | Category | License |
|---|---|---|
| [nmap](https://nmap.org) | recon | NPSL |
| [masscan](https://github.com/robertdavidgraham/masscan) | recon | AGPL-3.0-only |
| [whatweb](https://morningstarsecurity.com/research/whatweb) | recon | GPL-2.0-or-later |
| [dnsrecon](https://github.com/darkoperator/dnsrecon) | recon | GPL-2.0-only |
| [dig](https://www.isc.org/bind/) | recon | MPL-2.0 |
| [whois](https://github.com/rfc1036/whois) | recon | GPL-2.0-or-later |
| [arp-scan](https://github.com/royhills/arp-scan) | recon | GPL-3.0-or-later |
| [subfinder](https://github.com/projectdiscovery/subfinder) | recon | MIT |
| [sqlmap](https://sqlmap.org) | web | GPL-2.0-or-later |
| [gobuster](https://github.com/OJ/gobuster) | web | Apache-2.0 |
| [ffuf](https://github.com/ffuf/ffuf) | web | MIT |
| [dirb](https://dirb.sourceforge.net) | web | GPL-2.0-or-later |
| [sslscan](https://github.com/rbsec/sslscan) | web | GPL-3.0-or-later |
| [wafw00f](https://github.com/EnableSecurity/wafw00f) | web | BSD-3-Clause |
| [mitmproxy](https://mitmproxy.org) | web | MIT |
| [nuclei](https://github.com/projectdiscovery/nuclei) | web | MIT |
| [wireshark](https://www.wireshark.org) | network | GPL-2.0-or-later |
| [tshark](https://www.wireshark.org) | network | GPL-2.0-or-later |
| [tcpdump](https://www.tcpdump.org) | network | BSD-3-Clause |
| [aircrack-ng](https://www.aircrack-ng.org) | network | GPL-2.0-or-later |
| [netcat](https://salsa.debian.org/debian/netcat-openbsd) | network | BSD-3-Clause |
| [socat](http://www.dest-unreach.org/socat/) | network | GPL-2.0-only |
| [scapy](https://scapy.net) | network | GPL-2.0-only |
| [hping3](https://github.com/antirez/hping) | network | GPL-2.0-only |
| [john](https://www.openwall.com/john/) | passwords | GPL-2.0-or-later |
| [hashcat](https://hashcat.net/hashcat/) | passwords | MIT |
| [hydra](https://github.com/vanhauser-thc/thc-hydra) | passwords | AGPL-3.0-only |
| [hashid](https://psypanda.github.io/hashID/) | passwords | GPL-3.0-or-later |
| [rizin](https://rizin.re) | reversing | LGPL-3.0-only |
| [gdb](https://www.gnu.org/software/gdb/) | reversing | GPL-3.0-or-later |
| [binwalk](https://github.com/ReFirmLabs/binwalk) | reversing | MIT |
| [strace](https://strace.io) | reversing | LGPL-2.1-or-later |
| [objdump](https://www.gnu.org/software/binutils/) | reversing | GPL-3.0-or-later |
| [checksec](https://github.com/slimm609/checksec) | reversing | BSD-3-Clause |
| [sleuthkit](https://www.sleuthkit.org/sleuthkit/) | forensics | CPL-1.0 AND IPL-1.0 AND GPL-2.0-or-later |
| [foremost](https://foremost.sourceforge.net) | forensics | GPL-2.0-or-later |
| [exiftool](https://exiftool.org) | forensics | Artistic-1.0-Perl OR GPL-1.0-or-later |
| [testdisk](https://www.cgsecurity.org) | forensics | GPL-2.0-or-later |
| [dc3dd](https://sourceforge.net/projects/dc3dd/) | forensics | GPL-3.0-or-later |
| [yara](https://virustotal.github.io/yara/) | forensics | BSD-3-Clause |
| [volatility3](https://github.com/volatilityfoundation/volatility3) | forensics | VSL-1.0 |
| [oletools](https://github.com/decalage2/oletools) | forensics | BSD-2-Clause |
| [pwntools](https://github.com/Gallopsled/pwntools) | exploitation | MIT |
| [ROPgadget](https://github.com/JonathanSalwan/ROPgadget) | exploitation | BSD-3-Clause |
| [impacket](https://github.com/fortra/impacket) | exploitation | Impacket-Apache-1.1-modified |
| [garak](https://github.com/NVIDIA/garak) | ai | Apache-2.0 |
| [pyrit](https://github.com/microsoft/PyRIT) | ai | MIT |
| [promptfoo](https://www.promptfoo.dev) | ai | MIT |
| [ai-infra-guard](https://github.com/Tencent/AI-Infra-Guard) | ai | Apache-2.0 |
| [picklescan](https://github.com/mmaitre314/picklescan) | ai | MIT |
| [fickling](https://github.com/trailofbits/fickling) | ai | LGPL-3.0-or-later |
| [art](https://github.com/Trusted-AI/adversarial-robustness-toolbox) | ai | MIT |
| [jupyterlab](https://jupyter.org) | ai | BSD-3-Clause |
| [ollama](https://ollama.com) | ai | MIT |
<!-- /tools -->

</details>
