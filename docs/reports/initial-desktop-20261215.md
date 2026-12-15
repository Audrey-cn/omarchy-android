# 初装镜像里的桌面版本 · Desktop version in the initial image

2026-12-15 · `desktop-ubuntu24-6c8d51b24f4c` · [首次安装](../initial-install.md) · [English](#english)

**初装的包版本是 1.0.0。** 它与独立发布的桌面组件 1.0.28 来自[同一提交](https://github.com/Audrey-cn/omarchy-android/tree/6c8d51b24f4c657328692d0fad7cb21090bf23a3)。下方脚本只读检查发布文件，分别对桌面清单列出的 52 个文件计算 SHA-256，文件路径和每个摘要都一致。两个包的版本元数据不同。

| 核验项 | 初装镜像 | 独立桌面包 |
| --- | --- | --- |
| 发布记录 | [镜像及校验文件](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-ubuntu24-6c8d51b24f4c) | [desktop-v1.0.28](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-v1.0.28) |
| `omarchy-android-desktop` 版本 | `1.0.0`，取自镜像内 dpkg 数据库和桌面清单 | `1.0.28`，取自 DEB 内桌面清单 |
| 桌面清单 `source_commit` | `6c8d51b24f4c…` | `6c8d51b24f4c…` |
| 桌面清单中各文件的实际摘要 | 52 项均符合清单 | 52 项均符合清单 |

[初装构建流程](https://github.com/Audrey-cn/omarchy-android/blob/6c8d51b24f4c657328692d0fad7cb21090bf23a3/.github/workflows/build-container.yml#L59-L79)将组件版本固定为 1.0.0。[更新器](https://github.com/Audrey-cn/omarchy-android/blob/6c8d51b24f4c657328692d0fad7cb21090bf23a3/core/bin/omarchy-component-update#L280-L308)从 dpkg 读取已安装版本。在尚未更新的该镜像上，预期看到 1.0.0。请在 Ubuntu 终端核对本机状态。

```sh
omarchy-component-update status --json
command -v omarchy-pocket-server
```

镜像里的 `/usr/local/bin/omarchy-pocket-server` 链接到 `/usr/lib/omarchy-android/desktop/bin/omarchy-pocket-server`。该文件的 SHA-256 为 `279b21686de93c06d052f9117d03f4dd221858ffc5dacf31ba9205d7404fb3e2`。文件存在仅说明启动器已随镜像分发。[真机记录](device-evidence.md)另列安装、连接与升级的验证范围。其他镜像、已有桌面和升级后的状态应分别核对。

### 与 1.0.30 的差别

对[独立桌面组件 1.0.30](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-v1.0.30)重复校验后，发现它与初装镜像的桌面清单路径相同，48 个文件的 SHA-256 相同，另 4 个有变化。下面只列桌面清单内的文件，不涵盖 DEB 管理脚本、系统软件包或用户配置。

| 变化的文件 / Changed files | 所属功能 / Area |
| --- | --- |
| `bin/omarchy-deck-bridge.py` | 桌面桥接 / Desktop bridge |
| `bin/omarchy-panel` | 面板 / Panel |
| `bin/omarchy-theme-engine.py` | 主题 / Themes |
| `bin/omarchy-updates` | 更新界面 / Update UI |

[桌面更新流程](../component-updates.md)需要另行在设备上执行。此处未验证升级是否成功、用户设置是否保留或能否回退。

## Wallpaper

[这次首次启动](device-evidence.md#first-boot--首次启动)显示黑色背景。核对镜像时，`/root/.local/share/omarchy/themes/tokyo-night/` 下有 `preview.png`，但 `backgrounds/` 下没有文件，也没有预先生成的 `/root/.local/state/omarchy/current/background.png`。[主题引擎](https://github.com/Audrey-cn/omarchy-android/blob/6c8d51b24f4c657328692d0fad7cb21090bf23a3/core/bin/omarchy-theme-engine.py#L601-L623)会查找壁纸来源，并在缓存图片存在时启动 `swaybg`。这是可能的解释，尚未在手机上验证因果关系。

The [first workspace](device-evidence.md#first-boot--首次启动) had a black background. The image contains a Tokyo Night preview, zero wallpaper files under that theme’s `backgrounds/` directory, and no cached `background.png` at the path above. The theme engine checks for that PNG before starting `swaybg`. This is a lead for investigation. We have not established the cause on the device.

## English

For this image, the installed package version recorded in dpkg and the desktop manifest is **1.0.0**. The standalone **1.0.28** package shares its source commit. The image build pins an initial version of 1.0.0. We recomputed SHA-256 for all **52 files** listed in each desktop manifest. The same paths and hashes matched across both artifacts, including the Pocket Server launcher. Package metadata differs. This offline check covers the shipped files only. See the [device records](device-evidence.md) for tests on phones.

We also checked [desktop 1.0.30](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-v1.0.30). Its desktop manifest covers the same 52 paths. Compared with the initial image, 48 file hashes match and four differ, as listed above. This comparison excludes Debian maintainer scripts, system packages and user settings. [Upgrading a running guest](../component-updates.md#english), retaining settings and rolling back each need a device test.

## Reproduce · 复核方法

从对应发布页下载下列三个文件，放在同一目录。只复核初装镜像和 1.0.28 时可省略 `--update` 参数及其文件。在仓库根目录运行以下命令，将 `/path/to/downloads` 替换为该目录。使用 Python 3.14 的内置 Zstandard 支持，或在 Python 3.9–3.13 环境中准备 `zstandard` 模块。

Download the three assets named below from the linked releases. Omit the last argument pair for the two-file comparison. From a checkout, point `assets` to their directory. Use Python 3.14 with Zstandard support or Python 3.9–3.13 with `zstandard` installed. The [offline verifier](../../scripts/verify_initial_desktop.py) checks the pinned hashes before streaming archive contents. It never installs or runs code from either download.

```sh
assets=/path/to/downloads
python3 scripts/verify_initial_desktop.py \
  "$assets/rootfs.tar.zst" \
  "$assets/omarchy-android-desktop_1.0.28_all.deb" \
  --update "$assets/omarchy-android-desktop_1.0.30_all.deb"
```

[Recorded output · 本次运行结果](evidence/initial-desktop-20261215.json)

```json
{
  "image_package": "1.0.0",
  "release_package": "1.0.28",
  "source_commit": "6c8d51b24f4c657328692d0fad7cb21090bf23a3",
  "matched_files": 52,
  "launcher_link": "/usr/lib/omarchy-android/desktop/bin/omarchy-pocket-server",
  "launcher_sha256": "279b21686de93c06d052f9117d03f4dd221858ffc5dacf31ba9205d7404fb3e2",
  "image_tokyo_night": {
    "preview": true,
    "background_entries": 0,
    "cached_png": false
  },
  "update_comparison": {
    "package": "1.0.30",
    "source_commit": "9389d742b0d7e828b064c0b9ec90764cc282198b",
    "matched_files": 48,
    "added": [],
    "removed": [],
    "changed": [
      "bin/omarchy-deck-bridge.py",
      "bin/omarchy-panel",
      "bin/omarchy-theme-engine.py",
      "bin/omarchy-updates"
    ]
  }
}
```
