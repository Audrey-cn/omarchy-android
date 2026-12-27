<div align="center">

<img src="docs/assets/omarchy-icon.png" alt="" width="84" height="84" />

# Omarchy Android

<p><strong>Run Ubuntu 24.04 and Sway on an ARM64 Android phone or tablet without root.</strong><br />
Use a touchscreen or keyboard on the phone, or connect from Oria over SSH. An <a href="docs/reports/device-evidence.md">earlier Redmi K90 Pro Max test</a> recorded SSH and a tunneled VNC handshake on Android 17.</p>

<p>
  <a href="https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.8"><img src="https://img.shields.io/badge/APK-v1.0.8-4E73C8?style=flat-square&amp;labelColor=1A2030" alt="APK v1.0.8"></a>
  <img src="https://img.shields.io/badge/Android-ARM64_Rootless-2E7D5B?style=flat-square&amp;labelColor=1A2030" alt="Android ARM64 Rootless">
  <img src="https://img.shields.io/badge/Ubuntu-24.04_%2B_Sway_Wayland-B5542E?style=flat-square&amp;labelColor=1A2030" alt="Ubuntu 24.04 + Sway Wayland">
  <a href="https://github.com/Audrey-cn/Oria"><img src="https://img.shields.io/badge/Companion-Oria_Pocket_Server-6C5B8B?style=flat-square&amp;labelColor=1A2030" alt="Companion: Oria Pocket Server"></a>
  <a href="LICENSES.md"><img src="https://img.shields.io/badge/License-GPL--3.0%2B_%7C_MIT_%7C_MITNC-5A6778?style=flat-square&amp;labelColor=1A2030" alt="License: GPL-3.0+ | MIT | MITNC"></a>
</p>

<p><strong>English</strong> | <a href="README.zh-CN.md"><strong>简体中文</strong></a></p>

<p>
  <a href="https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.8"><strong>Get the APK</strong></a> ·
  <a href="#-real-device-showcase">Showcase</a> ·
  <a href="#-pocket-server--oria">Pocket Server × Oria</a> ·
  <a href="#-how-omarchy-android-is-different">Why Omarchy</a> ·
  <a href="#-quick-start">Quick Start</a> ·
  <a href="#-real-device-results">Device Tests</a> ·
  <a href="docs/ARCHITECTURE.md">Architecture</a>
</p>

</div>

---

## ⚡ Quick Start

**Rootless app** · You need an ARM64 Android device (Android 9 or newer). Allow about 4.45 GB for online installation, or about 5.39 GB if importing a local archive and retaining the original on the phone. Download time depends on your connection.

1. Get `OmarchyAndroid-v1.0.8-arm64.apk` from the [v1.0.8 release](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.8). Install and open the app. The app includes the display and PRoot runtime. You can skip Termux.
2. Refresh the [image catalog](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-images), confirm `desktop-ubuntu24-0af829eedf10`, then tap **Download and install desktop**. You can pause, resume or import a matching `rootfs.tar.zst`.
3. Tap **Launch desktop**. Look for the Sway desktop and top bar, then try the floating keyboard or press `Super + Space` to open the app grid.

**Existing installations**　Install the signed APK over the existing app. Keep your Ubuntu guest and update the [desktop component](docs/component-updates.md) from its Update Center. Save your work before using [system backup and recovery](docs/system-recovery.md) for Ubuntu package upgrades.

[Installation and updates](docs/initial-install.md#english) · [Device tests](docs/reports/device-evidence.md) · [Rooted chroot route](docs/root-chroot.md) · [Optional remote access](docs/always-on-home-server.md#english) · [Community testing protocol and compatibility matrix](docs/device-compatibility-testing.md)

---

## 📱 Real-Device Showcase

These earlier screenshots come from two phones (**Redmi K90 Pro Max · Android 17 Rootless** &amp; **Redmi K20 Pro · ARM64**):

| Tokyo Night Breathing Splash &amp; Attribution | 4-Step Interactive High-DPI Onboarding |
| :---: | :---: |
| ![Tokyo Night cold-start breathing splash with circular author avatar](docs/assets/showcase-geek-splash.png) | ![Interactive 4-step onboarding with live 1.5x scaling and guide arrow](docs/assets/showcase-onboarding-4step.png) |
| **Bottom Dock (`Super + D`) &amp; Live Update Progress** | **Hermes Desktop + Local AI Tool Calling** |
| ![Tokyo Night Nerd Font bottom dock and terminal progress bar update](docs/assets/showcase-bottom-dock.png) | ![Hermes Desktop running locally with live Chinese replies and terminal tool execution](docs/assets/showcase-ai-hermes.png) |
| **Native ARM64 VS Code (Wayland)** | **Native ARM64 Codex / ChatGPT Desktop** |
| ![Microsoft Visual Studio Code ARM64 running natively on Sway Wayland](docs/assets/showcase-vscode.png) | ![OpenAI Codex / ChatGPT Desktop ARM64 running natively on Sway Wayland](docs/assets/showcase-codex-desktop.png) |
| **Firefox + `ffmpeg` HTML5 Video &amp; Danmaku** | **Transparent Floating Keyboard &amp; Edge Handle** |
| ![Mozilla Firefox playing Bilibili HTML5 video and danmaku on Android 17 Rootless](docs/assets/showcase-firefox-bilibili.png) | ![Linux desktop with the 0.70x transparent floating keyboard](docs/assets/showcase-floating-keyboard.png) |

---

## 🔋 Pocket Server × Oria

The [Oria](https://github.com/Audrey-cn/Oria) connection is optional. Choose the environment you want to reach. The app and an external Termux session have separate files and services.

| Where you work | How to start | What the remote desktop shows |
| --- | --- | --- |
| Inside the app’s Ubuntu desktop | Open a terminal in Sway. Check `omarchy-pocket-server --dry-run`. If the command is missing, check desktop component updates. | WayVNC can share the running Sway session. |
| External Termux with a source checkout | From the repository root in Termux, check `bash scripts/home-server-mode.sh --dry-run`. | TigerVNC provides a separate display in Termux. |

The checks above show settings without starting services. [Configure access first](docs/always-on-home-server.md#english). The launcher defaults to SSH on port 8022 with VNC off. Add `--with-vnc` for authenticated VNC on loopback and `--with-tailscale` for userspace Tailscale SSH on port 22. Keep the launcher running and start it manually after reboot.

**Connection evidence.** The [earlier K90 test](docs/reports/device-evidence.md) recorded cross-network SSH and an `RFB 003.008` greeting through Oria’s tunnel. That record predates the current image and does not establish VNC login or keyboard input. [About 3 W at the wall](docs/always-on-home-server.md#english) is a light-load planning estimate. Power draw and overnight availability still need measurement on each device.

### Can you reconnect after locking the phone?

**[One USB test on Android 15](docs/reports/two-device-20261215.md#usb-ssh)** succeeded with the Redmi plugged in and asleep for 623 seconds. This isolated build used a loopback SSH server. Wi-Fi, VPN and VNC were outside the test.

Try the [lock-screen test](docs/always-on-home-server.md#lock-screen-test) after the first successful connection. Keep the network and charger state unchanged. Try each connection you used before locking.

```mermaid
flowchart TD
  A["Connect while unlocked"] --> B["Lock for 10 minutes"]
  B --> C{"Can you reconnect while locked?"}
  C -->|Yes| D["Record which services responded"]
  C -->|No| E["Unlock and retry. Record any manual restart"]
```

[Share a device report](https://github.com/Audrey-cn/omarchy-android/issues/new?template=device_report.yml) with the duration, result and any steps needed to reconnect. Remove addresses, credentials and personal details.

---

## 🧭 How Omarchy Android Is Different

| Area | What to try |
| --- | --- |
| Touch and keyboard | Use the in-app edge handle, floating keyboard and portrait viewport adjustment without an Android overlay permission. |
| Desktop sessions | Follow startup progress and stop the session from the Android notification. |
| ARM64 applications | Try VS Code, Codex, Claude, Hermes or Firefox. See the [earlier screenshots](#-real-device-showcase) for examples. |
| Updates | Choose a download mirror, resume interrupted transfers and check component versions separately from the APK. |

### Engineering Details Under the Hood

<details>
<summary><strong>1. Mobile-Native Ergonomics &amp; Zero-Permission Floating Controls</strong></summary>

- **Zero-permission edge handle &amp; redesigned floating OSK:** Runs in-process inside the display activity — no overlay permission required. Tap for controls, double-tap for the dual-mode floating keyboard (compact bar + layered symbols, long-press key repeat, thin opacity slider &amp; drag pill), long-press for Android IME/voice input, or drag to either screen edge.
- **Universal WebKitGTK / Tauri paste &amp; smart-focus:** Auto-detects any WebKitGTK/Tauri window via `/proc/<pid>/maps` for reliable direct-type paste (including CC Switch) and automatically restarts `deck-bridge` after desktop updates.
- **Tokyo Night Bottom Dock (`Super + D`), 4-Step Onboarding &amp; R-Corner Safe Margins:** Solid rounded GTK Layer-Shell dock with JetBrainsMono Nerd Font icons; curved guide arrows walk through `1.5×` high-DPI live scaling; configurable corner padding keeps Waybar clear of rounded phone bezels; hard-locked orientation + portrait soft-keyboard viewport shrink.

</details>

<details>
<summary><strong>2. Thoughtful Startup, Residency &amp; Data-Safe Shutdown</strong></summary>

- **Zero-black-screen polish:** Cold starts display a Tokyo Night breathing splash with staged progress (`Linux container` → `Graphics display` → `Sway desktop & top bar`) and an offline circular author badge. Warm resumes use a **300 ms delay threshold** so fast app switches are completely flash-free.
- **Single unified notification &amp; graceful `SIGTERM` shutdown:** Upstream `Termux:X11`'s duplicate notification is suppressed, leaving one clean **Omarchy Desktop** card with a native **Stop Desktop** action. Stopping sends `SIGTERM` to flush PRoot/SQLite databases before tearing down `:xserver` and freeing battery/RAM.

</details>

<details>
<summary><strong>3. Hardened Native ARM64 AI &amp; Developer Suite</strong></summary>

- **Hermes Desktop + Local Agent:** SHA-256 verified upstream ARM64 build, fingerprinted onboarding timeout repair, local `node-pty` rebuild for Ubuntu 24.04, global `UV_LINK_MODE=copy`, and automatic pre-launch venv self-healer (`omarchy-ensure-hermes-venv`).
- **Claude Desktop + CC Switch:** Official Anthropic ARM64 APT repo with `--no-install-recommends` (preventing 1.5 GB bloat and `systemd-resolved` DNS breakage), 1-second single-repo metadata refresh, and automatic **3P Gateway** (`--user-data-dir=/root/.config/Claude-3p`) detection.
- **Codex / ChatGPT Desktop, VS Code, Helix &amp; Firefox + `ffmpeg`:** Native ARM64 builds with Wayland IME, PRoot-safe HTML5 video/danmaku (`MOZ_SHM_NO_SEALS=1`, `media.cubeb.sandbox=false`), PulseAudio audio bridge, `fcitx5` Pinyin IME, strict `Exec=/TryExec=` App Grid icon deduplication, and verified HTTPS proxy auto-detection (`18888 / 7890 / 7897 / 10809 / 10808`).

</details>

<details>
<summary><strong>4. Global &amp; China-Friendly Mirror Failover</strong></summary>

- Switch between **GitHub Direct**, **China Mirror**, or **Custom Mirror** in both the APK setup flow and the 2-path GTK Update Center (**Omarchy Desktop** + **Linux APT**).
- Same-source HTTP `Range` retries (up to 2× on LTE drops), automatic GitHub Releases Atom + web redirect fallback on `403`/`429` rate limits, SHA-256 fallback to official GitHub releases, live terminal transfer speed/ETA, and instant rollback via `omarchy-component-update recover`.

</details>

### Edge-Handle Gestures &amp; Core Shortcuts

| Edge Handle Gesture | Action | Core Shortcut (`Super` or `Alt`) | Action |
| :--- | :--- | :--- | :--- |
| **Tap** | Expand floating control panel (keyboard, IME, orientation, settings, Stop Desktop) | `Super + Space` | Open App Grid |
| **Double-tap** | Toggle transparent `0.70×` floating keyboard | `Super + D` | Toggle Tokyo Night Bottom Dock |
| **Long-press (350 ms)** | Open Android IME / voice input with haptic feedback | `Super + Enter` | Open Alacritty terminal |
| **Drag** | Reposition vertically &amp; snap to left/right edge | `Super + W` / `Super + 1…5` | Close window / Switch workspaces |
| | | `Super + K` / `Super + Alt + Space` | Shortcut guide / Omarchy menu |

---

## ✅ Real-Device Results

[Device records by build](docs/reports/device-evidence.md) · [Verify 52 desktop files across two releases](docs/reports/initial-desktop-20261215.md#english)

| Device | Test conditions | Observations |
| --- | --- | --- |
| **Redmi Note 12 Turbo & 25102RKBEC** | Android 15 & 17 · isolated development APK · desktop updated to 1.0.31 | [Two-device test and download log](docs/reports/two-device-20261215.md). GitHub via USB on Android 15, local import on 17. Both ran Sway, wallpaper and terminal commands after the update. Android 17 showed a page-size warning. |
| **Redmi Note 12 Turbo** | Android 15 · HyperOS 3 · ARM64 · release APK v1.0.5 | [Offline import and first launch](docs/reports/device-evidence.md) with `6c8d51b24f4c` reached Sway. App search worked. Black background, no usable Alacritty window. In-app download incomplete. |
| **Redmi K90 Pro Max** | Android 17 · rootless · [v1.0.4 → v1.0.5](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.5) with desktop component 1.0.30 | In-place upgrade, moving windows and switching workspaces from the floating keyboard, and Waybar updates. The earlier SSH test is separate. |
| **Redmi K20 Pro** | [Earlier installation](docs/reports/online-installer-k20-20261123.md) and [component maintenance](docs/reports/update-maintenance-k20-20261124.md#L39-L43) | An isolated acceptance app completed offline import and a full resume via a temporary proxy. All 13 file hashes matched after upgrading test builds 62 → 72. Root chroot was tested separately. |

---

## 📌 Pinned Baselines &amp; Optional Root Route

| Component | Baseline | Update Channel |
| :--- | :--- | :--- |
| **Android app** | [v1.0.8](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.8) (`versionCode 108`) | Install over the existing signed app. Uninstalling removes its private data. |
| **Initial Ubuntu image** | [Image catalog](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-images) | For new installs. Check the image ID in the app. Refreshing the catalog leaves an installed desktop unchanged. |
| **Desktop components** | [desktop-v1.0.42](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-v1.0.42) | Check the installed version in the guest and update explicitly from the desktop Update Center. |
| **Pocket Server** | `openssh-server`, `wayvnc`, `tailscale` | Listed in the [online image manifest](https://github.com/Audrey-cn/omarchy-android/releases/download/desktop-ubuntu24-0af829eedf10/packages.tsv). [Check the launcher and configure access](docs/always-on-home-server.md#english) before use. |
| **Chromium / Playwright** | **128.0.6613.18** | Pinned for verified PRoot compatibility; Mozilla Firefox DEB + `ffmpeg` preinstalled. |
| **Hermes Desktop** | **2026.9.7-7** | Reviewed upstream ARM64 build with fingerprinted onboarding, PTY &amp; venv repairs. |
| **Ubuntu Base** | **24.04 LTS ARM64** | Standard `apt` updates inside the guest. |

<details>
<summary>Optional Root chroot installation (for rooted devices using external Termux:X11)</summary>

See [docs/root-chroot.md](docs/root-chroot.md) for full details:

```bash
git clone https://github.com/Audrey-cn/omarchy-android.git
cd omarchy-android
./install.sh --mode chroot --inspect
./install.sh --mode chroot
```

</details>

---

## 🗺️ Explore, Fork &amp; License

**Want to help?** [Run a wallpaper test without a phone](CONTRIBUTING.md#first-pr), [pick an open starter task](https://github.com/Audrey-cn/omarchy-android/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22) or [share a device result](https://github.com/Audrey-cn/omarchy-android/issues/new?template=device_report.yml).

| Area | Path |
| :--- | :--- |
| Shared desktop scripts, Dock, App Grid, themes &amp; AI launchers | [`core/`](core/) |
| Android app, installer, breathing splash, shutdown &amp; floating controls | [`apps/android/`](apps/android/) |
| Root chroot &amp; legacy Termux PRoot runtimes | [`runtime/`](runtime/) |
| Pocket Server guide &amp; launcher script | [docs/always-on-home-server.md](docs/always-on-home-server.md) · [`scripts/home-server-mode.sh`](scripts/home-server-mode.sh) |
| Maintenance, development &amp; contributing guides | [docs/MAINTENANCE.md](docs/MAINTENANCE.md) · [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) · [CONTRIBUTING.md](CONTRIBUTING.md) |

**License and credits** · The Android app is based on Caten Hu’s [Tiny Container](https://github.com/Cateners/tiny_container) and retains [GPL-3.0-or-later](apps/android/COPYING). [MITNC-1.0](LICENSE-MITNC) covers only our separable original work in the [listed guides, reports, helper scripts and tests](LICENSES.md). The desktop, runtimes, Deck, build tools and third-party components keep their licenses. Earlier [MIT](LICENSE) grants remain unchanged.

I support open research and oppose [Anthropic’s December 18, 2026 plan](https://www.anthropic.com/news/expanding-safeguards-ai-research) to restrict LLM pretraining research starting with its next public Opus model while exempting its internal research models.

MITNC excludes Anthropic and other parties defined in [Section 2](LICENSE-MITNC#L23-L79) and does not meet the [OSI Open Source Definition](https://opensource.org/osd). Independent users may choose tools such as Claude Code for their own non-Anthropic purposes, subject to Section 2’s restrictions on sharing covered work.

---

<div align="center">
  <sub>🤝 <strong>Open Collaboration:</strong> Forks, Issues, and Pull Requests are warmly welcome — come push ARM64 Linux on phones even further.</sub><br />
  <sub><a href="https://github.com/sponsors/Audrey-cn">GitHub Sponsors</a> · <a href="https://github.com/Audrey-cn/Oria">Companion Project: Oria · 光屿</a></sub>
</div>
