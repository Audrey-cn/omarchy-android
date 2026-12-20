# 开发与构建

## 单仓开发

后续统一在 `Audrey-cn/omarchy-android` 开发。共享桌面改 `core/`；Root 与外部 Termux 启动适配改 `runtime/`；Android 一体 App 界面和首次安装改 `apps/android/`；外部桌面的辅助悬浮应用改 `apps/deck/`。

Android 项目通过 Git subtree 导入，保留原仓提交历史；这不是需要另行初始化的 Git submodule。`git log --all` 可查看合并后的历史。

原 App 历史已导入本仓，后续不依赖独立的 `omarchy-android-app` 目录，也不与旧仓自动同步。迁移不会自动归档旧远端或发布新 APK；本仓文档与应用入口统一指向主仓库的 Releases。接手历史见[交接记录](HANDOFF.md)，持续更新的设备实证与云端运行见[K20 Pro 验证报告](reports/cloud-k20-validation-20261123.md)。

## 默认使用云端构建

默认流程是提交到 GitHub，由 Actions 独立构建精简 APK、guest 组件和干净初装镜像，再下载产物到 Android 设备验证。本地 JDK/Android SDK 并非采用该流程的前置条件；下文的 Gradle 命令适用于需要本地编译时。

`build-android.yml` 支持匹配路径的 main push、面向 main 的 PR 和手动 dispatch。`build-container.yml` 仅手动触发，避免频繁 App 变更重建整个系统。feature 分支单独 push 不会触发 main 的 push 过滤；手动 dispatch 需要工作流先在默认分支注册，再选择目标分支。

当前公开 App 为 [v1.0.79-test](https://github.com/Audrey-cn/omarchy-android/releases/tag/v1.0.79-test)，推荐镜像为 [desktop-ubuntu24-91a120142609](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-ubuntu24-91a120142609)。在线目录保留首个镜像作为历史选项。工作流、产物摘要与 K20 证据见[本轮交付记录](reports/update-maintenance-k20-20261124.md)。

## 构建与验证 guest 组件

`build-components.yml` 手动运行时用 `scope=all` 构建桌面、浏览器和图形三组包，用 `scope=desktop` 独立更新桌面组件。完整构建的 ARM64 运行时作业校验二进制和依赖，汇总作业检查 DEB 控制元数据、实际包载荷和来源。候选包、JSON 清单与校验记录作为 Actions 附件上传。

```sh
python3 scripts/verify-component-release.py DIR --source-sha SHA --version 1.0.0 --write-evidence
# 只验证一个独立桌面版本
python3 scripts/verify-component-release.py DIR --source-sha SHA --version 1.0.1 --component desktop --write-evidence
```

镜像运行可传 `component_run_id` 复用已验证的完整组件构建。工作流验证运行来源及产物，`sourceSha` 记录镜像组装提交，`componentSourceSha` 记录原组件构建提交。独立修订桌面包无需重建 APK、镜像或未改动的原生运行时。本轮各产物及构建对应关系见[交付记录](reports/update-maintenance-k20-20261124.md)。

## 编译精简 Android App

在仓库根目录运行：

```bash
cd apps/android
./gradlew assembleDebug
```

Android Studio 应打开 `apps/android/`，而不是仓库根目录。当前 CI 使用 JDK 21、Android 37 平台、NDK 27.2.12479018 与 CMake 3.22.1；版本以工程配置及 `build-android.yml` 为准；本机 SDK 路径写到 `apps/android/local.properties`，不要提交。

输出为 `apps/android/app/build/outputs/apk/debug/app-debug.apk`。APK 包含 Android 界面、内嵌 X11、配套原生 PRoot 与 `initial-images.json`，不包含 rootfs 或受管 Linux 文件载荷。Gradle 在构建前拒绝旧构建遗留的这些资产；CI 以 `scripts/android-build.py verify --delivery online-installer` 检查实际 APK 布局、配套原生库、签名与版本。

可信 main 构建使用持续保存的同一测试签名密钥，PR 和其他非可信上下文不取得该密钥，artifact 带相应签名模式后缀。只有证书兼容且版本符合 Android 升级规则的新 APK 才能覆盖既有安装。不要将签名密钥或口令提交入库。

App 普通启动不再调用旧的 guest 受管文件同步。已有桌面脚本、浏览器、用户修改与旧同步记录留在原处；App/X11/PRoot 更新不重导入或替换 rootfs。Ubuntu 软件包在现有 guest 内使用其 APT 源维护。项目通过 guest 内显式发起的组件更新交付桌面修正。

## 构建独立初装镜像

手动运行 **Build Omarchy Initial Desktop Image**（`.github/workflows/build-container.yml`）：

1. ARM64 job 从干净 Ubuntu 24.04 基础构建 rootfs，通过 `scripts/stage-core.sh` 装入本次 checkout 的 `core/`，安装桌面依赖与配套浏览器。
2. 容器配置来自 `apps/android/container/omarchy.tiny.yaml`。镜像记录源码提交、软件清单和许可，不使用手机系统或个人备份作构建输入。
3. `scripts/prepare-initial-image.py` 生成 `rootfs.tar.zst`、`image.json`、`catalog.json`、`SHA256SUMS` 与来源/许可附件，artifact 为 `initial-desktop-image-<完整提交 SHA>`。
4. 仅主仓可信 main 的手动构建执行发布：版本标签为 `desktop-ubuntu24-<sha12>`，设置 prerelease 和 `latest=false`，不抢占 App 更新入口。

镜像与 APK 分开发行，不再生成 `OmarchyAndroid-AllInOne-apk`。初装镜像低频汇总已验证的 `core/` 与组件修正；已有用户不会因安装新 APK 自动取得这些 guest 文件修正，也不会因镜像重发而重装系统。已有环境从独立组件包与显式更新入口收取桌面修正；Ubuntu APT 保留现有软件源，个人配置继续由 guest 持有。验收要求见[更新维护清单](discussions/2026-11-23-update-maintenance.md)。

首次安装目录 schema 为 1，条目包含镜像 ID、ABI、最低 App 版本、精确字节数、解压大小、SHA256、源码 SHA 与固定 HTTPS 下载地址。首批镜像的 `minAppVersionCode` 设置为 64；随包 `apps/android/app/src/main/assets/initial-images.json` 只应纳入已发布且核对过的真实元数据。App 刷新时通过 GitHub 官方 Release API 查找 `desktop-images` 的 `catalog.json` 附件，保留固定网页下载地址回退；镜像也优先使用官方 API 附件地址并保留网页回退。该目录需单独维护，不能假定版本化镜像发布后已自动更新。保留随包目录作为离线回退，允许目录提供一个或多个兼容初始版本。

镜像、APK、构建目录与本机签名密钥均不入库。首次安装下载支持持久断点；离线导入仍需匹配所选目录条目的大小与校验值。验证时使用隔离测试目录，不清空已有个人桌面。

若在 Linux 上自行准备 rootfs，可从仓库根目录将当前核心装入一个已存在的镜像目录：

```bash
sudo bash scripts/stage-core.sh /path/to/rootfs
```

这一步仅部署核心文件，不代替工作流中的依赖安装、Sway 编译和完整镜像打包。

## 编译 Deck 辅助 APK

在仓库根目录运行：

```bash
bash apps/deck/build.sh
```

构建需要 Android SDK Build Tools 34.0.0、Android 34 平台及 JDK；脚本支持 `ANDROID_HOME`、`JAVA_HOME` 与 `ANDROID_BUILD_TOOLS_ROOT`。输出为 `apps/deck/OmarchyDeck.apk`。

Deck 用于外部 Termux:X11 桌面，包名与一体包不同。它不包含 rootfs，不能作为一体包安装。

## 构建入口与验证

| 工作流 | 内容 | 产物 |
| --- | --- | --- |
| `build-android.yml` | 精简 APK 编译、单测、布局/原生库/签名/版本校验 | `OmarchyAndroid-apk`，非可信签名模式有后缀 |
| `build-container.yml` | 手动构建干净 rootfs、同仓 core 和浏览器；可信 main 发布非 latest 镜像 | `initial-desktop-image-<完整提交 SHA>` 与版本化镜像 Release |
| `build-apk.yml` | Deck 编译 | `OmarchyDeck-apk` |
| `checks.yml` | 脚本语法与核心部署测试 | 检查结果 |

提交前在仓库根目录运行基础检查，再执行改动涉及的构建：

```bash
git diff --check
python3 -m unittest discover -s tests -v
```

完整镜像打包使用云端 ARM64 Linux runner。历史内置镜像交付的提交 `e876b3b` 和运行 [45120464556](https://github.com/Audrey-cn/omarchy-android/actions/runs/45120464556) 的构建、37 项测试及 K20 结果保留在[历史报告](reports/cloud-k20-validation-20261123.md)。本轮正常 App 构建 [45176504196](https://github.com/Audrey-cn/omarchy-android/actions/runs/45176504196) 与隔离验收构建 [45178081509](https://github.com/Audrey-cn/omarchy-android/actions/runs/45178081509) 通过；Python 112 项、下载器 30 项、目录/控制 33 项及引导 19 项检查通过。发布候选 App 来自 `e76c3e8577aa8d294f5c2ec93e0bae8ad0aa053a`，初装镜像仍来自 `e55030353df6bae7496720356f2d4b940495824e`，镜像未因 App 修正而重建。

K20 实机验证包括从 62 到 72 的同签名覆盖升级、启动前后 13 项关键文件校验、原 guest/同步收据/输入法设置保留和真实 Hermes Agent 浏览器任务；另在隔离验收应用中完成整包 SAF 离线导入、原生图形桌面、Chromium 128 及 Example Domain 验证。直接联网通过官方 API 目录刷新，并验证下载暂停、强制结束进程和新进程继续，已下载字节可恢复且继续增长。

完整 999,745,976 字节镜像的真实 HTTPS 下载未预填缓存，使用默认关闭、仅内部验收启用的临时传输代理；TLS 校验和手机全局代理设置保持原状。在 599,611,696 字节处暂停并强制结束后，新进程保留同一偏移继续下载，最终手机独立 SHA256 匹配公开镜像，再完成原生解压与登记。手机直连约 26 KB/s，网页下载曾超时；直连测试未完成整个 1 GB 镜像。内部验收传输方式不进入公开 App 的默认流程，详细证据见[本轮验收记录](reports/online-installer-k20-20261123.md)。

GitHub Actions artifacts 与 Releases 附件是不同入口。App 工作流上传 artifact，App Release 需单独发布已验证的同签名 APK；镜像工作流另有可信 main 发布步骤。对外发布保留对应源码与许可证，并确认目录指向的镜像附件真实可取、大小和校验值一致。

App 更新检查读取主仓的 latest Release，版本标签使用 `vX.Y.Z`，附件应为对应的精简 App。镜像与目录 Release 必须保持非 latest。Deck 单独测试产物放在 Actions artifacts，避免把仅含 Deck 的发布设为 App 的 latest Release。

## 许可证

Android 一体包保留 Tiny Container 的 GPL 声明。共享核心、Termux 运行时、Deck、构建工具和第三方组件沿用各自原有许可。[MITNC-1.0](../LICENSE-MITNC) 只适用于[许可清单](../LICENSES.md)列明的独立原创部分。
