# 首次安装与更新

[简体中文](#新用户首次安装) · [English](#english)

**第一次安装**请使用 v1.0.8 一体 App 和下方的 Ubuntu 24.04 ARM64 镜像。APK 提供 Android 界面、内嵌 X11 和 PRoot，桌面与浏览器随初装镜像下载。无需 Root，也无需安装 Termux 或 Termux:X11。

**手机上已有桌面**请直接看[已有用户升级](#已有用户升级)。新镜像供首次安装，已有容器会继续使用原来的软件和文件。独立安装请看 [Termux](termux-proot.md) 或 [Root chroot](#root-chroot-首次安装)。

## 当前版本

| 下载项 | 适用范围 |
| --- | --- |
| [OmarchyAndroid-v1.0.8-arm64.apk](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.8) | ARM64，Android 9 或更高，`versionCode 108`。可用发布页提供的 SHA-256 核对 APK。 |
| [desktop-ubuntu24-0af829eedf10](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-ubuntu24-0af829eedf10) | Ubuntu 24.04 Noble，`arm64-v8a`，含桌面组件 1.0.42。可通过[在线镜像目录](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-images)选择或导入匹配的 `rootfs.tar.zst`。 |
| [desktop-v1.0.42](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-v1.0.42) | 已有 Ubuntu 桌面可单独更新组件。APK 版本、镜像 ID 和桌面组件版本各自独立。 |

各项以对应发布页的实际附件为准。[历史验收](#历史验收)记录了当时使用的包与镜像，不能据此推断本版正式附件已经完成真机验收。

## 新用户首次安装

1. 安装上表中的 ARM64 APK，打开「安装 Omarchy 桌面」。
2. 点「刷新可用镜像列表」，在「桌面镜像版本」中核对 `0af829eedf10`。首次显示的可能是缓存或随包目录。已有下载任务会继续使用原镜像。若没有兼容项，请检查设备架构、APK 版本和网络。
3. 为初装预留约 **4.45 GB**，点「下载并安装桌面」。这个估算包括 937,166,334 字节的下载缓存、2,974,191,614 字节的解压内容和 512 MiB 的安装余量。后续安装软件、保存文件和完整备份还需要额外空间。
4. 需要中断时点「暂停下载」。重新打开应用后，如出现「继续下载并安装」，可尝试续传。「取消下载」会清理本次下载缓存。续传要求来源、资源标识和服务器返回的校验标记匹配，切换线路可能从头下载。安装前会核对完整长度和 SHA-256，先在暂存目录解压，已有桌面会阻止初装覆盖。
5. 点「启动桌面」。若引导等待超时，可重试或跳过。打开终端，执行 `cat /etc/os-release` 查看 Ubuntu 版本，再运行 `omarchy-component-update status --json`。本版镜像首次安装的 `installed_version` 应为 `1.0.42`。旧镜像若缺少该命令，请看[旧镜像接入步骤](component-updates.md#旧镜像首次接入)。

如需试用口袋服务器，先运行 `command -v omarchy-pocket-server`。若找不到命令，在「更新与维护」中检查桌面组件，再看[连接指南](always-on-home-server.md#简体中文)。远程服务需要另行配置和主动启动。

## 离线导入

1. 在联网设备上从 [desktop-ubuntu24-0af829eedf10](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-ubuntu24-0af829eedf10) 下载 `rootfs.tar.zst` 并复制到手机。若原件也放在安装所用的内部存储中，原件、应用导入缓存、解压内容和 512 MiB 余量合计约需 **5.39 GB**。原件已经在手机上时，另需约 **4.45 GB** 空闲空间。
2. 安装页选中同一镜像 ID，展开「离线导入与镜像源」，点「从本地 .tar.zst 镜像导入」。应用按目录核验文件大小和 SHA-256。不同镜像的压缩包可能同名，不能混用。个人环境备份请通过[系统恢复](system-recovery.md)处理。
3. 离线时必须已有匹配的缓存条目或[随包目录](../apps/android/app/src/main/assets/initial-images.json)。目录仅含元数据。若只看到较早的版本，请先联网刷新或使用所选版本的匹配文件。导入失败后可重选文件或返回在线下载。

## 已有用户升级

| 内容 | 更新方式 |
| --- | --- |
| Android App、内嵌 X11 和 PRoot | 保存工作，将重要文件另存到应用外。用同签名 v1.0.8 APK 覆盖安装并重新进入桌面。卸载或清除应用数据会移除私有桌面、应用内备份和文件。 |
| 桌面组件 | 在「更新与维护」中单独检查并安装 1.0.42。程序与参考默认配置由组件管理，活动配置保留在原容器中。旧镜像首次接入、文件冲突和组件恢复见[组件更新说明](component-updates.md)。 |
| Ubuntu 软件包 | 在 Android 应用「系统备份与回滚」中选择「备份并升级系统」。确认后停机并自动备份，使用原有 APT 软件源升级软件包。升级失败时按提示恢复。 |
| 图形、Chromium、Playwright 和 Node | 通过[独立运行时组件](runtime-components.md)按组检查、安装和恢复。第三方应用按[各自来源](third-party-updates.md)维护。 |

应用内只保留最近一份完整 Ubuntu 备份，新备份会替换旧备份。请预留足够空间并单独保存重要文件。恢复系统会将 Linux 内的个人文件也还原到备份时间点，手机共享存储、APK 和 Android 偏好设置在范围之外。桌面组件恢复只处理桌面程序和启动器。直接在终端运行 APT 不会触发应用内的自动备份。详见[系统备份与回滚](system-recovery.md)。

## Root chroot 首次安装

在已 Root 的 ARM64 Android 手机上，从完整的可信仓库工作副本运行 `./install.sh --mode chroot --inspect` 查看镜像摘要和目标状态。准备 BusyBox（默认使用 Magisk 的 `/data/adb/magisk/busybox`，也可设置 `OMARCHY_BUSYBOX`）、`zstd` 及支持私有挂载命名空间的内核。桌面显示还需外部 Termux:X11。

- `./install.sh --mode chroot --dry-run` 检查设备能力和空间。
- `./install.sh --mode chroot` 下载并核验[安装器](../runtime/chroot/install-clean.sh)固定的 `desktop-ubuntu24-e55030353df6`。已取得匹配镜像时可加 `--image /path/to/rootfs.tar.zst` 离线导入。
- 安装器仅接收空闲的 `/data/omarchy-chroot` 目标。已有 Ubuntu 环境可继续使用原路径。导入完成后以安装目录中的 `start-omarchy.sh` 启动，默认连接 Termux:X11 的 `:0`，可显式选用另一空闲显示编号。启动命令与并行会话示例见 [Root 冷安装与桌面启动](root-chroot.md)。

## 24.04 候选镜像的构建

桌面组件读取 `scripts/desktop-release.json`。图形与浏览器各自保留运行时包的版本。全新构建通过工作流完成，默认只生成候选。复用运行结果时要求组件与镜像提交一致。已有干净发布镜像可在一次性 Ubuntu 24.04 ARM64 构建机中按下列步骤刷新。输入受固定 SHA-256 限制，仅接受指定的初装归档。

```bash
set -e
sha=$(git rev-parse HEAD)
version=$(jq -er .version scripts/desktop-release.json)
python3 scripts/build-desktop-component.py --output ../desktop
python3 scripts/verify-component-release.py ../desktop --source-sha "$sha" \
  --version "$version" --component desktop --write-evidence
sudo bash scripts/refresh-noble-image.sh ../old-rootfs.tar.zst ../desktop ../new-image
```

构建机使用真实 APT 索引。检查输出的 `source.json`、`apt-indexes.tsv`、`apt-remaining.txt`、`packages.tsv`、`package-sources.tsv` 和 `SHA256SUMS`。分阶段更新、软件源和日期可能改变同一提交的构建结果。镜像 ID 按提交生成，已使用的 ID 不能替换字节。刷新镜像与从零构建的结果需要分别核验，只选定一份作为该 ID 的交付物。生成的目录含预期地址，发布前请勿接入线上目录。

## 发布规则

初装镜像使用干净的构建环境，附带精确大小、SHA-256、镜像组装提交、组件构建提交和许可信息。请勿使用手机个人系统快照。版本化镜像使用独立的 `desktop-ubuntu24-<sha12>` Release。确认版本化附件可下载且摘要一致后，再更新 `desktop-images` 下的 `catalog.json`。随包目录用于离线回退。

APK、桌面组件与初装镜像独立发布。只有正式 APK 使用 Latest 入口。工作流构建产物与公开发布附件的可用性分别核对。

## 历史验收

[真机记录与配图](reports/device-evidence.md)涵盖不同轮次，以下信息仅用于追溯旧版本。

- 2026-12-15 核对的 [v1.0.5](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.5) APK 版本代码为 105，大小为 29,088,852 字节，SHA-256 为 `6fba01ed8c8eeb6991fbb01b5d30f3ffc76db9d0aec9afd69013d9404c29466c`。Redmi K90 Pro Max（Android 17，免 Root）完成 v1.0.4 覆盖升级和桌面 1.0.30 的键盘工作区切换，该轮只覆盖升级。
- Redmi Note 12 Turbo（Android 15）在[本地导入旧镜像](reports/device-evidence.md) `6c8d51b24f4c` 后进入 Sway，曾遇到黑色背景和 Alacritty 无法保持打开。双击边缘手柄后点「应用」可以搜索。若重现，请记录机型、版本和启动方式，保留应用数据。
- 旧镜像 [`6c8d51b24f4c`](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-ubuntu24-6c8d51b24f4c) 初装组件显示为 1.0.0，与独立 1.0.28 来自同一提交，[52 个清单文件一致](reports/initial-desktop-20261215.md)。无需为此重新安装。v1.0.5 随包回退项是 `e55030353df6`，[后续开发版](reports/first-boot-repairs.md)加入了 `6c8d51b24f4c`。
- [Android 15 和 17 测试](reports/two-device-20261215.md)中，Android 15 验收包切换线路后需重新下载，完整在线安装使用了 USB 代理。连接时显示 0 B 不足以判断缓存是否仍在。
- [v1.0.79-test](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.79-test) 在 K20 上测试了从 72 同签名覆盖升级、隔离 App 的原生 SAF 离线导入和首次桌面显示。见[交付报告](reports/update-maintenance-k20-20261124.md)。
- [v1.0.72-test](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.72-test) 覆盖了目录刷新、下载中断恢复、完整镜像在线下载安装及本地离线导入。完整在线下载使用当轮隔离验收环境和临时代理，见[测试条件和结果](reports/online-installer-k20-20261123.md)。

## English

### First launch on an unrooted phone

1. On ARM64 Android 9 or later, install [OmarchyAndroid-v1.0.8-arm64.apk](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.8) (version code 108). Check its SHA-256 against the release notes. The app includes X11 and PRoot. It does not require Termux.
2. In **Install Omarchy Desktop**, tap **Refresh available images** and check the selection for [desktop-ubuntu24-0af829eedf10](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-ubuntu24-0af829eedf10). The first list may come from the cache or bundled catalog. The [online catalog](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-images) can change. An existing download keeps its original image.
3. Allow about **4.45 GB** for the 937,166,334-byte download, 2,974,191,614 unpacked bytes and 512 MiB of headroom. Reserve additional space for applications, files and backups. Tap **Download and install desktop**.
4. Use **Pause download** to keep progress. After an interruption or reboot, try **Resume download and installation** if available. If the initial prompt returns, recheck the selected ID. Switching sources can restart the transfer. **Cancel download** clears the current download cache. The app checks the complete size and SHA-256 before installation.
5. Tap **Launch desktop**, open a terminal and run `cat /etc/os-release` and `omarchy-component-update status --json`. Expect Ubuntu 24.04 Noble ARM64 and desktop 1.0.42 for this image. If the updater is missing, see the [bootstrap steps](component-updates.md#english). For [Pocket Server](always-on-home-server.md#english), check `command -v omarchy-pocket-server`. Remote services require setup and an explicit start.

### Offline installation

Download `rootfs.tar.zst` for the exact ID in the cached or [bundled catalog](../apps/android/app/src/main/assets/initial-images.json). For `0af829eedf10`, allow about **5.39 GB** in total if the original archive shares internal storage with the import cache and the installed system. Once the original is on the phone, leave another **4.45 GB** free. Both estimates include 512 MiB of headroom.

Choose **Offline import and mirrors → Import a local .tar.zst image**. The file size and SHA-256 must match the selected entry. If the desired image is missing, refresh online first. After a failed import, pick the file again or return to the online download. The separate [root chroot installer](../runtime/chroot/install-clean.sh) pins `e55030353df6` and uses external Termux:X11. See the [chroot guide](root-chroot.md).

### Existing desktops

Keep your existing guest. Save important files outside the app, install the signed v1.0.8 APK in place and restart the desktop. Clearing app data or uninstalling the app deletes the private guest and its in-app backup. Open **Updates & maintenance** to update [desktop components to 1.0.42](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-v1.0.42). Use the [component recovery instructions](component-updates.md#english) for a desktop rollback. The graphics and browser runtimes have separate update channels.

For Ubuntu packages, open **System backup and rollback** in Android and choose **Back up and upgrade system**. The app stops the guest, creates a full Ubuntu backup and upgrades packages using the existing APT sources. If the upgrade fails, follow the recovery prompt. The app keeps one backup. Restoring it also restores Linux user files to the backup date. Android settings, the APK and shared storage are outside its scope. Direct terminal APT commands do not start this automatic backup.

### Earlier device checks

These [device records](reports/device-evidence.md) refer to earlier builds. They do not establish device acceptance for the v1.0.8 release APK or its new image.

- The v1.0.5 release covered an upgrade from v1.0.4 and keyboard workspace switching with desktop 1.0.30 on a rootless Redmi K90 Pro Max running Android 17.
- On Redmi Note 12 Turbo with Android 15, importing `6c8d51b24f4c` reached Sway with a black background. App search worked but Alacritty did not stay open. If this recurs, record your device, versions and launch method. Leave app data intact.
- That earlier image pins desktop 1.0.0. Its [52 manifest files match desktop 1.0.28](reports/initial-desktop-20261215.md#english). There is no need to reinstall to change that label. The v1.0.5 catalog bundled `e55030353df6`, and a [later development build](reports/first-boot-repairs.md) also included `6c8d51b24f4c`.
- In the [Android 15 and 17 tests](reports/two-device-20261215.md), switching routes on Android 15 required a fresh download. The full online installation used a USB relay. A 0 B reading while connecting cannot establish whether cached data survived. The [earlier K20 tests](#历史验收) cover separate online and offline installations.
