<div align="center">

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/assets/omarchy-cover-dark-mobile.webp" />
  <source media="(max-width: 600px)" srcset="docs/assets/omarchy-cover-light-mobile.webp" />
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/omarchy-cover-dark.webp" />
  <img src="docs/assets/omarchy-cover-light.webp" alt="Omarchy Android" width="100%" />
</picture>

<p><strong>把你的手机，变成白天顺手的 ARM64 Linux &amp; AI 随身工作站，夜间 ~3 W 静音 24/7 的 Oria 口袋服务器。</strong><br />
专为 Android 触控屏、外接键盘、原生 ARM64 AI 桌面生态与 Tailscale 零公网暴露组网打磨的 <strong>Ubuntu 24.04 ARM64 + Sway Wayland</strong> 桌面——<strong>开箱免 Root</strong>。</p>

<p>
  <a href="https://github.com/Audrey-cn/omarchy-android/releases"><img src="https://img.shields.io/github/v/release/Audrey-cn/omarchy-android?include_prereleases&amp;style=flat-square&amp;label=%E7%89%88%E6%9C%AC&amp;labelColor=1A2030&amp;color=4E73C8" alt="发行版本"></a>
  <img src="https://img.shields.io/badge/Android-ARM64_%E5%85%8D_Root-2E7D5B?style=flat-square&amp;labelColor=1A2030" alt="Android ARM64 免 Root">
  <img src="https://img.shields.io/badge/Ubuntu-24.04_%2B_Sway_Wayland-B5542E?style=flat-square&amp;labelColor=1A2030" alt="Ubuntu 24.04 + Sway Wayland">
  <a href="https://github.com/Audrey-cn/Oria"><img src="https://img.shields.io/badge/%E5%8D%8F%E5%90%8C%E9%A1%B9%E7%9B%AE-Oria_%E5%8F%A3%E8%A2%8B%E6%9C%8D%E5%8A%A1%E5%99%A8-6C5B8B?style=flat-square&amp;labelColor=1A2030" alt="协同项目：Oria 口袋服务器"></a>
  <a href="apps/android/COPYING"><img src="https://img.shields.io/badge/%E8%AE%B8%E5%8F%AF%E8%AF%81-GPL--3.0_%2B_MIT-5A6778?style=flat-square&amp;labelColor=1A2030" alt="许可证：GPL-3.0 + MIT"></a>
</p>

<p><a href="README.md"><strong>English</strong></a> | <strong>简体中文</strong></p>

<p>
  <a href="https://github.com/Audrey-cn/omarchy-android/releases"><strong>下载最新 APK</strong></a> ·
  <a href="#-真机实拍展示">实机展示</a> ·
  <a href="#-常驻口袋服务器--oria">口袋服务器 × Oria</a> ·
  <a href="#-为什么选择-omarchy-android">核心差异</a> ·
  <a href="#-30-秒快速上手">快速上手</a> ·
  <a href="#-双机型实机验证矩阵">验证矩阵</a> ·
  <a href="docs/ARCHITECTURE.md">架构文档</a>
</p>

</div>

---

```yaml
# $ omarchy status --manifest
product:    Omarchy Android — 免 Root ARM64 Linux & AI 随身工作站 + 24/7 口袋服务器
stack:      Ubuntu 24.04 LTS ARM64 · Sway Wayland · Tokyo Night 底部 Dock · PRoot（及可选 Root chroot）
ai_apps:    原生 ARM64 VS Code · Codex / ChatGPT Desktop · Claude Desktop + CC Switch · Hermes Desktop · Firefox + ffmpeg
server:     开箱预装 openssh-server + wayvnc + tailscale（--tun=userspace-networking · 与安卓 Clash / FlClash 共存）
companion:  原生协同 Oria（Audrey-cn/Oria）→ 约 3 W 零风扇 24/7 Bot 专属电脑，自带手机电池天然 UPS
verified:   Redmi K90 Pro Max（Android 17 纯非 Root）& Redmi K20 Pro（ARM64）— 以下均为真机实拍
```

---

## 📱 真机实拍展示

以下全部截图均为真机实拍（**Redmi K90 Pro Max · Android 17 纯非 Root** 与 **Redmi K20 Pro · ARM64**）：

| Tokyo Night 极客呼吸启动页与作者署名 | 4 步交互式高分屏实时缩放引导 |
| :---: | :---: |
| ![Tokyo Night 呼吸启动页与圆形 GitHub 头像署名](docs/assets/showcase-geek-splash.png) | ![带引导箭头与 1.5x 实时缩放的 4 步首次引导](docs/assets/showcase-onboarding-4step.png) |
| **底部实体 Dock (`Super + D`) 与实时进度条更新** | **Hermes Desktop + 本地终端 Tool Calling** |
| ![Tokyo Night Nerd Font 底部 Dock 与更新中心终端进度条](docs/assets/showcase-bottom-dock.png) | ![Hermes Desktop 接入大模型完成中文对话与本地终端工具调用](docs/assets/showcase-ai-hermes.png) |
| **微软官方 ARM64 VS Code（Wayland 原生）** | **OpenAI 原生 ARM64 Codex / ChatGPT Desktop** |
| ![VS Code ARM64 在 Sway Wayland 上原生渲染](docs/assets/showcase-vscode.png) | ![Codex / ChatGPT Desktop ARM64 在 Sway Wayland 上原生渲染](docs/assets/showcase-codex-desktop.png) |
| **Firefox + `ffmpeg` B 站 HTML5 视频与弹幕** | **0.70× 透明悬浮键盘与贴边手柄** |
| ![Android 17 纯非 Root 下 Firefox 流畅播放 B 站视频与弹幕](docs/assets/showcase-firefox-bilibili.png) | ![Linux 桌面上的 0.70x 透明悬浮键盘](docs/assets/showcase-floating-keyboard.png) |

---

## 🔋 常驻口袋服务器 × Oria

让抽屉里闲置的 ARM64 安卓手机或平板榨出最大价值：**白天是掌上完整 Linux &amp; AI 工作站，夜间是约 3 W 静音、自带电池 UPS 的 24/7 个人服务器**——与 **[Audrey-cn/Oria](https://github.com/Audrey-cn/Oria)** 原生协同：

<p align="center">
  <img src="docs/assets/omarchy-pocket-server-arch-zh.webp" alt="Omarchy Android 双角色架构图：白天随身 ARM64 Linux/AI 工作站，夜间约 3 W 静音 24/7 Oria 口袋服务器（预装 SSH/WayVNC/Tailscale，与 Clash/FlClash 共存）" width="100%" />
</p>

### 为什么旧手机比迷你主机或按月租云 VPS 更香？

| 维度 | 云端 VPS / 租用 Agent 沙箱 | 迷你主机 / x86 家用服务器 | **闲置安卓手机/平板 + Omarchy Android** |
| :--- | :--- | :--- | :--- |
| **持续成本** | 每月固定续费 | 购机成本 + 电费 | **0 元硬件新增**（直接盘活手边闲置设备） |
| **功耗与噪音** | 远端机房 | 15–65 W + 风扇噪音 | **约 3 W，100% 零风扇静音** |
| **断电保护** | 远端 | 停电即断，需另配 UPS | **手机内置电池天然 UPS**（配合 80% 充电上限护电池） |
| **梯子 / VPN 共存** | 不适用 | 需手动折腾路由 | **`tailscaled --tun=userspace-networking`** 与安卓 **Clash / FlClash** 100% 共存 |
| **Oria 原生联动** | 手动配置 | 手动配 SSH | **Oria 设置 → 口袋服务器** 自动发现节点，单主机统一管理 **SSH 执行 + 16:10 磨砂待机远程桌面** |

### 开箱即用与一条命令启动

新版 Ubuntu 根文件系统镜像已**默认预装 `openssh-server`、`wayvnc` 与 `tailscale`**。旧版 guest 可升级至 desktop-v1.0.28 或更高版本，再通过**安装 → 服务 → Tailscale**补装。配置 WayVNC 认证后，在 guest 的桌面终端启动口袋服务器。[口袋服务器配置](docs/always-on-home-server.md#简体中文)

```bash
omarchy-pocket-server --with-tailscale --with-vnc
```

> **完整实战入口：** **[Audrey-cn/Oria](https://github.com/Audrey-cn/Oria)**（远程 Bot 桌面与多智能体工作台）· **[docs/always-on-home-server.md#简体中文](docs/always-on-home-server.md#简体中文)**（各厂商防杀后台、80% 充电上限、Clash/FlClash 共存与 Oria 配对全教程）· **[scripts/home-server-mode.sh](scripts/home-server-mode.sh)**（启动器脚本源码）

---

## 🧭 为什么选择 Omarchy Android？

市面上大多数“手机跑 Linux”只停留在“勉强连上 VNC”或脆弱的终端脚本。**Omarchy Android** 实打实啃掉了移动端交互、PRoot 疑难杂症、原生 ARM64 AI 桌面生态与国内/全球容灾分发的全部“最后一公里”：

| 常见痛点 | 传统 Termux / VNC 拼凑方案 | **Omarchy Android** |
| :--- | :--- | :--- |
| **小屏触控与输入** | 动辄索要悬浮窗权限，鼠标难点、软键盘挡命令行 | **零悬浮窗权限贴边呼吸手柄**、`0.70×` 双模式悬浮软键盘、R 角安全留白、竖屏软键盘自动收缩视口 |
| **启动与后台关机** | 黑屏发呆；强杀进程易损毁 SQLite 数据库并残留僵尸 `:xserver` | **Tokyo Night 呼吸启动页**、300 ms 热恢复零闪烁、单张通知栏卡片 + **`SIGTERM` 优雅落盘关机** |
| **ARM64 AI 应用适配** | PRoot 硬链接报错、缺 `node-pty`、图标重复错乱、`systemd-resolved` 破坏 DNS | 全栈跑通 **VS Code、Codex、Claude + CC Switch、Hermes 与 Firefox + ffmpeg**，内置 `UV_LINK_MODE=copy`、venv 自愈、WebKitGTK/Tauri 通用粘贴与图标严格去重 |
| **镜像下载与升级** | 单一 GitHub 源在移动弱网断流或遭遇 API `403/429` 限流 | **GitHub 直连 / 国内加速 / 自定义镜像**、同源 HTTP `Range` 续传、Atom 降级、SHA-256 兜底与一键 `recover` 回滚 |

### 深入工程细节（按需展开）

<details>
<summary><strong>1. 为手机触控与小屏重构的桌面增强层</strong></summary>

- **零悬浮窗权限贴边手柄 + 重构双模式悬浮键盘：** 进程内原生挂载，无需申请 `SYSTEM_ALERT_WINDOW`。轻点展开控制抽屉，双击呼出紧凑栏 + 分层符号页悬浮键盘（退格/方向键长按连发、极细透明度滑块与底栏拖条），长按轻震直连 Android 输入法/语音输入，拖动自由吸附左右边缘。
- **WebKitGTK / Tauri 通用粘贴与智能聚焦：** 通过 `/proc/<pid>/maps` 自动识别任意 WebKitGTK/Tauri 窗口（含 CC Switch）启用直打粘贴，组件更新后自动重启 `deck-bridge`。
- **Tokyo Night 底部 Dock (`Super + D`)、4 步引导与 R 角安全留白：** 圆角实体 GTK Layer-Shell 栏配 JetBrainsMono Nerd Font 图标；4 步曲线引导覆盖 `1.5×` 实时缩放；支持圆角留白防止 Waybar 被大 R 角裁切；横竖屏硬锁 + 竖屏软键盘视口自动避让。

</details>

<details>
<summary><strong>2. 零黑屏启动、后台驻留与保护数据的优雅关机</strong></summary>

- **极客风呼吸启动页 + 300ms 热恢复防闪烁：** 冷启动分阶段展示真实进度（`Linux 容器` → `图形显示服务` → `Sway 桌面与状态栏`）与离线圆形作者署名；热切回前台采用 300ms 延迟阈值，秒回零闪烁。
- **唯一通知栏卡片 + `SIGTERM` 优雅关机：** 屏蔽底层 `Termux:X11` 冗余通知，仅留唯一一张「Omarchy 桌面」卡片内置「停止桌面」按钮；关闭前先发 `SIGTERM` 让容器内进程与 SQLite 数据库（CC Switch / Hermes 等）安全落盘，再清理 `:xserver` 释放电量与内存。

</details>

<details>
<summary><strong>3. 全栈原生 ARM64 AI 与开发工作站（真机实测）</strong></summary>

- **Hermes Desktop + 本地 Agent：** SHA-256 校验官方 ARM64 包、首次引导防超时补丁、Ubuntu 24.04 本机重编 `node-pty`、全局 `UV_LINK_MODE=copy` 与启动前毫秒级 venv 自愈脚本 `omarchy-ensure-hermes-venv`。
- **Claude Desktop + CC Switch：** 直连 Anthropic 官方 ARM64 APT 源并使用 `--no-install-recommends`（杜绝 1.5 GB 冗余包与 `systemd-resolved` 破坏 DNS），自动识别 3P 网关配置（`--user-data-dir=/root/.config/Claude-3p`）。
- **Codex / ChatGPT Desktop、VS Code、Helix 与 Firefox + `ffmpeg`：** 完整支持 Wayland IME、`MOZ_SHM_NO_SEALS=1` B 站 HTML5 视频与弹幕、PulseAudio 音频桥接、`fcitx5` 拼音输入法、`Exec=/TryExec=` 严格应用图标去重，以及真实 HTTPS 握手验证的本地代理自动探测（`18888 / 7890 / 7897 / 10809 / 10808`）。

</details>

<details>
<summary><strong>4. 全球与国内双线路容灾分发体系</strong></summary>

- APK 引导页与桌面双路径更新中心（**Omarchy 桌面组件 + Linux APT**）均支持一键切换 **GitHub 直连 / 国内加速 / 自定义镜像**。
- 移动弱网断流先同源 HTTP `Range` 重试 2 次保进度；GitHub API `403`/`429` 限流自动降级 Atom 订阅与网页重定向；SHA-256 异常自动回退官方源；支持终端实时进度条与 `omarchy-component-update recover` 无损回滚。

</details>

---

## ⚡ 30 秒快速上手

准备一台 **ARM64 Android 手机或平板**，预留约 4.5 GB 可用空间用于下载缓存与解压后的 Ubuntu 24.04 桌面。

| 步骤 | 操作 |
| :--- | :--- |
| **1 · 安装 APK** | 从 [Releases](https://github.com/Audrey-cn/omarchy-android/releases) 下载 `OmarchyAndroid-v1.0.5-arm64.apk` 并打开 **Omarchy Android**。 |
| **2 · 拉取 Ubuntu 24.04** | 按网络选择 **GitHub 直连** 或 **国内加速**，点击**下载并安装桌面**（支持断点续传与本地 `rootfs.tar.zst` 离线导入）。 |
| **3 · 进桌面或开服务器** | 点**启动桌面**（`Super + Space` 应用网格，`Super + D` 底部 Dock）——或执行 `./scripts/home-server-mode.sh --with-tailscale --with-vnc` 无缝接入 **[Oria](https://github.com/Audrey-cn/Oria)**。 |

[完整安装与更新指南](docs/initial-install.md) · [公开镜像目录](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-images) · [口袋服务器配置全指南](docs/always-on-home-server.md#简体中文)

### 贴边手柄手势与核心快捷键

| 贴边手柄手势 | 功能 | 核心快捷键（`Super` / `Alt` 双修饰键） | 功能 |
| :--- | :--- | :--- | :--- |
| **轻点** | 展开控制面板（键盘、输入法、横竖屏、设置、关闭桌面） | `Super + Space` | 打开应用网格 |
| **双击** | 显示 / 收起 `0.70×` 透明悬浮键盘 | `Super + D` | 显示 / 收起 Tokyo Night 底部 Dock |
| **长按（350 ms）** | 轻震呼出 Android 输入法 / 语音输入 | `Super + Enter` | 打开 Alacritty 终端 |
| **拖动** | 调整垂直高度并吸附左右边缘 | `Super + W` / `Super + 1…5` | 关闭焦点窗口 / 切换工作区 |
| | | `Super + K` / `Super + Alt + Space` | 快捷键速查表 / Omarchy 主菜单 |

---

## ✅ 双机型实机验证矩阵

| 测试机型 | 系统与权限 | 分辨率 | 已闭环实测项 |
| :--- | :--- | :--- | :--- |
| **Redmi K90 Pro Max** | **Android 17 (SDK 37) · 纯非 Root** | `2608 × 1200` (480 dpi) | 最新镜像国内加速（峰值 `5.52 MB/s`）、呼吸启动页 + 单通知栏卡片、`1.5×` 引导、底部 Dock、`fcitx5` 拼音、PulseAudio、Firefox B 站 HTML5 视频与弹幕、**口袋服务器 × Oria 实机闭环**（`openssh-server` + `wayvnc` + `Tailscale 1.106.4` `--tun=userspace-networking` 与 FlClash VPN 完美共存，跨网 SSH 与 `RFB 003.008` VNC 隧道直连 Oria 远程桌面） |
| **Redmi K20 Pro** | **Android ARM64 · 已 Root** | `2340 × 1080` | 干净首装、LTE 多源容灾切换、APK 覆盖升级 100% 保留数据、更新中心 `recover` 回滚与重升、**Hermes Desktop**（MiMo + 本地终端 Tool Calling）、**Claude Desktop + CC Switch**（3P 网关 + MiMo）、**Codex / ChatGPT Desktop**、**VS Code**、**Helix** |

---

## 📌 当前基线版本与可选 Root 路线

| 模块 | 当前基线 | 更新策略 |
| :--- | :--- | :--- |
| **Android App (APK)** | **v1.0.5** (`versionCode 105`) | 同签名 APK 覆盖升级完整保留既有 Ubuntu 与个人数据。 |
| **桌面组件增量包** | **desktop-v1.0.30** | 在桌面更新中心显式一键更新，支持随时回滚上一版。 |
| **口袋服务器套件** | **`openssh-server` · `wayvnc` · `tailscale`** | 新版镜像默认预装，在 guest 中用 `omarchy-pocket-server` 启动。 |
| **Chromium / Playwright** | **128.0.6613.18** | 固定兼容基线；日常网页与视频默认预装 Mozilla Firefox DEB + `ffmpeg`。 |
| **Hermes Desktop** | **2026.9.7-7** | 审核定版上游 ARM64 包，自动配套引导、PTY 与 venv 自愈。 |
| **Ubuntu 系统底座** | **24.04 LTS ARM64** | 直接在容器内通过标准 `apt` 维护系统软件包。 |

<details>
<summary>已 Root 设备可选 Root chroot 安装路线（外部 Termux:X11 + 硬件直通输入）</summary>

完整说明见 [docs/root-chroot.md](docs/root-chroot.md)：

```bash
git clone https://github.com/Audrey-cn/omarchy-android.git
cd omarchy-android
./install.sh --mode chroot --inspect
./install.sh --mode chroot
```

</details>

---

## 🗺️ 目录导航与许可证

| 想了解什么 | 入口 |
| :--- | :--- |
| 共享桌面脚本、Dock、应用网格、主题与 AI 启动器 | [`core/`](core/) |
| Android App、安装器、呼吸启动页、优雅关机与悬浮控制 | [`apps/android/`](apps/android/) |
| Root chroot 与外部 Termux PRoot 运行时 | [`runtime/`](runtime/) |
| 常驻口袋服务器全指南与启动器脚本 | [docs/always-on-home-server.md#简体中文](docs/always-on-home-server.md#简体中文) · [`scripts/home-server-mode.sh`](scripts/home-server-mode.sh) |
| 维护手册、开发指南与贡献规范 | [docs/MAINTENANCE.md](docs/MAINTENANCE.md) · [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) · [CONTRIBUTING.md](CONTRIBUTING.md) |

**许可证与致谢：** Android 应用基于 Caten Hu 的 **[Tiny Container](https://github.com/Cateners/tiny_container)**，沿用 **GPL-3.0-or-later**（[COPYING](apps/android/COPYING)）。共享桌面核心、Termux 运行时、Deck 与本仓原创文档沿用根目录 **[MIT 许可证](LICENSE)**。第三方组件保留各自许可证（[LICENSES.md](LICENSES.md)）。

---

<div align="center">
  <sub>🤝 <strong>欢迎共建：</strong>热烈欢迎 Fork 二次开发、提 Issue 分享真机报告与提交 PR，一起把手机上的 ARM64 Linux 做到极致 ✨</sub><br />
  <sub><a href="https://github.com/sponsors/Audrey-cn">GitHub Sponsors</a> · <a href="https://github.com/Audrey-cn/Oria">协同项目：Oria · 光屿</a></sub>
</div>
