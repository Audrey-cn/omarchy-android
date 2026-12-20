# License scope / 许可范围

[MITNC-1.0](LICENSE-MITNC) covers only the separable, original prose and code owned by Audrey-cn in the files listed below. This list is exhaustive. All other material keeps its existing terms. Earlier [MIT](LICENSE) grants remain unchanged.

下列清单逐项列出 [MITNC-1.0](LICENSE-MITNC) 的适用文件，仅覆盖其中由 Audrey-cn 持有权利且可独立分离的原创文字和代码。清单之外的内容沿用原条款，已按 [MIT](LICENSE) 授予的权利不变。

## MITNC-1.0

- **Independent scripts and tests / 独立脚本与测试**
  [`scripts/backup-personal.sh`](scripts/backup-personal.sh) · [`scripts/home-server-mode.sh`](scripts/home-server-mode.sh) · [`tests/test_backup_personal.py`](tests/test_backup_personal.py) · [`tests/test_home_server_mode.py`](tests/test_home_server_mode.py)
- **Project guides / 项目指南**
  [`README.md`](README.md) · [`README.zh-CN.md`](README.zh-CN.md) · [`CONTRIBUTING.md`](CONTRIBUTING.md) · [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) · [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) · [`docs/MAINTENANCE.md`](docs/MAINTENANCE.md)
- **Installation and testing / 安装与测试**
  [`docs/initial-install.md`](docs/initial-install.md) · [`docs/root-chroot.md`](docs/root-chroot.md) · [`docs/download-routes.md`](docs/download-routes.md) · [`docs/always-on-home-server.md`](docs/always-on-home-server.md) · [`docs/device-compatibility-testing.md`](docs/device-compatibility-testing.md)
- **Applications and runtimes / 应用与运行时**
  [`docs/browser-agent.md`](docs/browser-agent.md) · [`docs/chromium128.md`](docs/chromium128.md) · [`docs/hermes-native.md`](docs/hermes-native.md) · [`docs/runtime-components.md`](docs/runtime-components.md) · [`docs/third-party-updates.md`](docs/third-party-updates.md)
- **Device reports / 真机报告**
  [`docs/reports/device-evidence.md`](docs/reports/device-evidence.md) · [`docs/reports/first-boot-repairs.md`](docs/reports/first-boot-repairs.md) · [`docs/reports/initial-desktop-20261215.md`](docs/reports/initial-desktop-20261215.md) · [`docs/reports/two-device-20261215.md`](docs/reports/two-device-20261215.md) · [`docs/reports/two-device-20261220.md`](docs/reports/two-device-20261220.md)
- **Engineering reports / 工程记录**
  [`docs/reports/cloud-k20-validation-20261123.md`](docs/reports/cloud-k20-validation-20261123.md) · [`docs/reports/codex-native-startup-20261123.md`](docs/reports/codex-native-startup-20261123.md) · [`docs/reports/k20-round2-20261123.md`](docs/reports/k20-round2-20261123.md) · [`docs/reports/monorepo-migration-20261123.md`](docs/reports/monorepo-migration-20261123.md) · [`docs/reports/online-installer-k20-20261123.md`](docs/reports/online-installer-k20-20261123.md) · [`docs/reports/sway-virtual-keyboard-recovery-20261123.md`](docs/reports/sway-virtual-keyboard-recovery-20261123.md) · [`docs/reports/update-maintenance-k20-20261124.md`](docs/reports/update-maintenance-k20-20261124.md)

Even in the files above, third-party material, upstream works and adaptations, separate licenses and notices, quoted content, images, logs and material of uncertain ownership are excluded. Preserve their original terms and notices.

即使位于上述文件内，第三方内容、上游作品及其派生内容、有独立许可或声明的部分、引文、图片、日志和权属不明的材料均不纳入 MITNC。请保留各自原有条款和声明。

[MITNC-1.0 template / 许可原文](https://github.com/the-shop/mitnc/blob/c60939f0d38bcd3368c16680de33d2cf96adb87a/LICENSE) · [Pre-change MIT / 变更前的 MIT](https://github.com/Audrey-cn/omarchy-android/blob/283b4051ecc7a36f29da0ca76fbd7d016fdd27ba/LICENSE)

## Unchanged components / 沿用原许可的组件

The Android app retains Tiny Container’s [GPL-3.0-or-later](apps/android/COPYING) and existing notices. No MITNC terms apply to the desktop, runtimes, Deck, build tools or packaged components. All GPL-covered files retain their terms wherever located.

| 组件 | 适用许可 |
| --- | --- |
| `apps/android/` 中基于 Tiny Container 的 Android 应用 | [COPYING](apps/android/COPYING) 与各文件原有声明 |
| `core/`、`runtime/`、`install.sh`、`apps/deck/`、未列入清单的脚本、测试与文档 | 原属 [MIT](LICENSE) 的部分沿用 MIT，独立许可优先 |
| [音频桥](core/bin/omarchy-audio-bridge.py)、[Android 构建工具](scripts/android-build.py)等标有 GPL 的文件 | 保留各文件的 GPL 条款，与所在目录无关 |
| 第三方原生库、Android 依赖、容器内的软件、主题和字体 | 各自的许可证与版权声明 |

Android 应用保留了 Tiny Container 的源码版权头、[内置 GPL 文本](apps/android/app/src/main/assets/gpl_v3.txt)及[开源依赖清单](apps/android/app/src/main/assets/open_source_libraries.json)。上游项目与文档保留在 [Tiny Container](https://github.com/Cateners/tiny_container) 和 `apps/android/doc/`；仓库迁移不会将这些内容重新声明为本仓原创。

默认壁纸 `core/config/backgrounds/tokyo-night/0-liftoff.webp` 取自 [omacom/omarchy-themes-backgrounds](https://github.com/omacom/omarchy-themes-backgrounds)（MIT 许可，SHA-256 `5adf885903d8334c89c11eb17bde4bed9675eef894b327bcbd806ed22030b0a8`），随桌面组件分发，仅在主题目录与用户目录都没有壁纸时作为兜底使用。其余内置主题的壁纸取自同一仓库的固定提交 `9296ce85bd77913e15ec20176d72e6d57d698295`，镜像在本项目 `theme-backgrounds-v1` Release 中（清单与 SHA-256 见 `core/config/theme-backgrounds.json`），由桌面按需下载并逐文件校验。

<details>
<summary>MIT notice for offline packages / 离线包 MIT 声明</summary>

This notice applies only to material that remains under MIT. 本声明仅适用于沿用 MIT 的部分。

```text
MIT License

Copyright (c) 2026 Audrey-cn

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

</details>
