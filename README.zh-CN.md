<div align="center">

<img src="docs/assets/omarchy-icon.png" alt="" width="84" height="84" />

# Omarchy Android

<p><strong>在 ARM64 安卓手机或平板上运行 Ubuntu 24.04 和 Sway 桌面，免 Root。</strong><br />
在手机上用触屏或键盘操作，也可以从 Oria 远程连接。<a href="docs/reports/device-evidence.md">早期 Redmi K90 Pro Max 真机记录</a>显示，Android 17 上曾完成跨网 SSH 连接和隧道内的 VNC 握手。</p>

<p>
  <a href="https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.8"><img src="https://img.shields.io/badge/APK-v1.0.8-4E73C8?style=flat-square&amp;labelColor=1A2030" alt="APK v1.0.8"></a>
  <img src="https://img.shields.io/badge/Android-ARM64_%E5%85%8D_Root-2E7D5B?style=flat-square&amp;labelColor=1A2030" alt="Android ARM64 免 Root">
  <img src="https://img.shields.io/badge/Ubuntu-24.04_%2B_Sway_Wayland-B5542E?style=flat-square&amp;labelColor=1A2030" alt="Ubuntu 24.04 + Sway Wayland">
  <a href="https://github.com/Audrey-cn/Oria"><img src="https://img.shields.io/badge/%E5%8D%8F%E5%90%8C%E9%A1%B9%E7%9B%AE-Oria_%E5%8F%A3%E8%A2%8B%E6%9C%8D%E5%8A%A1%E5%99%A8-6C5B8B?style=flat-square&amp;labelColor=1A2030" alt="协同项目：Oria 口袋服务器"></a>
  <a href="LICENSES.md"><img src="https://img.shields.io/badge/%E8%AE%B8%E5%8F%AF%E8%AF%81-GPL--3.0%2B_%7C_MIT_%7C_MITNC-5A6778?style=flat-square&amp;labelColor=1A2030" alt="许可证：GPL-3.0+ | MIT | MITNC"></a>
</p>

<p><a href="README.md"><strong>English</strong></a> | <strong>简体中文</strong></p>

<p>
  <a href="https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.8"><strong>下载正式 APK</strong></a> ·
  <a href="#-真机实拍展示">实机展示</a> ·
  <a href="#-口袋服务器--oria">口袋服务器 × Oria</a> ·
  <a href="#-为什么选择-omarchy-android">核心差异</a> ·
  <a href="#-快速上手">快速上手</a> ·
  <a href="#-实机验证记录">真机记录</a> ·
  <a href="docs/ARCHITECTURE.md">架构文档</a>
</p>

</div>

---

## ⚡ 快速上手

**免 Root 一体 App** · 适用于 Android 9 及以上的 ARM64 手机或平板。当前镜像在线安装约需 4.45 GB。若从手机存储导入并保留下载原件，共预留约 5.39 GB。下载时间取决于网络。

1. 到 [v1.0.8 正式发布页](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.8) 下载 `OmarchyAndroid-v1.0.8-arm64.apk`，安装并打开。App 已内置显示组件和 PRoot，无需另装 Termux。
2. 刷新[镜像目录](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-images)，确认选择 `desktop-ubuntu24-0af829eedf10`，点击**下载并安装桌面**。支持暂停续传，也可以导入匹配的 `rootfs.tar.zst`。
3. 点击**启动桌面**。看到 Sway 桌面和顶栏后，试用悬浮键盘，或按 `Super + Space` 打开应用网格。

**已有桌面**　用同签名 APK 覆盖升级，保留原容器。在 Ubuntu 的更新中心单独升级[桌面组件](docs/component-updates.md)。要升级 Ubuntu 系统包，先保存工作，再使用应用内的[备份与回滚](docs/system-recovery.md)。无需重装镜像。

[安装与更新](docs/initial-install.md#新用户首次安装) · [真机记录](docs/reports/device-evidence.md) · [已 Root 设备的 chroot 路线](docs/root-chroot.md) · [可选的远程连接](docs/always-on-home-server.md#简体中文) · [社区共测流程与兼容性矩阵](docs/device-compatibility-testing.md)

---

## 📱 真机实拍展示

下方是早期真机截图（**Redmi K90 Pro Max · Android 17 纯非 Root** 与 **Redmi K20 Pro · ARM64**）：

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

## 🔋 口袋服务器 × Oria

可以按需从 [Oria](https://github.com/Audrey-cn/Oria) 远程连接。先确认想访问哪个环境。一体 App 和外部 Termux 各有自己的文件和服务。

| 操作环境 | 启动前检查 | 远程桌面显示的内容 |
| --- | --- | --- |
| 一体 App 内的 Ubuntu 桌面 | 在 Sway 终端运行 `omarchy-pocket-server --dry-run`。找不到命令时，先检查桌面组件更新。 | WayVNC 可共享正在运行的 Sway 桌面。 |
| 另装的 Termux，已有源码 | 在 Termux 的仓库根目录运行 `bash scripts/home-server-mode.sh --dry-run`。 | TigerVNC 在 Termux 中提供独立的显示会话。 |

以上检查只显示设置，不启动服务。请先按[连接指南](docs/always-on-home-server.md#简体中文)配置认证。启动器默认使用 SSH 端口 8022，VNC 默认关闭。加 `--with-vnc` 可在回环地址启用带认证的 VNC，加 `--with-tailscale` 则使用用户态 Tailscale SSH，端口为 22。使用期间保持启动器运行，手机重启后需要手动启动。

**实机验证范围**　[早期 K90 记录](docs/reports/device-evidence.md)显示，Oria 跨网 SSH 连接成功，并通过隧道收到 `RFB 003.008` 握手。该记录早于当前镜像发布，未确认 VNC 登录和键盘输入。[插座侧约 3 W](docs/always-on-home-server.md#简体中文) 是轻载规划估算。实际功耗和整夜在线情况需要在各自设备上另测。

### 锁屏后还能重新连接吗？

**[Redmi 的一次 USB 实测](docs/reports/two-device-20261215.md#usb-ssh)** 中，Android 15 手机保持接电，熄屏 623 秒后仍能新建 SSH 连接。验收包的测试服务只监听本机，未覆盖 Wi-Fi、VPN 或 VNC。

首次连通后可以做一次[锁屏重连测试](docs/always-on-home-server.md#锁屏重连测试)。保持网络和充电状态不变，分别复测锁屏前已连通的服务。

```mermaid
flowchart TD
  A["亮屏时确认连接成功"] --> B["锁屏 10 分钟"]
  B --> C{"保持锁屏，能重新连接吗？"}
  C -->|能| D["记录仍能响应的服务"]
  C -->|不能| E["解锁后重试，记录是否需要手动重启服务"]
```

欢迎[提交设备报告](https://github.com/Audrey-cn/omarchy-android/issues/new?template=device_report.yml)，写下时长、结果和恢复步骤。请先移除地址、凭据与个人信息。

---

## 🧭 为什么选择 Omarchy Android？

| 场景 | 可以试试 |
| --- | --- |
| 小屏触控 | 贴边手柄、悬浮键盘和竖屏视口调整都在应用内完成，无需系统悬浮窗权限。 |
| 桌面会话 | 启动时可以查看进度，也可以从安卓通知栏关闭桌面。 |
| ARM64 应用 | 试用 VS Code、Codex、Claude、Hermes 或 Firefox。部分应用见[早期实拍](#-真机实拍展示)。 |
| 下载与更新 | 支持选择镜像、断点续传，桌面组件和 APK 可分别检查更新。 |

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

### 贴边手柄手势与核心快捷键

| 贴边手柄手势 | 功能 | 核心快捷键（`Super` / `Alt` 双修饰键） | 功能 |
| :--- | :--- | :--- | :--- |
| **轻点** | 展开控制面板（键盘、输入法、横竖屏、设置、关闭桌面） | `Super + Space` | 打开应用网格 |
| **双击** | 显示 / 收起 `0.70×` 透明悬浮键盘 | `Super + D` | 显示 / 收起 Tokyo Night 底部 Dock |
| **长按（350 ms）** | 轻震呼出 Android 输入法 / 语音输入 | `Super + Enter` | 打开 Alacritty 终端 |
| **拖动** | 调整垂直高度并吸附左右边缘 | `Super + W` / `Super + 1…5` | 关闭焦点窗口 / 切换工作区 |
| | | `Super + K` / `Super + Alt + Space` | 快捷键速查表 / Omarchy 主菜单 |

---

## ✅ 实机验证记录

[查看按版本整理的原件](docs/reports/device-evidence.md) · [核对初装版本与桌面组件的 52 个文件](docs/reports/initial-desktop-20261215.md)

| 设备 | 测试条件 | 观察结果 |
| --- | --- | --- |
| **Redmi Note 12 Turbo 和 25102RKBEC** | Android 15 和 17 · 独立验收包 · 桌面手动升级到 1.0.31 | [双机实测与下载记录](docs/reports/two-device-20261215.md)。前者经 USB 代理从 GitHub 完整下载，后者本地导入。升级后两台都有壁纸，均能在 Sway 里执行终端命令。Android 17 出现页面大小兼容性提示。 |
| **Redmi Note 12 Turbo** | Android 15 · HyperOS 3 · ARM64 · v1.0.5 正式 APK | 镜像 `6c8d51b24f4c` [离线导入后进入 Sway](docs/reports/device-evidence.md)，应用搜索可用。背景为黑色，未能打开可用的 Alacritty 终端。应用内下载未完成。 |
| **Redmi K90 Pro Max** | Android 17 · 免 Root · [v1.0.4 → v1.0.5](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.5) 与桌面组件 1.0.30 | 覆盖升级，测试悬浮键盘移动窗口、切换工作区和 Waybar 同步。早期的跨网连接记录独立列在上文。 |
| **Redmi K20 Pro** | [旧镜像首次安装](docs/reports/online-installer-k20-20261123.md)及[组件维护](docs/reports/update-maintenance-k20-20261124.md#L39-L43) | 早期验收包完成离线导入，完整续传通过临时代理完成。测试版 62 → 72 升级后，13 个受检文件的哈希全部一致。Root chroot 另行测试。 |

---

## 📌 当前基线版本与可选 Root 路线

| 模块 | 当前基线 | 更新策略 |
| :--- | :--- | :--- |
| **一体 App** | [v1.0.8](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.8)（`versionCode 108`） | 使用同签名 APK 覆盖升级。卸载会移除应用私有数据。 |
| **初装 Ubuntu 镜像** | [镜像目录](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-images) | 首次安装时在 App 内确认镜像 ID。刷新目录不会更新已有桌面。 |
| **桌面组件** | [desktop-v1.0.42](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-v1.0.42) | 在 Ubuntu 内检查已装版本，按需从桌面更新中心升级。 |
| **口袋服务器** | `openssh-server`、`wayvnc`、`tailscale` | [在线镜像的包清单](https://github.com/Audrey-cn/omarchy-android/releases/download/desktop-ubuntu24-0af829eedf10/packages.tsv)列出这三个工具。使用前请[检查启动器并配置认证](docs/always-on-home-server.md#简体中文)。 |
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

**第一次参与？** [不用手机，先跑壁纸测试](CONTRIBUTING.md#first-pr) · [查看入门任务](https://github.com/Audrey-cn/omarchy-android/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22) · [提交真机结果](https://github.com/Audrey-cn/omarchy-android/issues/new?template=device_report.yml)

| 想了解什么 | 入口 |
| :--- | :--- |
| 共享桌面脚本、Dock、应用网格、主题与 AI 启动器 | [`core/`](core/) |
| Android App、安装器、呼吸启动页、优雅关机与悬浮控制 | [`apps/android/`](apps/android/) |
| Root chroot 与外部 Termux PRoot 运行时 | [`runtime/`](runtime/) |
| 口袋服务器指南与启动器脚本 | [docs/always-on-home-server.md#简体中文](docs/always-on-home-server.md#简体中文) · [`scripts/home-server-mode.sh`](scripts/home-server-mode.sh) |
| 维护手册、开发指南与贡献规范 | [docs/MAINTENANCE.md](docs/MAINTENANCE.md) · [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) · [CONTRIBUTING.md](CONTRIBUTING.md) |

**许可证与致谢**　Android 应用基于 Caten Hu 的 [Tiny Container](https://github.com/Cateners/tiny_container)，沿用 [GPL-3.0-or-later](apps/android/COPYING)。[MITNC-1.0](LICENSE-MITNC) 只覆盖[清单](LICENSES.md)中可独立分离的自有原创文档、辅助脚本与测试。桌面、运行时、Deck、构建工具及第三方组件沿用各自许可，原有 [MIT](LICENSE) 授权不变。

我支持开放研究，反对 [Anthropic 于 2026 年 12 月 18 日公布的计划](https://www.anthropic.com/news/expanding-safeguards-ai-research)。该计划从下一代公开版 Opus 起限制用户借助它开展大语言模型预训练研究，内部研究模型却不受同样限制。

MITNC 不向 Anthropic 等被排除方授权，不符合 [OSI 开源定义](https://opensource.org/osd)。独立用户为自己做与 Anthropic 无关的工作时可自选工具，包括 Claude Code，仍须遵守[第 2 条](LICENSE-MITNC#L23-L79)关于向被排除方提供作品的限制。

---

<div align="center">
  <sub>🤝 <strong>欢迎共建：</strong>热烈欢迎 Fork 二次开发、提 Issue 分享真机报告与提交 PR，一起把手机上的 ARM64 Linux 做到极致 ✨</sub><br />
  <sub><a href="https://github.com/sponsors/Audrey-cn">GitHub Sponsors</a> · <a href="https://github.com/Audrey-cn/Oria">协同项目：Oria · 光屿</a></sub>
</div>
