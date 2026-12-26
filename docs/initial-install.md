# 首次安装与更新

[简体中文](#新用户首次安装) · [English](#english)

免 Root 一体 App 直接运行 Ubuntu 桌面，APK 包含 Android 界面、内嵌 X11 和 PRoot。桌面和浏览器单独下载。已 Root 的用户可选 [Root chroot 安装](#root-chroot-首次安装)。外部 Termux/X11/Deck 组合用于开发、调试和迁移。

已安装用户请看[桌面组件升级与回退](component-updates.md)或[独立 Termux 安装](termux-proot.md)。初装目录的变化不会自动升级已有容器。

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

## 当前交付状态

以下记录核对于 2026-12-15。校验 `OmarchyAndroid-v1.0.5-arm64.apk` 时，可将本地 SHA-256 与[正式发布页](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.5)核对。

```text
6fba01ed8c8eeb6991fbb01b5d30f3ffc76db9d0aec9afd69013d9404c29466c
```

| 下载项 | 对应版本与用途 |
| --- | --- |
| [Android App v1.0.5](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.5) | `versionCode 105`，ARM64，Android 9 或更高。APK 共 29,088,852 字节。 |
| [在线镜像目录](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-images) | 本次核对的条目是 [`desktop-ubuntu24-6c8d51b24f4c`](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-ubuntu24-6c8d51b24f4c)，要求 `arm64-v8a` 和 APK 版本代码至少 64。目录可能更新，下载前核对所选 ID。 |
| [桌面组件 desktop-v1.0.30](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-v1.0.30) | 在 Ubuntu 桌面内单独更新。APK 版本、镜像 ID 和已装组件版本各自独立。 |

[真机记录与配图](reports/device-evidence.md)涵盖不同轮次。v1.0.5 发布记录覆盖 Redmi K90 Pro Max（Android 17，免 Root）从 v1.0.4 覆盖升级，以及配合桌面 1.0.30 的键盘工作区切换。该轮测试只覆盖升级。旧版 K20 的首次安装结果见[历史验收](#历史验收)。

**Redmi Note 12 Turbo · Android 15**　[本次全新安装](reports/device-evidence.md)通过本地导入 `6c8d51b24f4c` 进入 Sway。背景为黑色时，双击边缘手柄调出悬浮键盘，点「应用」检查网格能否打开。本机可搜索应用，但 Alacritty 未能保持打开。遇到同样现象，先记录机型、版本和启动方式，不要清除应用数据。

## 新用户首次安装

1. 在 ARM64 手机上安装 [`OmarchyAndroid-v1.0.5-arm64.apk`](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.5)，无需另装 Termux 或 Termux:X11。
2. 打开 App，在「安装 Omarchy 桌面」页点「刷新可用镜像列表」，核对所选镜像 ID。首次显示的可能是缓存或随包目录。若没有兼容项，请先检查架构、APK 版本和网络。已有下载任务会继续使用原镜像。
3. 按页面提示预留空间，点「下载并安装桌面」。以 `6c8d51b24f4c` 为例，首次下载 933,708,481 字节，解压约 2,969,413,233 字节，另留 512 MiB，合计约 4.44 GB。安装其他应用和保存文件还需要额外空间。
4. 网络中断或重启后，重新打开 App。若显示「继续下载并安装」，可点按尝试续传。若回到初始选择提示，先核对镜像 ID。[这次真机记录](reports/device-evidence.md)中，单看 0 B 无法判断下载缓存是否保留。手动「暂停下载」保留进度，「取消下载」会清理此次下载缓存。续传会核对资源身份与服务器响应，安装前检查完整长度和 SHA-256。解压在暂存目录进行，已有桌面会阻止初装覆盖。
5. 点「启动桌面」。若引导等待超时，可重试或跳过。看到桌面后打开 Ubuntu 终端，执行 `cat /etc/os-release`，确认能看到 Ubuntu 版本并输入命令。再运行 `omarchy-component-update status --json` 查看组件版本。若没有更新器，按[旧镜像接入步骤](component-updates.md)操作。

**为什么可能看到 1.0.0？** 镜像 `desktop-ubuntu24-6c8d51b24f4c` 将桌面包的初装版本固定为 `1.0.0`。它与独立发布的 `1.0.28` 来自同一提交，[清单中的 52 个文件逐一校验一致](reports/initial-desktop-20261215.md)。其他镜像和更新后的版本以本机为准。无需为改变这个版本号重装桌面。

要试用口袋服务器，先运行 `command -v omarchy-pocket-server`。上述镜像包含这个启动器。若找不到命令，在「更新与维护」中检查桌面组件，再看[连接指南](always-on-home-server.md#简体中文)。安装桌面后仍需主动配置并启动远程服务。

## 离线导入

使用 `6c8d51b24f4c` 时，若压缩包也放在手机内部存储，下载原件、App 导入缓存、解压后桌面及安装余量合计约需 5.38 GB。原件已经在手机上时，另需约 4.44 GB 空闲空间。

在联网设备上下载**所选 ID 对应的** `rootfs.tar.zst`，复制到手机。安装页选择同一 ID，展开「离线导入与镜像源」，点「从本地 .tar.zst 镜像导入」。App 按目录条目核对文件大小和 SHA-256。即使文件同名，不同版本的压缩包和个人环境备份也不能混用。

离线时，手机上必须已有匹配的缓存或[随包目录](../apps/android/app/src/main/assets/initial-images.json)。正式版 v1.0.5 的随包回退条目是 [`desktop-ubuntu24-e55030353df6`](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-ubuntu24-e55030353df6)。若只看到该条目，先联网刷新到需要的版本，或获取回退条目对应的文件。已有桌面请按下表更新，重新导入属于重装。

**开发分支的变化**　[修复记录](reports/first-boot-repairs.md)对应的 APK 目录已收录 `6c8d51b24f4c` 和 `e55030353df6`。目录只含元数据，离线时仍需自备匹配的镜像。需要保留进度时请点「暂停下载」。续传要求来源、资源标识和服务器返回的校验标记匹配，换源可能从头下载。导入失败后可重选文件，或返回在线下载。

[Android 15 和 17 实测](reports/two-device-20261215.md)中，Android 15 上的验收包切换线路后显示 0 B，需从头下载。后续开发构建在没有可复用的断点时会提示重新下载。完整在线安装走了 USB 代理。

## App、Ubuntu 与镜像各自如何更新

| 内容 | 更新方式 | 对已有桌面的影响 |
| --- | --- | --- |
| App、内嵌 X11、配套 PRoot | 使用同一持久签名密钥签出的新 APK 覆盖安装 | 保留原有 guest、软件、浏览器资料和个人数据；正常启动不向 guest 同步文件或替换 rootfs |
| Ubuntu 内的软件包 | 保留 guest 内配置的 Ubuntu APT 软件源 | 在现有环境中安装和更新软件；不依赖重下初装镜像 |
| 项目桌面组件 | 从桌面「更新」显式安装独立桌面组件；旧镜像用单独下载并校验的更新器首次接入 | 程序和参考默认配置分别受管，活动配置与用户资料继续保存在 guest |
| 图形栈、Chromium/Playwright/Node 配套 | 按组检查、安装和恢复独立运行时包 | 项目维护定版组合，按文件归属与兼容条件检查后替换 |
| 初装镜像 | 低频汇总修正，目录可提供一个或多个兼容版本 | 供新安装选择；发布新镜像不会自动更新或覆盖已有环境 |

覆盖升级应保留已安装 App，使用项目持续签名的兼容新版本。卸载或清除 Android 应用数据会移除该应用私有存储中的桌面与数据，不能代替覆盖升级。

镜像里的定版浏览器配套通过项目运行时组件渠道维护。第三方应用使用各自支持的更新方式。旧镜像首次接入与恢复步骤见[组件更新说明](component-updates.md)，各来源的状态与覆盖见[更新来源](third-party-updates.md)。

## Root chroot 首次安装

在已 Root 的 ARM64 Android 手机上，从完整的可信仓库工作副本运行 `./install.sh --mode chroot --inspect` 查看镜像摘要和目标状态。准备 BusyBox（默认使用 Magisk 的 `/data/adb/magisk/busybox`，也可设置 `OMARCHY_BUSYBOX`）、`zstd` 及支持私有挂载命名空间的内核。桌面显示还需外部 Termux:X11。

- `./install.sh --mode chroot --dry-run` 检查设备能力和空间。
- `./install.sh --mode chroot` 下载并核验[安装器](../runtime/chroot/install-clean.sh)固定的 `desktop-ubuntu24-e55030353df6`。已取得匹配镜像时可加 `--image /path/to/rootfs.tar.zst` 离线导入。
- 安装器仅接收空闲的 `/data/omarchy-chroot` 目标。已有 Ubuntu 环境可继续使用原路径。导入完成后以安装目录中的 `start-omarchy.sh` 启动，默认连接 Termux:X11 的 `:0`，可显式选用另一空闲显示编号。启动命令与并行会话示例见 [Root 冷安装与桌面启动](root-chroot.md)。

## 发布规则

初装镜像只从云端干净环境构建，附带精确大小、SHA256、镜像组装提交、组件构建提交和许可信息，不使用手机个人系统快照。版本化镜像使用独立的 `desktop-ubuntu24-<sha12>` Release，设置为非 latest；镜像目录指向已发布的固定资源，随包目录提供离线回退。已发布的目录入口为项目拥有的 `desktop-images` Release 下的 `catalog.json`。

频繁的精简 APK 构建与低频的初装镜像构建独立进行。App 使用正常应用 Release；镜像发布不抢占 App 的 latest 入口。Release 附件和验证记录是判断可用版本的依据，工作流存在或本地构建成功不代表已经公开发布。

## 历史验收

- [v1.0.79-test](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.79-test) 在 K20 上测试了从 72 同签名覆盖升级、隔离 App 的原生 SAF 离线导入和首次桌面显示。见[交付报告](reports/update-maintenance-k20-20261124.md)。
- [v1.0.72-test](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.72-test) 覆盖了目录刷新、下载中断恢复、完整镜像在线下载安装及本地离线导入。完整在线下载使用当轮隔离验收环境和临时代理，见[测试条件和结果](reports/online-installer-k20-20261123.md)。

## English

[Device records and screenshots](reports/device-evidence.md) cover separate runs. Versions checked on 2026-12-15. Compare the APK’s SHA-256 with the [v1.0.5 release notes](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.5) before installation.

**Redmi Note 12 Turbo · Android 15**　[Local import](reports/device-evidence.md) of `6c8d51b24f4c` reached Sway with a black background. To check the session, double-tap the edge handle and tap **Apps**. Search worked on this phone, but Alacritty did not stay open. Record the device, versions and launch method if this recurs. Leave app data intact.

### First launch on an unrooted phone

1. On ARM64 Android 9 or later, install [`OmarchyAndroid-v1.0.5-arm64.apk`](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.5) (version code 105, 29,088,852 bytes). The app includes X11 and PRoot. No Termux installation is needed.
2. On **Install Omarchy Desktop**, tap **Refresh available images** and check the selected ID. The first list may come from the cache or bundled catalog. The [online catalog](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-images) entry checked here is [`desktop-ubuntu24-6c8d51b24f4c`](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-ubuntu24-6c8d51b24f4c), for `arm64-v8a` and APK version code 64 or higher. An existing download keeps its original image.
3. Check the storage estimate and tap **Download and install desktop**. Allow about 4.44 GB for this image, including the 933,708,481-byte download, 2,969,413,233 unpacked bytes and 512 MiB of headroom. Use **Pause download** to keep progress. After an interruption or reboot, try **Resume download and installation** if available. If the initial prompt returns, recheck the selected ID. A [0 B reading while connecting](reports/device-evidence.md) does not establish whether cached data survived. **Cancel download** clears that download's cache.
4. Tap **Launch desktop**. Open a terminal and run `cat /etc/os-release`. Check that you can type and see the Ubuntu version. Run `omarchy-component-update status --json` to check the installed component. If the command is missing, see the [bootstrap steps](component-updates.md#english).
5. For [Pocket Server](always-on-home-server.md#english), check `command -v omarchy-pocket-server`. This image ships the launcher. If it is missing, check desktop components in **Updates & maintenance**. Remote services require setup and an explicit start.

**Why does the desktop package say 1.0.0?** Image `desktop-ubuntu24-6c8d51b24f4c` pins the initial package to 1.0.0. It shares its source commit with the standalone 1.0.28 release. [All 52 files in the desktop manifests match](reports/initial-desktop-20261215.md#english). There is no need to reinstall to change that label. Check your guest for the actual installed version.

### Offline installation and updates

- For this image, budget 5.38 GB in total if you keep the original archive on internal storage. After copying it to the phone, allow another 4.44 GB for the import cache, unpacked desktop and installation margin.
- Download `rootfs.tar.zst` for the **exact ID** shown in the cached or bundled catalog. Choose **Offline import and mirrors → Import a local .tar.zst image**. File size and SHA-256 must match. If only [`desktop-ubuntu24-e55030353df6`](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-ubuntu24-e55030353df6) appears, use that image or refresh online before importing a newer one. The separate [root chroot installer](../runtime/chroot/install-clean.sh) also pins `e55030353df6` and uses external Termux:X11. See the [chroot guide](root-chroot.md).
- The [development build](reports/first-boot-repairs.md) bundles metadata for both `6c8d51b24f4c` and `e55030353df6`. The published v1.0.5 APK bundles only the latter. Offline installation still needs the matching archive. Use **Pause download** to keep progress. Resuming requires a matching source, resource and entity tag. Switching sources can restart the transfer. After a failed import, pick the file again or return to the online download.
- In the [Android 15 and 17 tests](reports/two-device-20261215.md), switching routes on Android 15 showed 0 B and required a fresh download. The subsequent development build clarifies this when no checkpoint is reusable. The full online installation used a USB relay.
- For an existing desktop, install a compatible APK with the same signature in place. Uninstalling or clearing app data deletes the private guest. Use APT for Ubuntu packages and the desktop updater for [desktop-v1.0.30](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-v1.0.30) and managed runtimes. New images are for fresh installs.
- The v1.0.5 release documents an upgrade from v1.0.4 and a keyboard workspace test with desktop 1.0.30 on a rootless Redmi K90 Pro Max running Android 17. The [earlier K20 installer tests](#历史验收) cover older builds. See the [Redmi Note 12 Turbo report](reports/device-evidence.md) for the separate first-install attempt with the release APK and image `6c8d51b24f4c`.
