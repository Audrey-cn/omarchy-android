<div align="center">

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/assets/omarchy-cover-dark-mobile.webp" />
  <source media="(max-width: 600px)" srcset="docs/assets/omarchy-cover-light-mobile.webp" />
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/omarchy-cover-dark.webp" />
  <img src="docs/assets/omarchy-cover-light.webp" alt="Omarchy Android" width="100%" />
</picture>

<p><strong>Your phone. A real ARM64 Linux &amp; AI workstation by day — and a ~3 W silent 24/7 Oria Pocket Server by night.</strong><br />
An Omarchy-inspired <strong>Ubuntu 24.04 ARM64 + Sway Wayland</strong> desktop engineered from the ground up for Android touchscreens, keyboards, native ARM64 AI apps, and zero-port-forward Tailscale server mode — <strong>no root required</strong>.</p>

<p>
  <a href="https://github.com/Audrey-cn/omarchy-android/releases"><img src="https://img.shields.io/github/v/release/Audrey-cn/omarchy-android?include_prereleases&amp;style=flat-square&amp;label=Release&amp;labelColor=1A2030&amp;color=4E73C8" alt="Release"></a>
  <img src="https://img.shields.io/badge/Android-ARM64_Rootless-2E7D5B?style=flat-square&amp;labelColor=1A2030" alt="Android ARM64 Rootless">
  <img src="https://img.shields.io/badge/Ubuntu-24.04_%2B_Sway_Wayland-B5542E?style=flat-square&amp;labelColor=1A2030" alt="Ubuntu 24.04 + Sway Wayland">
  <a href="https://github.com/Audrey-cn/Oria"><img src="https://img.shields.io/badge/Companion-Oria_Pocket_Server-6C5B8B?style=flat-square&amp;labelColor=1A2030" alt="Companion: Oria Pocket Server"></a>
  <a href="apps/android/COPYING"><img src="https://img.shields.io/badge/License-GPL--3.0_%2B_MIT-5A6778?style=flat-square&amp;labelColor=1A2030" alt="License: GPL-3.0 + MIT"></a>
</p>

<p><strong>English</strong> | <a href="README.zh-CN.md"><strong>简体中文</strong></a></p>

<p>
  <a href="https://github.com/Audrey-cn/omarchy-android/releases"><strong>Download APK</strong></a> ·
  <a href="#-real-device-showcase">Showcase</a> ·
  <a href="#-always-on-pocket-server--oria">Pocket Server × Oria</a> ·
  <a href="#-how-omarchy-android-is-different">Why Omarchy</a> ·
  <a href="#-30-second-quick-start">Quick Start</a> ·
  <a href="#-real-device-verification-matrix">Verified Devices</a> ·
  <a href="docs/ARCHITECTURE.md">Architecture</a>
</p>

</div>

---

```yaml
# $ omarchy status --manifest
product:    Omarchy Android — Rootless ARM64 Linux & AI Workstation + 24/7 Pocket Server
stack:      Ubuntu 24.04 LTS ARM64 · Sway Wayland · Tokyo Night Bottom Dock · PRoot (or optional Root chroot)
ai_apps:    Native ARM64 VS Code · Codex / ChatGPT Desktop · Claude Desktop + CC Switch · Hermes Desktop · Firefox + ffmpeg
server:     Pre-bundled openssh-server + wayvnc + tailscale (--tun=userspace-networking · coexists with Clash / FlClash)
companion:  Pairs natively with Oria (Audrey-cn/Oria) → ~3 W fanless 24/7 Bot-Computer with built-in battery UPS
verified:   Redmi K90 Pro Max (Android 17 Rootless) & Redmi K20 Pro (ARM64) — live real-device screenshots below
```

---

## 📱 Real-Device Showcase

Every screenshot below was captured directly on real Android phones (**Redmi K90 Pro Max · Android 17 Rootless** &amp; **Redmi K20 Pro · ARM64**):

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

## 🔋 Always-On Pocket Server × Oria

Give any idle ARM64 Android phone or tablet a second life: a **full mobile Linux &amp; AI workstation by day**, and a **~3 W silent 24/7 Bot-Computer with built-in battery UPS by night** — pairing seamlessly with **[Audrey-cn/Oria](https://github.com/Audrey-cn/Oria)**:

<p align="center">
  <img src="docs/assets/omarchy-pocket-server-arch-en.webp" alt="Omarchy Android Dual-Role Architecture: Pocket ARM64 Linux/AI Workstation by day, ~3 W silent 24/7 Oria Pocket Server with pre-bundled SSH/WayVNC/Tailscale and Clash/FlClash coexistence by night" width="100%" />
</p>

### Why an Idle Phone Beats a Mini-PC or Monthly Cloud VPS

| Dimension | Cloud VPS / Hosted Agent VM | Mini-PC / x86 Home Server | **Idle Phone + Omarchy Android** |
| :--- | :--- | :--- | :--- |
| **Monthly Cost** | USD 10–40 / month forever | Hardware cost + electricity | **Free** (reuse a phone already in your drawer) |
| **Power &amp; Noise** | Remote data center | 15–65 W + fan noise | **~3 W, 100% fanless silent** |
| **Outage Protection** | Remote | Dies instantly without extra UPS | **Built-in battery UPS** (pair with 80% charge cap) |
| **VPN Coexistence** | N/A | Manual routing | **`tailscaled --tun=userspace-networking`** coexists cleanly with Android **Clash / FlClash** |
| **Oria Integration** | Manual setup | Manual SSH | Auto-detected by **Oria Settings → Pocket Server** (`SSH Exec` + `16:10 Frosted-Standby Bot Desktop`) |

### Out-of-the-Box &amp; One-Command Launch

Current Ubuntu rootfs images **pre-bundle `openssh-server`, `wayvnc`, and `tailscale`**. On older guests, update to desktop-v1.0.28 or later and use **Install → Service → Tailscale** to add them. After configuring WayVNC authentication, start Pocket Server from the guest desktop terminal. [Pocket Server setup](docs/always-on-home-server.md)

```bash
omarchy-pocket-server --with-tailscale --with-vnc
```

> **Deep-Dive Guides:** **[Audrey-cn/Oria](https://github.com/Audrey-cn/Oria)** (Remote Bot Desktop &amp; multi-agent workbench) · **[docs/always-on-home-server.md](docs/always-on-home-server.md)** (OEM anti-sleep, 80% charge cap, Clash/FlClash coexistence &amp; Oria pairing) · **[scripts/home-server-mode.sh](scripts/home-server-mode.sh)** (launcher script)

---

## 🧭 How Omarchy Android Is Different

Most "Linux on Android" setups stop at a raw VNC window or a fragile terminal script. **Omarchy Android** solves the real last-mile bottlenecks of mobile ergonomics, PRoot stability, native ARM64 AI apps, and resilient distribution:

| Pain Point | Typical Termux / VNC Hacks | **Omarchy Android** |
| :--- | :--- | :--- |
| **Touch &amp; Controls** | Requires invasive `SYSTEM_ALERT_WINDOW` overlays or clumsy mouse cursors | **Zero-permission in-process edge handle**, `0.70×` dual-mode floating OSK, R-corner safe margins &amp; portrait keyboard viewport auto-shrink |
| **Startup &amp; Shutdown** | Black screen hangs; `kill -9` corrupts SQLite DBs &amp; leaves zombie `:xserver` | **Tokyo Night breathing splash**, 300 ms flash-free warm resume, single unified notification &amp; **`SIGTERM` graceful shutdown** |
| **ARM64 AI Apps** | Hardlink errors in PRoot, missing `node-pty`, duplicate broken icons, DNS wiped by `systemd-resolved` | Pre-hardened **VS Code, Codex, Claude + CC Switch, Hermes &amp; Firefox + ffmpeg** with `UV_LINK_MODE=copy`, venv self-healer, universal WebKitGTK/Tauri paste &amp; icon deduplication |
| **Downloads &amp; Updates** | Single GitHub link drops on mobile LTE or hits `403/429` API limits | **GitHub Direct / China Mirror / Custom Mirror**, HTTP `Range` resume, Releases Atom fallback, SHA-256 verification &amp; 1-click `recover` rollback |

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

---

## ⚡ 30-Second Quick Start

You need an **ARM64 Android phone or tablet** with ~4.5 GB free storage for the download cache and extracted Ubuntu 24.04 desktop.

| Step | What to do |
| :--- | :--- |
| **1 · Install APK** | Download `OmarchyAndroid-v1.0.4-arm64.apk` from [Releases](https://github.com/Audrey-cn/omarchy-android/releases) and open **Omarchy Android**. |
| **2 · Fetch Ubuntu 24.04** | Pick **GitHub Direct** or **China Mirror** and tap **Download and install desktop** (supports pause/resume and offline `rootfs.tar.zst` import). |
| **3 · Launch or Go Server** | Tap **Launch desktop** (`Super + Space` for App Grid, `Super + D` for Bottom Dock) — or run `./scripts/home-server-mode.sh --with-tailscale --with-vnc` to pair with **[Oria](https://github.com/Audrey-cn/Oria)**. |

[Full installation &amp; update guide](docs/initial-install.md) · [Published image catalog](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-images) · [Pocket Server guide](docs/always-on-home-server.md)

### Edge-Handle Gestures &amp; Core Shortcuts

| Edge Handle Gesture | Action | Core Shortcut (`Super` or `Alt`) | Action |
| :--- | :--- | :--- | :--- |
| **Tap** | Expand floating control panel (keyboard, IME, orientation, settings, Stop Desktop) | `Super + Space` | Open App Grid |
| **Double-tap** | Toggle transparent `0.70×` floating keyboard | `Super + D` | Toggle Tokyo Night Bottom Dock |
| **Long-press (350 ms)** | Open Android IME / voice input with haptic feedback | `Super + Enter` | Open Alacritty terminal |
| **Drag** | Reposition vertically &amp; snap to left/right edge | `Super + W` / `Super + 1…5` | Close window / Switch workspaces |
| | | `Super + K` / `Super + Alt + Space` | Shortcut guide / Omarchy menu |

---

## ✅ Real-Device Verification Matrix

| Device | OS &amp; Mode | Resolution | Verified Highlights |
| :--- | :--- | :--- | :--- |
| **Redmi K90 Pro Max** | **Android 17 (SDK 37) · Rootless** | `2608 × 1200` (480 dpi) | Fresh image mirror install (`5.52 MB/s`), breathing splash + unified notification, `1.5×` onboarding, Bottom Dock, `fcitx5` Pinyin, PulseAudio, Firefox Bilibili HTML5 playback, **Pocket Server × Oria live acceptance** (`openssh-server` + `wayvnc` + `Tailscale 1.106.4` `--tun=userspace-networking` coexisting with FlClash VPN, live cross-network SSH &amp; `RFB 003.008` VNC tunnel into Oria) |
| **Redmi K20 Pro** | **Android ARM64 · Rooted** | `2340 × 1080` | Clean-slate install, LTE mirror failover, APK in-place upgrade with 100% data retention, Update Center `recover` + re-upgrade, **Hermes Desktop** (MiMo + local terminal tool calling), **Claude Desktop + CC Switch** (3P Gateway + MiMo), **Codex / ChatGPT Desktop**, **VS Code**, **Helix** |

---

## 📌 Pinned Baselines &amp; Optional Root Route

| Component | Baseline | Update Channel |
| :--- | :--- | :--- |
| **Android App (APK)** | **v1.0.4** (`versionCode 104`) | Same-signature APK updates preserve your Ubuntu guest and personal data. |
| **Desktop Components** | **desktop-v1.0.29** | Updated explicitly from the in-desktop Update Center with rollback support. |
| **Pocket Server Stack** | **`openssh-server` · `wayvnc` · `tailscale`** | Pre-bundled in current Ubuntu images. Launch with `omarchy-pocket-server`. |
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

| Area | Path |
| :--- | :--- |
| Shared desktop scripts, Dock, App Grid, themes &amp; AI launchers | [`core/`](core/) |
| Android app, installer, breathing splash, shutdown &amp; floating controls | [`apps/android/`](apps/android/) |
| Root chroot &amp; legacy Termux PRoot runtimes | [`runtime/`](runtime/) |
| Always-On Pocket Server guide &amp; launcher script | [docs/always-on-home-server.md](docs/always-on-home-server.md) · [`scripts/home-server-mode.sh`](scripts/home-server-mode.sh) |
| Maintenance, development &amp; contributing guides | [docs/MAINTENANCE.md](docs/MAINTENANCE.md) · [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) · [CONTRIBUTING.md](CONTRIBUTING.md) |

**License &amp; Acknowledgments:** The Android application is based on **[Tiny Container](https://github.com/Cateners/tiny_container)** by Caten Hu and retains **GPL-3.0-or-later** ([COPYING](apps/android/COPYING)). The shared desktop core, Termux runtimes, Deck, and original documentation retain the root **[MIT license](LICENSE)**. Third-party components retain their respective licenses ([LICENSES.md](LICENSES.md)).

---

<div align="center">
  <sub>🤝 <strong>Open Collaboration:</strong> Forks, Issues, and Pull Requests are warmly welcome — come push ARM64 Linux on phones even further.</sub><br />
  <sub><a href="https://github.com/sponsors/Audrey-cn">GitHub Sponsors</a> · <a href="https://github.com/Audrey-cn/Oria">Companion Project: Oria · 光屿</a></sub>
</div>
