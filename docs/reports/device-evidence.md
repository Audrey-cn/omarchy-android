# Omarchy Android · Device tests / 真机记录

[Quick start](../../README.md) · [首次安装](../initial-install.md) · [Image audit / 镜像核对](initial-desktop-20261215.md)

[Android 15 & 17 / 双机验收](two-device-20261215.md) · Full archive, terminal probes and remaining limitations / 完整下载、终端测试与未验证项

**[Follow-up tests / 后续修复复测](first-boot-repairs.md)** · The isolated development build was tested separately. The v1.0.5 observations below still apply to the original installation. / 修复验证使用独立验收环境。下方保留 v1.0.5 的原始安装结果。

## Redmi Note 12 Turbo · 2026-12-15

**Android 15 / API 35 · HyperOS 3 · ARM64 · 1080 × 2400 · [v1.0.5](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.5) (105)**

[Machine-readable results and screenshot hashes / 脱敏记录与截图摘要](evidence/note12turbo-20261215.json)

**Offline install and first desktop launch succeeded.** Sway, Waybar and the app grid appeared. The first workspace had a black background. Alacritty did not stay open, so we could not check the installed version in a terminal. The in-app download did not complete.

**离线导入成功，首次启动进入 Sway，能看到顶栏，也能打开应用网格并搜索。** 首屏背景为黑色。Alacritty 未能保持打开，未在终端内读到组件版本。这次应用内下载未完成。

| Step / 步骤 | Observed / 实际结果 |
| --- | --- |
| APK | The release app was absent for the test user. The first installation request was rejected by Android. After on-device confirmation, Android reported `com.omarchy.android`, version code `105`. The app opened its installer. <br>测试开始前，当前用户未安装该 App。首次安装请求被系统拒绝，经手机端确认后，系统显示版本码 105，应用进入初装页。 |
| Catalog / 目录 | The first screen listed `e55030353df6` (999.75 MB). After refreshing, it listed `6c8d51b24f4c` (933.71 MB). <br>首次显示的是随包镜像。刷新后出现较新的镜像，离线导入时也要选对 ID。 |
| In-app download / 应用内下载 | The UI showed 586.56 KB of 933.71 MB (source 1 of 3), then 0 B while connecting (1 of 1), then the initial prompt. The observed attempt did not complete. The cause and any retained partial data are unknown. <br>界面从 586.56 KB（来源 1/3）变为正在连接和 0 B（来源 1/1），随后回到初始选择提示。这次未完成下载，无法据此推断原因或判断已下载的部分是否保留。 |
| Local import / 离线导入 | After wireless transfer stalled, the first 733,609,984 bytes on the phone matched the archive. We completed the file over USB. The 933,708,481-byte archive matched the published SHA-256 on both devices. The local file picker led to unpacking and then “Desktop installed.” <br>无线传输中断后，已传部分校验一致。USB 补齐后，电脑和手机上的完整镜像均通过官方 SHA-256 校验。从系统文件选择器导入后看到「正在解压和配置桌面」，随后显示「桌面已安装」。 |
| First launch / 首次启动 | Completed all four onboarding steps at the default scale without granting optional permissions. Android reported PRoot, Sway and Waybar processes under the app UID. The first workspace showed a black background. <br>保留默认缩放完成四步引导，未授予可选权限。应用所属进程中可见 PRoot、Sway 和 Waybar。首次进入桌面时可见工作区、顶栏和黑色背景。 |
| Input / 输入 | Double-tapped the edge handle and chose **Apps** on the floating keyboard. Entering `alacritty` via Android input filtered the grid to one item. <br>双击贴边手柄调出悬浮键盘，点「应用」打开网格。通过 Android 输入 `alacritty`，只剩一个搜索结果。 |
| Terminal / 终端 | Neither the floating keyboard’s **Terminal** button nor the grid launched a usable window. After pressing Enter on the search result, `alacritty` appeared in the first process sample and was absent from the next 11. Sway remained in all 12. No exit code was captured. <br>从悬浮键盘和应用网格两处启动均未得到可用窗口。网格中按回车后，第一次进程采样有 `alacritty`，随后 11 次未见，12 次均有 Sway。未取得退出码，原因待查。 |

### First boot / 首次启动

<a href="evidence/note12turbo-apps-20261215.png"><img src="evidence/note12turbo-apps-20261215.png" alt="Default app grid open in Sway / 默认桌面打开应用网格" width="820"></a>

[First workspace before opening the grid / 打开网格前的黑色背景与顶栏](evidence/note12turbo-desktop-20261215.png) · [Wallpaper files in this image / 镜像中的壁纸文件](initial-desktop-20261215.md#wallpaper)

<details>
<summary>Installer before and after local import / 离线导入前后的安装页</summary>

<a href="evidence/note12turbo-installer-20261215.png"><img src="evidence/note12turbo-installer-20261215.png" alt="Catalog after refresh / 刷新后的安装页" width="260"></a> <a href="evidence/note12turbo-installed-20261215.png"><img src="evidence/note12turbo-installed-20261215.png" alt="Installed desktop and launch button / 桌面已安装和启动按钮" width="260"></a>

</details>

Screenshots show only the app area. The installer’s route selection describes the UI at capture time. The successful import used a local archive.

截图只取应用区域，避开安卓系统栏。安装页上的线路选项只表示截图时的界面状态。镜像如何送达以表中的记录为准。

### Recheck / 怎样复核

1. Follow the [first-install steps](../initial-install.md#english) on a device with an empty app environment. Leave existing guests intact. / 在尚未安装桌面的测试环境按[首次安装指南](../initial-install.md#新用户首次安装)操作。保留已有环境。
2. Compare the selected ID and the [official archive checksum](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-ubuntu24-6c8d51b24f4c). Record in-app download and local import separately. / 核对镜像 ID 和官方校验值。在线下载与离线导入分别记录。
3. If a terminal opens in Sway, try `cat /etc/os-release`, `omarchy-component-update status --json` and `command -v omarchy-pocket-server` in the Ubuntu terminal. / 若能打开终端，再分别检查系统版本、组件状态和启动器路径。这些检查不会开启远程访问。
4. If Alacritty closes, try the grid and inspect only the new lines in `/tmp/omarchy-app-grid.log` inside Ubuntu. The [app grid](https://github.com/Audrey-cn/omarchy-android/blob/6c8d51b24f4c657328692d0fad7cb21090bf23a3/core/bin/omarchy-app-grid#L264-L280) tries to save process output there. Remove private data before sharing. / 如果终端随即消失，可从应用网格重现，在 Ubuntu 内检查该日志新增的几行。先脱敏再分享。

This run did not reach a shell prompt. The [52-file comparison](initial-desktop-20261215.md#english) was run against the published archives. A separate [lock-screen test](../always-on-home-server.md#lock-screen-test) is needed for remote access. This run did not test the upgrade to desktop 1.0.30, SSH, VNC authentication or input, reconnection while locked, overnight uptime or power.

本机未进入终端提示符。[52 个文件的比对](initial-desktop-20261215.md)使用公开发布物。本轮没有测试桌面组件升级至 1.0.30、SSH、VNC 登录和远程输入、[锁屏重连](../always-on-home-server.md#锁屏重连测试)、整夜在线或插座功耗。

## Device evidence by build · 按版本查真机记录

Separate reports cover the K90 upgrade and remote connection. The K20 receipts document earlier installation tests. Each row links to the original evidence.

K90 的升级与远程连接分属不同轮次，K20 的收据记录了更早的安装测试。每行仅说明对应原件能核实的范围。

| Device & path / 设备与路径 | Recorded result / 记录结果 | Source / 原件 |
| --- | --- | --- |
| Redmi K90 Pro Max · Android 17 · rootless / 免 Root | The v1.0.3 → v1.0.4 upgrade retained the Ubuntu guest and wallpaper. With desktop 1.0.30, v1.0.4 → v1.0.5 covered keyboard workspace switching and Waybar updates. <br>前一次升级保留了 Ubuntu 环境与壁纸。后一次配合桌面 1.0.30，验证了键盘切换工作区与 Waybar 同步。 | Release notes / 发布说明 [v1.0.4](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.4) · [v1.0.5](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.5) |
| K90 Pro Max · Oria | Cross-network SSH and an `RFB 003.008` greeting through the tunnel were reported before the built-in launcher shipped. The entry gives no APK or image ID. <br>跨网 SSH 和隧道内的 VNC 握手记录早于内置启动器发布，未注明 APK 版本或镜像 ID。 | [Archived README / 当时的首页](https://github.com/Audrey-cn/omarchy-android/blob/46cfcd9e27179efe68b1e10285928a86a5a927f8/README.md#L172) · [Launcher release / 启动器发布](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-v1.0.28) |
| Redmi K20 Pro · isolated acceptance app / 独立验收包 | The offline import of `desktop-ubuntu24-e55030353df6` reached the desktop. The direct download resumed only partway. A separate test through a temporary proxy resumed at 599,611,696 bytes, downloaded the full 999,745,976-byte image and completed installation. <br>旧镜像离线导入后进入桌面。直连只测了部分续传。完整下载和安装使用临时测试代理。 | [Test conditions / 条件](https://github.com/Audrey-cn/omarchy-android/blob/82c06338ee4b1f561996c5733885ebf9c4477922/docs/reports/online-installer-k20-20261123.md#L24-L38) · [Offline / 离线](https://github.com/Audrey-cn/omarchy-android/blob/82c06338ee4b1f561996c5733885ebf9c4477922/docs/reports/evidence/k20-online-offline-install-20261123.json#L2-L15) · [Direct / 直连](https://github.com/Audrey-cn/omarchy-android/blob/82c06338ee4b1f561996c5733885ebf9c4477922/docs/reports/evidence/k20-online-direct-resume-20261123.json#L2-L11) · [Full / 完整](https://github.com/Audrey-cn/omarchy-android/blob/82c06338ee4b1f561996c5733885ebf9c4477922/docs/reports/evidence/k20-online-full-image-20261123.json#L2-L13) |
| K20 Pro · APK PRoot | Across version codes 62 → 72, all 13 tracked file hashes matched after startup. On build 72, eight browser checks passed despite one failed tool call. <br>版本码 62 → 72 覆盖升级后，启动时复核的 13 个文件哈希一致。版本码 72 的浏览器任务有一次工具调用失败，最终 8 项验收通过。 | [Upgrade / 保留记录](https://github.com/Audrey-cn/omarchy-android/blob/82c06338ee4b1f561996c5733885ebf9c4477922/docs/reports/evidence/k20-online-app-preservation-20261123.json#L2-L22) · [Tool calls & checks / 调用与验收](https://github.com/Audrey-cn/omarchy-android/blob/82c06338ee4b1f561996c5733885ebf9c4477922/docs/reports/evidence/k20-online-agent72-20261123.json#L9-L46) |
| K20 Pro · root chroot | Chromium 128 accepted Android Pinyin input on desktop 1.0.2. The 1.0.3 launcher loaded GTK4 and Fcitx. <br>桌面 1.0.2 实测 Chromium 128 接收安卓拼音输入。1.0.3 的默认启动器加载了 GTK4 和 Fcitx。 | [Test report / 测试记录](https://github.com/Audrey-cn/omarchy-android/blob/82c06338ee4b1f561996c5733885ebf9c4477922/docs/reports/update-maintenance-k20-20261124.md#L63-L65) · [Input / 输入](https://github.com/Audrey-cn/omarchy-android/blob/82c06338ee4b1f561996c5733885ebf9c4477922/docs/reports/evidence/k20-update-root-20261124.json#L2-L14) · [Launcher / 启动器](https://github.com/Audrey-cn/omarchy-android/blob/82c06338ee4b1f561996c5733885ebf9c4477922/docs/reports/evidence/k20-update-root-20261124.json#L51-L61) |
