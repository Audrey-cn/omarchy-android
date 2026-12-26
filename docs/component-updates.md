# 已安装桌面的组件更新 · 1.0.42

[简体中文](#2404-已有用户升级与回退) · [English](#english)

本文随桌面组件 1.0.42 构建。GitHub Actions 构建成功后，验收人员可以使用[候选包](#发布前实机验收)。只有在[本项目的 GitHub Releases](https://github.com/Audrey-cn/omarchy-android/releases) 中公开发布 `desktop-v1.0.42` 及其附件后，普通用户才能在线获取该版本。桌面组件不占用 Android APK 的 Latest 入口。

## 24.04 已有用户升级与回退

保留原容器。Android 用户建议先用同签名的 1.0.8 APK 覆盖升级，再重新进入 Ubuntu。新 APK 提供应用内系统维护和 Android 菜单确认。旧版 APK 缺少对应接口时，部分菜单会隐藏或提示更新应用。不要卸载应用、清除数据或用初装镜像覆盖已有桌面。

先保存工作并备份重要文件。可在 Android 应用中查看[系统备份与回滚](https://github.com/Audrey-cn/omarchy-android/blob/main/docs/system-recovery.md)。独立 Termux 用户参阅 [Termux 安装与保留旧容器](https://github.com/Audrey-cn/omarchy-android/blob/main/docs/termux-proot.md)。

在 Ubuntu 中打开「更新与维护」，选择桌面组件。也可在 Ubuntu 终端中检查已安装版本、可用版本、变更、兼容要求、包大小和 SHA-256。安装需要容器内的 root 权限。若没有更新器，请先看[旧镜像首次接入](#旧镜像首次接入)。

```sh
omarchy-component-update status --json
omarchy-component-update check --json
```

检查结果为 `available` 并确认目标版本后，可执行以下命令安装最新公开桌面组件。安装完成后检查 `installed_version`，保存工作并重新启动桌面。

```sh
omarchy-component-update install desktop
omarchy-component-update status --json
omarchy-component-update inventory --json
```

若要从 1.0.35 等旧版直接升级到指定的 1.0.42，在其公开后使用 `omarchy-component-update install desktop --version 1.0.42` 代替上面的安装命令。检查到同版本或更高版本时无需重复安装。

## 旧镜像首次接入

1.0.42 适配 Ubuntu 24.04 Noble ARM64，要求运行时 API 至少为 1。PRoot 还要求 APK versionCode 至少为 64。新启动器通过环境提供实际标识。旧环境请先核对已安装 APK 的 versionCode、项目镜像和运行时版本，确认后可在安装命令末尾提供 `--runtime-kind proot --runtime-api 1 --apk-version-code 实际数字`。项目的 Root chroot 启动器会提供 `--runtime-kind chroot` 对应的环境标识，该模式只使用 Ubuntu 与运行时版本条件。

[desktop-v1.0.42](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-v1.0.42) 公开后，若旧镜像没有更新器，在 Ubuntu 终端中运行以下命令。先在独立临时目录下载并校验引导脚本，再安装同版本的组件。请记下打印出的目录以备恢复。

```sh
(
  set -eu
  work=$(mktemp -d)
  cd "$work"
  pwd
  curl -fL --output omarchy-component-update \
    "https://github.com/Audrey-cn/omarchy-android/releases/download/desktop-v1.0.42/omarchy-component-update"
  echo '1b77ff60dc7404faa095f57c0419c7e880ba971956f6da7bb3a4e5d4faefdef0  omarchy-component-update' | sha256sum -c -
  python3 ./omarchy-component-update install desktop --version 1.0.42
  omarchy-component-update status --json
)
```

历史版本 [desktop-v1.0.30](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-v1.0.30) 的引导脚本 SHA-256 为 `f6e38c97df58a7c5fff5ada8b2a35a74dcff2874a3d8f9bcea05824a1c45b15c`，仅用于核对该版本的旧附件。

## 文件冲突和恢复

组件程序和参考默认配置位于 `/usr/lib/omarchy-android/desktop`，Sway 和 Fcitx5 继续使用个人配置。首次安装仅接管可识别的 `/usr/local/bin` 项目文件。遇到改写的启动器、异常文件或缺失的回退包，请保留原件，按报错路径核对，确认文件来源并另行备份后再处理。安装器会检查下载长度、哈希、包归属和文件清单。

安装中断或需要恢复上一次桌面版本时，运行 `omarchy-component-update recover`。若入口尚未激活，进入上面记录的目录，重新核对脚本 SHA-256 后运行 `python3 ./omarchy-component-update recover`。首次安装前的启动器备份和后续升级的前一份桌面包由容器内的事务记录管理。恢复后核对版本、个人配置、壁纸和输入法。新版 APK 在启动或恢复已有个人配置的旧桌面时会跳过旧主题脚本的自动写入，手动切换主题仍会应用用户所选的样式。

**桌面组件恢复只处理该组件和相应启动器。** APT、独立运行时和个人文件另行维护。桌面检查通过后，可在 Android 的「系统备份与回滚」中单独选择「备份并升级系统」，确认空间和升级计划。应用内升级保留本地修改的 dpkg 配置，拒绝移除软件包，但第三方安装脚本仍可能更改系统文件。应用只保留最近一份系统备份，升级前请将重要文件另存到应用之外。

如需手动制作完整离线备份，先停机，保留原容器，在独立副本上核对 Ubuntu 文件树、用户目录、软链接、权限和已安装包版本。部分 PRoot 环境中的 `usr/share/fonts/androidm` 是权限为 `000` 的字体挂载占位目录。遇到读取错误请停止升级，确认挂载已解除且备份工具可保留该目录和权限，勿修改 Android 系统字体权限。手动恢复完整 Ubuntu 备份前先停机并另存升级后的文件和当前容器。恢复后核对软件包清单并运行 `dpkg --audit`。

## 发布前实机验收

仅在独立验收环境使用候选包。先从对应提交的可信构建产物中核对 `bootstrap-sha256.txt` 和 `SHA256SUMS`，记录更新器与 `desktop-component.json` 的 SHA-256，分别设为 `VERIFIED_UPDATER_SHA256` 和 `VERIFIED_CATALOG_SHA256`。将完整的 `omarchy-desktop-component` 目录复制到 Ubuntu，在包含脚本、清单和 `omarchy-android-desktop_1.0.42_all.deb` 的目录中执行以下命令。

```sh
(
  set -eu
  echo "${VERIFIED_UPDATER_SHA256:?}  omarchy-component-update" | sha256sum -c -
  echo "${VERIFIED_CATALOG_SHA256:?}  desktop-component.json" | sha256sum -c -
  sha256sum -c SHA256SUMS
  python3 ./omarchy-component-update install desktop --version 1.0.42 \
    --candidate-dir "$PWD" --catalog-sha256 "$VERIFIED_CATALOG_SHA256"
  omarchy-component-update status --json
)
```

此路径从本地读取清单与 DEB，执行相同的兼容检查、安装事务和恢复流程。保留验收目录直到恢复验证完成。相同版本号的不同构建可能有不同摘要，更新器拒绝同号不同内容的包。切换到另一份同号构建前，先在验收环境中恢复上一个版本，并核对恢复结果。

## English

This guide ships with desktop component 1.0.42. A successful Actions build supplies a candidate for [isolated testing](#发布前实机验收). Online installation requires the public [desktop-v1.0.42 release](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-v1.0.42) with its catalog and DEB. Android APKs use a separate release channel.

Keep your existing Ubuntu guest and back up important files. For the Android maintenance and menu prompts, upgrade the signed app in place to 1.0.8 and restart the guest. Uninstalling the app or clearing its data deletes private files. New installation images are for fresh installs.

Open **Updates & maintenance** or run `omarchy-component-update status --json` and `omarchy-component-update check --json` inside Ubuntu. When the update is available, run `omarchy-component-update install desktop --version 1.0.42` as guest root. Verify `installed_version` afterwards. If the updater is missing, the [bootstrap commands](#旧镜像首次接入) check the standalone script against its pinned SHA-256 before installing. This build requires Ubuntu Noble ARM64, runtime API 1 or later and, for PRoot, an APK version code of at least 64.

On a conflict, preserve the affected files before retrying. For interrupted installation or one-step component recovery, run `omarchy-component-update recover`. If the launcher is unavailable, return to the saved bootstrap directory, recheck the script digest and run `python3 ./omarchy-component-update recover`. This restores the desktop component and its launchers only.

Use the Android system backup and recovery screen for APT upgrades. For manual offline backups, stop the guest, retain the original and verify file contents, links, permissions and installed versions in an independent copy. A mode-000 font mount placeholder at `usr/share/fonts/androidm` can cause incomplete archives. Treat read errors as a failed backup and leave Android system fonts untouched. Before restoring a full backup, stop the guest and save new work separately. Check package versions and run `dpkg --audit` after restoration.
