# 已安装桌面的组件更新

[简体中文](#旧镜像首次接入) · [English](#english)

在 guest 中打开「更新与维护」，选择项目桌面组件。检查会显示已安装和可用版本、变更、兼容要求、包大小和 SHA-256。检查与安装分开，安装需要 guest root。发布来自 [本项目的 GitHub Releases](https://github.com/Audrey-cn/omarchy-android/releases)。

```sh
omarchy-component-update status --json
omarchy-component-update check --json
omarchy-component-update install desktop
omarchy-component-update inventory --json
```

## 24.04 已有用户升级与回退

保留原容器，关闭运行的桌面和应用，先做可恢复的离线备份。完整备份需要覆盖 Ubuntu 文件树、用户目录和运行环境，单独导出个人文件无法还原 APT 状态。不要将初装镜像解压到现有容器上。独立 Termux 环境见 [Termux 安装与保留旧容器](termux-proot.md)。

本地候选包尚未上线。验收时使用与候选一起提供的独立更新器，避免旧版菜单安装后触发配置重写。先从独立的构建记录核对更新器和目录清单的 SHA-256。将整个候选目录复制到 Ubuntu 内，从该目录运行以下命令。运行时标识要求见下一节。

```sh
(
  set -eu
  echo "${VERIFIED_UPDATER_SHA256:?}  omarchy-component-update" | sha256sum -c -
  echo "${VERIFIED_CATALOG_SHA256:?}  desktop-component.json" | sha256sum -c -
  sha256sum -c SHA256SUMS
  python3 ./omarchy-component-update install desktop --candidate-dir "$PWD" \
    --catalog-sha256 "$VERIFIED_CATALOG_SHA256"
  omarchy-component-update status --json
)
```

遇到本地改动、异常文件、缺失回退包或未完成的事务，请保留现场。最近一次桌面升级可从同一目录运行 `python3 ./omarchy-component-update recover`，然后核对版本、个人配置和文件。桌面检查通过后再通过「更新与维护」单独升级 APT，确认计划和剩余空间后再继续。APT 更新保留本地修改的 dpkg 配置，拒绝移除包，但第三方安装脚本仍可能更改系统文件。**桌面恢复不回退 APT、独立运行时或用户文件。**

## 旧镜像首次接入

以下示例固定使用 [desktop-v1.0.30](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-v1.0.30)。在 Ubuntu guest 内下载同一版本的更新器并核对 SHA-256。仅在下载和校验都成功时才会执行安装。

```sh
(
  set -e
  cd /tmp
  tag=desktop-v1.0.30
  curl -fL --output omarchy-component-update \
    "https://github.com/Audrey-cn/omarchy-android/releases/download/$tag/omarchy-component-update"
  echo 'f6e38c97df58a7c5fff5ada8b2a35a74dcff2874a3d8f9bcea05824a1c45b15c  omarchy-component-update' | sha256sum -c -
  python3 ./omarchy-component-update install desktop --version 1.0.30
  omarchy-component-update status --json
)
```

1.0.30 适配 Ubuntu Noble ARM64，要求运行时 API 至少为 1。PRoot 还要求 APK versionCode 至少为 64。新启动器通过环境提供实际标识。对于旧环境，先核对已安装 APK 的 versionCode，以及项目镜像和运行时版本；确认后可在命令末尾提供 `--runtime-kind proot --runtime-api 1 --apk-version-code 实际数字`。项目的 Root chroot 启动器会提供 `--runtime-kind chroot` 对应的环境标识，该模式只使用 guest 与运行时版本条件。

## 文件冲突和恢复

组件包将程序和参考默认配置放在 `/usr/lib/omarchy-android/desktop`。Sway、Fcitx5 继续使用用户的活动配置。首次安装仅接管可识别的 `/usr/local/bin` 项目文件；遇到改写的启动器，会显示冲突路径。可保留原文件并退出，或自行将其移到备份路径，再重试安装。安装器只在通过下载长度、哈希、包归属和文件校验后开始写入组件。

若中断或需恢复上一次桌面版本，运行 `omarchy-component-update recover`。若该入口尚未激活，可用最初下载并校验过的 `python3 /tmp/omarchy-component-update recover`。首次安装前的启动器备份和后续升级的前一份桌面包由 guest 内的事务记录管理。恢复作用于桌面组件和这些启动器。

## 发布前实机验收

从本仓已认证的构建任务取得候选目录及其 `desktop-component.json` 的可信 SHA-256。目录需要同时包含该 JSON 和指定版本的 DEB。将两个文件放入 guest，设定 `CANDIDATE_VERSION`（纯版本号）和 `VERIFIED_CATALOG_SHA256`，用已校验的更新器执行下列命令。

```sh
python3 /tmp/omarchy-component-update install desktop --version "$CANDIDATE_VERSION" \
  --candidate-dir /tmp/desktop-candidate --catalog-sha256 "$VERIFIED_CATALOG_SHA256"
```

该路径在本机验证目录中清单的预期摘要，再按清单核验包本体，通过同一套兼容检查、安装事务与恢复入口。正式发布时使用 `desktop-v<版本号>` 独立标签并上传 DEB、JSON 和对应的独立更新脚本；不改变 APK 的 latest 指向。

## English

Use **Updates & maintenance** in Ubuntu to inspect the installed desktop component and check compatibility. Installation requires root inside the guest. From the terminal, run `omarchy-component-update status --json`, then `omarchy-component-update check --json`. Run `omarchy-component-update install desktop` only when ready to update. Check `installed_version` afterwards.

If the updater is missing, use the [bootstrap commands](#旧镜像首次接入) in the guest. They check the updater against the [desktop-v1.0.30 release](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-v1.0.30) digest before installing that version. This build requires Ubuntu Noble ARM64, runtime API 1 or later, and for PRoot an APK version code of at least 64. On a conflict, back up the affected launcher before retrying. For an interrupted install or to restore the previous component, run `omarchy-component-update recover`. If the launcher is unavailable, use the verified bootstrap file with `python3 /tmp/omarchy-component-update recover`.
