# Contributing to Omarchy Android

Fork it, make it yours, and share useful improvements. Themes, device compatibility reports, app installers, translations and focused fixes are all welcome. For a larger change—such as another distribution or a new runtime—open a [feature request](https://github.com/Audrey-cn/omarchy-android/issues/new/choose) first so we can agree on scope and maintenance needs. You can experiment freely in your own fork.

## First PR

**没有测试机也能参与。** 在仓库根目录用 Python 3 运行下面的壁纸测试。它使用临时目录和模拟下载，不需要手机、Android SDK 或真实网络。真机反馈请选下面对应的入口，说明哪些项目没测。

Try this offline check from the repository root. It uses Python's standard library, a temporary directory and simulated downloads.

```sh
python3 -m unittest discover -s tests -p 'test_theme_backgrounds.py' -v
```

The [wallpaper fixtures](tests/test_theme_backgrounds.py) exercise the [installer](core/bin/omarchy-theme-backgrounds). If the bytes change but the file size stays the same, should a cached image be reused? [Issue #16](https://github.com/Audrey-cn/omarchy-android/issues/16) shows how to reproduce the case. Choose an [open starter task](https://github.com/Audrey-cn/omarchy-android/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22) and look for an existing PR before starting. English or Chinese is welcome.

## Device feedback

| What you tested / 测试内容 | Where to report / 反馈入口 |
| --- | --- |
| Fresh install or desktop behavior / 安装与桌面 | [Device form](https://github.com/Audrey-cn/omarchy-android/issues/new?template=device_report.yml) · [Compatibility matrix](https://github.com/Audrey-cn/omarchy-android/issues/9) |
| Reconnection after locking / 锁屏重连 | [SSH and VNC](https://github.com/Audrey-cn/omarchy-android/issues/10) |
| Whole-device energy / 整机功耗 | [Wall meter readings](https://github.com/Audrey-cn/omarchy-android/issues/11) |
| Input or displays / 输入与显示 | [Keyboards, mice and trackpads](https://github.com/Audrey-cn/omarchy-android/issues/12) · [External displays](https://github.com/Audrey-cn/omarchy-android/issues/13) |
| Share a setup / 展示配置 | [Gallery](https://github.com/Audrey-cn/omarchy-android/issues/14) |

Follow the [testing guide](docs/device-compatibility-testing.md). Pick one matching thread or form. Give exact build versions and separate observations from guesses. Remove account names, serial numbers, private addresses and notifications from any evidence before posting.

## Find the right part of the project

| Change | Location |
| --- | --- |
| Desktop commands, menus, themes, Sway and Fcitx5 | `core/` |
| Android UI, floating controls, IME bridge and initial installer | `apps/android/` |
| Root chroot and external Termux PRoot integration | `runtime/`, `install.sh` |
| External Termux:X11 input companion | `apps/deck/` |
| Packaging, source locks and release verification | `scripts/`, `.github/workflows/` |
| User guides and device evidence | `docs/`, `README.md`, `README.zh-CN.md` |

Read the [architecture](docs/ARCHITECTURE.md), [development guide](docs/DEVELOPMENT.md) and [maintenance handbook](docs/MAINTENANCE.md) before changing runtime or update behavior.

## Work in a fork

1. Fork [Audrey-cn/omarchy-android](https://github.com/Audrey-cn/omarchy-android), clone your fork and create a focused branch from `main`.
2. Make one coherent change. Keep English and Chinese root READMEs aligned when changing shared user-facing information.
3. Run the checks below and any build or device check relevant to your change.
4. Open a PR against upstream `main`. Explain the problem, resulting behavior and validation. Link an issue when there is one.

PRs and fork builds use temporary signing; they do not receive the upstream persistent signing key. A differently signed APK cannot replace an installed official APK. Read the [version and signing guide](docs/VERSIONS.md) before switching builds, and keep your desktop data backed up. GitHub Actions artifacts are test outputs; publishing a fork release is a separate step.

For personal customization, start with themes and configuration in `core/`. Keep credentials and personal settings outside version control. A fork targeting a different distribution should document its own requirements, package sources and supported devices; the upstream default remains Ubuntu 24.04 ARM64.

## Check your change

Run from the repository root:

```bash
git diff --check
python3 -m unittest discover -s tests -v
```

For shell changes, run `bash -n` on the affected scripts. For Android changes, use the documented cloud workflow or a configured local Android toolchain:

```bash
cd apps/android
./gradlew testDebugUnitTest assembleDebug
```

Pure documentation changes need link, spelling and rendering checks. Runtime changes need evidence from the affected route: include device model, Android/vendor version, root status, APK/image/component versions, reproduction steps and observed results. Preserve failures and state what you did not test. A build passing does not establish that a desktop starts or input works on a device.

## Keep changes reviewable

- Describe the concrete trigger and expected result. For UI changes, attach a screenshot or short recording when useful.
- Keep app updates, guest component updates and new-install images separate. Normal app startup must preserve the user's guest; use explicit component update and recovery paths for guest changes.
- Preserve update rollback behavior, checksum checks and existing personal configuration. Test with isolated data rather than clearing a working desktop.
- Never commit APKs, rootfs archives, signing keys, API tokens, account databases or personal backups. Redact private data from logs and screenshots.
- Keep original copyright and license notices. The Android application retains Tiny Container's GPL-3.0-or-later terms; other repository components retain their existing licenses. Follow [LICENSES.md](LICENSES.md) when redistributing a fork.

## Report a bug or device result

Use [the issue forms](https://github.com/Audrey-cn/omarchy-android/issues/new/choose) and search existing issues first. Follow the [device and lock-screen test protocol](docs/device-compatibility-testing.md) for a comparable report. Text steps and logs are useful; a fresh installation or a video is not required to report a problem. For compatibility reports, distinguish a tested result from an assumption and include both working and failing paths. Please be patient and constructive with other contributors.
