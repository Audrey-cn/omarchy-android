# Redmi Note 12 Turbo · First-boot retest / 首次启动修复复测

**2026-12-15 · Android 15 · ARM64 · PRoot · development builds / 开发构建**

[Next test / 下一轮实测](two-device-20261215.md) · Full download via USB relay and Android 17 import / USB 代理完整下载与 Android 17 本地导入

The [release run](device-evidence.md) used v1.0.5. These follow-up tests used a separate Android application ID and an empty private guest on the same phone. No new APK, component or installation image was released. Updating the APK alone leaves an installed guest unchanged.

[正式版首测](device-evidence.md)使用 v1.0.5。复测在同一台手机上使用独立包名和空白环境。下文的 1.0.31 是测试组件。正式版 APK、已发布镜像和已装桌面均未替换。

## Alacritty

With [image 6c8d51b24f4c](initial-desktop-20261215.md), the default terminal reported llvmpipe, reached “Initialisation complete” and exited with SIGILL (132). The same guest ran the following probe twice, changing only the driver. The llvmpipe run wrote the first marker. The softpipe run wrote both markers and exited normally (0). This narrows the fault to the rendering path on this device. It does not identify a particular LLVM instruction or establish a failure on every ARM64 device.

同一个客体环境中，默认终端在首帧初始化后收到非法指令信号，退出码为 132。指定 llvmpipe 时只写入第一条标记。改用 softpipe 后两条标记均写入，退出码为 0。复测定位到本机的渲染路径，尚未定位到具体指令。

Run in a disposable test session with a working Wayland display. The packaged binary is called directly to bypass the new launcher.

```sh
for driver in llvmpipe softpipe
do
  marker=$(mktemp)
  GALLIUM_DRIVER="$driver" timeout 10 /usr/bin/alacritty -vv -e /bin/bash -c \
    'echo launched > "$1"; sleep 3; echo completed >> "$1"' _ "$marker"
  echo "$driver exit=$?"
  cat "$marker"
  rm "$marker"
done
```

The [launcher](../../core/bin/alacritty) defaults to softpipe under PRoot, including legacy sessions without a runtime marker. It preserves explicit driver overrides and leaves chroot alone. Its child processes can inherit the choice. For a one-off command that needs the system default, use `env -u GALLIUM_DRIVER command` when the launcher supplied the setting. Rendering performance was not benchmarked.

[终端启动器](../../core/bin/alacritty)只给 PRoot 下的 Alacritty 设置默认渲染器，保留用户指定的驱动。终端的子进程可能继承该设置。未测试渲染性能。

## Desktop update / 桌面组件升级

The first isolated run used the v1.0.5 acceptance APK and the image's own updater. It checked the local [candidate source](https://github.com/Audrey-cn/omarchy-android/commit/12027b02358b1dc6eb50d08377a145686f111ff4) through the catalog hash and upgraded 1.0.0 to 1.0.31. After the theme restore, searching `alacritty` in the grid and pressing Enter left one Alacritty window in **12/12** Sway tree samples taken about a second apart. The earlier release run sampled Android processes, so the two counts measure different things.

第一次独立复测沿用 v1.0.5 验收包，通过镜像内置更新器校验本地候选包并从 1.0.0 升到 1.0.31。恢复主题后，在应用网格搜索 `alacritty` 并回车。约每秒采样一次 Sway 窗口树，12 次都看到终端窗口。首测看的是 Android 进程，两个数字不宜直接比较。

| In the terminal / 终端内执行 | Observed / 结果 |
| --- | --- |
| `cat /etc/os-release` | Ubuntu 24.04 LTS, noble |
| `omarchy-component-update status --json` | `installed_version=1.0.31`, `recovery_available=true` |
| `command -v omarchy-pocket-server` | `/usr/local/bin/omarchy-pocket-server` |

The Tokyo Night theme had no wallpaper directory or cached wallpaper. The [theme engine](../../core/bin/omarchy-theme-engine.py) generated a 1920 × 1080 PNG from the palette. Relaunching the app restored one swaybg process with the same PNG hash and modification time. No SSH, VNC, VPN, screen-lock or power test was involved.

Tokyo Night 无背景图目录，首次启动也无背景缓存。[主题引擎](../../core/bin/omarchy-theme-engine.py)根据调色板生成了 1920 × 1080 背景。关闭再启动验收包，仍有一个 swaybg 进程，文件哈希和修改时间均未变化。命令路径只证明工具存在，本轮未验证远程访问、锁屏或功耗。

## Download and import / 下载与导入

The [Android build](https://github.com/Audrey-cn/omarchy-android/actions/runs/49540676861) for [135cde4](https://github.com/Audrey-cn/omarchy-android/commit/135cde44b21b22f7a5c320cb1a3b5757c8908783) was installed in a fresh acceptance profile. With GitHub direct and the same image selected throughout, we paused in the UI, stopped only the test app, reopened it, continued the transfer and paused again. Each partial file matched the same number of bytes from the verified official archive.

使用全新验收环境，固定 GitHub 直连与 `6c8d51b24f4c`，在界面暂停，停止并重开验收应用，再继续下载并暂停。两次文件来自同一个断点，文件标识和校验标记均未更换。每次取官方镜像相同长度的前缀核对 SHA-256。

| Checkpoint / 检查点 | Bytes / 字节 | SHA-256 |
| --- | ---: | --- |
| Pause and reopen / 暂停及重开 | 676,676 | `b88ab33a2ed703cd8420f46e44b5fb313591eaadb2974aa3a17fa75186090e7f` |
| Resume and pause / 继续后再暂停 | 1,142,603 | `0053d92f7b03d8bfe81f680925f514265229f38556fc3636543b2ebad19f1ac4` |

This tests a same-source resume. The remaining bytes were supplied by a verified local archive. No complete online download or cross-mirror resume is claimed. [HTTP regression tests](../../apps/android/app/src/test/java/com/fct/tc4/install/ResumableImageDownloaderTest.kt) also cover interrupted bodies and rejected byte ranges. They cannot determine the cause of the earlier release run's progress reset.

本次验证了同源续传。完整安装使用本地归档，未测完 933,708,481 字节的在线传输。不同来源可能需要重新下载。[换源与缓存测试](../../apps/android/app/src/test/java/com/fct/tc4/install/DownloadMirrorTransferTest.kt)覆盖可控条件下的失败场景，无法据此断定首测进度归零的具体原因。

## Side-by-side input / 并排验收

The release and test apps have separate private directories, but both originally tried to bind the same loopback port. One test bridge logged `EADDRINUSE`. The APK now passes its identity when the guest starts. The updated guest and the test overlay use port 18902 for the acceptance variant. Production still uses 18901. Pair the new test APK with the [matching desktop build](https://github.com/Audrey-cn/omarchy-android/actions/runs/49540691122) and restart the test app before testing the keyboard. A legacy desktop listens on the release port. The new test overlay will not send input there.

正式版和验收包的私有目录各自独立，但原先会争用同一个本机端口，验收环境记录到地址占用错误。现在启动时传入实际 APK 身份，验收包与配套桌面组件使用 18902，正式版仍用 18901。旧组件只监听原端口。并排验收时请先在测试环境升级配套桌面组件并重启，验收包不会向正式版端口回退。

The second fresh guest was upgraded with the CI-built desktop package. After restarting the acceptance app, the guest reported `1.0.5.acceptance` and the bridge listened on 18902. Double-tapping the right handle and selecting **Terminal** opened Alacritty. The three commands above returned the same results. This capture is the default workspace after the component update, taken inside Sway using `grim -s .75`.

第二次全新安装后，在隔离环境使用 CI 桌面组件升级。重启后确认实际包版本与验收通道。双击右侧手柄，点「终端」进入 Alacritty，三条命令再次执行成功。下图由 Sway 内的 `grim -s .75` 采集，仅包含升级后的默认工作区。

![Tokyo Night on the Redmi after the candidate upgrade / 候选组件升级后默认桌面](evidence/note12turbo-candidate-20261215.png)

## Rollback / 回退

An extra rollback exposed a bug in the first CI candidate. Starting the input bridge created Python bytecode in the managed package tree and recovery correctly rejected the untracked file. That one generated cache file was moved aside in the disposable guest to recover the test setup. The [corrected build](https://github.com/Audrey-cn/omarchy-android/actions/runs/49542789773) prevents the write and keeps the integrity checks intact. Both candidates use the test label 1.0.31. Use the hash in the [test record](evidence/note12turbo-repairs-20261215.json) to distinguish them.

首次 CI 候选包在启动输入桥时写入 Python 缓存，更新器发现多出文件后拒绝回退。仅在隔离测试环境暂存这一个缓存文件，恢复基线。修正版从源头阻止缓存写入，保持原校验规则。两版候选组件均标为 1.0.31，请用[脱敏实测记录](evidence/note12turbo-repairs-20261215.json)中的 SHA-256 区分。

| Isolated test / 隔离复测 | Result / 观察结果 |
| --- | --- |
| 1.0.0 → [1.0.30](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-v1.0.30) → 1.0.0 | Verified the package versions and four file hashes after upgrade and recovery. / 升级与回退后核验了版本和四项文件哈希。 |
| 1.0.0 → [corrected 1.0.31](https://github.com/Audrey-cn/omarchy-android/commit/a1aa28916106d58a0dee5e50c197822dbbeaae1d) → 1.0.0 | Restarted the test app, used **Terminal** again, then recovered with no manual cleanup. / 重启验收应用，再次通过悬浮键盘打开终端，执行上述三条命令后直接回退成功。 |

The four files were `~/.bashrc`, `~/.config/sway/config`, and `theme.name` and `background.png` under `~/.local/state/omarchy/current/`. Their SHA-256 hashes matched across the two transactions. This covers those files in the fresh test profile only. / 四项哈希均一致，验证范围仅限这套全新环境中的四个文件。
