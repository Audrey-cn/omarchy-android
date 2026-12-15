# Omarchy Android · Two-device test / 双机验收

2026-12-15 · UTC+8 · ARM64 · PRoot · [JSON](evidence/two-device-20261215.json) · [Download samples / 下载采样 CSV](evidence/redmi-online-20261215.csv) · [v1.0.5 first launch / 正式版首测](device-evidence.md)

**Both phones reached Sway.** The Redmi finished a full in-app download through a USB relay. The Android 17 phone imported the same archive locally. Both ran terminal commands after an explicit desktop update. A [separate USB SSH test](#usb-ssh) on the later APK succeeded with Android 15 locked and asleep for 623 seconds.

**两台手机都进入了 Sway。** Redmi 通过 USB 代理在应用内完成整包下载，Android 17 手机本地导入同一镜像。两台都在手动升级桌面组件后执行了终端命令。另用新版验收包在 Android 15 测试，锁定并熄屏 623 秒后[经 USB 新建 SSH 连接成功](#usb-ssh)。

| Device / 设备 | Fresh installation / 全新安装 | After desktop update / 升级桌面后 |
| --- | --- | --- |
| Redmi Note 12 Turbo · 23049RAD8C · Android 15 / API 35 | GitHub HTTPS via USB · `COMPLETE` by 21:08:12 · 经 USB 代理下载并自动安装 | Sway, Waybar, swaybg, Alacritty (softpipe) · 2 fresh SSH connections while awake / 亮屏新建连接两次 |
| 25102RKBEC · Android 17 / API 37 | Local file picker · `COMPLETE` by 21:05:10 · 本地导入，手动关闭系统页面大小兼容性提示 / page-size warning dismissed | Sway, Waybar, swaybg, Alacritty (softpipe) · 6 short driver probes / 六次短启动测试 |

## First build and procedure / 首轮构建与复测方法

1. Start with an empty private guest in the [isolated APK at 135cde4](https://github.com/Audrey-cn/omarchy-android/actions/runs/49540676861). Keep the installed release separate. Select [desktop-ubuntu24-6c8d51b24f4c](initial-desktop-20261215.md). Verify the archive against the digest below and compare the guest image marker after installation.
2. Start the desktop. The image reports desktop package `1.0.0`. Use the guest updater with the [1.0.31 candidate](https://github.com/Audrey-cn/omarchy-android/actions/runs/49542789773) and its verified catalog. Restart the test app. See the [earlier upgrade and recovery checks](first-boot-repairs.md).
3. Check the Sway session, Waybar and wallpaper process. Open Alacritty in Sway, verify that its window has focus, then run the three commands below. Both terminals showed Ubuntu 24.04 LTS, installed desktop `1.0.31` and `/usr/local/bin/omarchy-pocket-server`. Checking the executable path does not start a service.

在独立包的空白环境中选择同一镜像，按下方摘要核对文件，再核对安装标记。初装组件为 `1.0.0`。通过客体更新器校验本地候选目录的清单并安装 `1.0.31`，重启验收应用，检查顶栏与壁纸进程。确认 Sway 中的 Alacritty 窗口获得焦点后执行下列命令。两台均显示 Ubuntu 24.04 LTS、已安装组件 `1.0.31` 和启动器路径。这里仅检查了启动器的位置。

```sh
cat /etc/os-release
omarchy-component-update status --json
command -v omarchy-pocket-server
```

| File / 文件 | SHA-256 |
| --- | --- |
| Acceptance APK / 真机验收包 | `0bdd1694fa723ab318d6d9412f74071b58918c360282e55a7e35375f878218aa` |
| Archive / 镜像 · 933,708,481 bytes | `9702d76bfb57b78978be256015e8416c4ee4db63df543323c6074733cf77b29c` |
| Desktop / 桌面组件 1.0.31 | `21346e71eac1f3624024b26f68ad57b46efc82f52ca07eae7f4e0cb9608dd92a` |

## Download path / 下载路径

The accelerated route was paused at 2,924,495 bytes. Switching to GitHub showed 0 B. The transfer restarted with the [acceptance-only proxy](../../apps/android/app/src/acceptance/java/com/fct/tc4/acceptance/AcceptanceApplication.kt) enabled. A temporary USB reverse mapping carried HTTPS CONNECT requests for the listed GitHub hosts to the host computer. TLS stayed end to end. No archive was imported on the Redmi.

The CSV records separate checkpoint, partial-file and finished-archive sizes. At 21:07:47 the partial file had reached 933,708,481 bytes. The installer moved the file, the on-device SHA-256 matched during extraction, and the final sample contained the install marker. These are observation times. An uninterrupted direct download and full accelerated download remain unverified.

加速线路在 2,924,495 字节处暂停。切到 GitHub 后显示 0 B，重新下载。验收包通过 USB 临时转发，仅代理清单内 GitHub 域名的 HTTPS 连接，未解密或替换镜像。CSV 分列记录已保存的断点、临时文件和完整包大小。21:07:47 已观测到完整字节数，解压期间在手机上核对 SHA-256，最后一条采样可见安装标记。未使用本地导入，也未跑完无代理直连或加速线路。

<details>
<summary>Check the CSV from the repository root / 在仓库根目录核对采样文件</summary>

```sh
python3 - <<'PYTHON'
import csv, hashlib, json
from pathlib import Path

folder = Path("docs/reports/evidence")
report = json.loads((folder / "two-device-20261215.json").read_text())
redmi = report["devices"][0]
log = folder / redmi["download_csv"]
assert hashlib.sha256(log.read_bytes()).hexdigest() == redmi["download_csv_sha256"]
with log.open() as f:
    rows = list(csv.DictReader(f))
assert all(row["has_import_uri"] == "0" for row in rows)
for key in ("part_bytes", "archive_bytes"):
    assert max(int(row[key]) for row in rows) == report["image"]["bytes"]
assert rows[-1]["phase"] == "COMPLETE" and rows[-1]["has_install_marker"] == "1"
print(len(rows), rows[-1]["timestamp_utc_plus_8"])
PYTHON
```

</details>

## Terminal startup / 终端启动

On Android 17 both renderers completed three short launches of the distribution binary. The median time logged at “Initialisation complete” was 0.130 s for llvmpipe and 0.151 s for softpipe. Each probe used a brief shell sleep. The [Redmi failure](first-boot-repairs.md) used a different probe. These samples measure neither sustained rendering nor graphics in child applications.

Android 17 上两个驱动各启动三次，均正常退出。下列测试绕过启动器，记录 Alacritty 自报初始化时间。六次样本的顺序和原值见 JSON。此前 Redmi 上的非法指令退出未在第二台的短测试中出现。两轮负载不同，无法据此评价长期稳定性或子应用图形性能。

```sh
for driver in llvmpipe softpipe softpipe llvmpipe llvmpipe softpipe
do
  GALLIUM_DRIVER="$driver" timeout 9 /usr/bin/alacritty -vv -e /bin/sh -c 'sleep .7'
  echo "$driver exit=$?"
done
```

## First build, awake control / 首轮亮屏对照

Before the first connection, Sway IPC was unavailable and the Redmi showed a Signal 9 screen while awake. Restarting the acceptance app restored the desktop. The cause is unknown. A temporary guest SSH server then listened only on loopback. Two separate USB forwards and fresh public-key sessions returned the forced identity command successfully at 21:11:44 and 21:23:48. Both checks began and ended with the device awake and unlocked. We did not monitor the full interval.

Redmi 在第一次连接前出现一次 Signal 9 提示，Sway 控制接口不可用。重启验收包后恢复，原因待查。本次 SSH 只在客体本机监听，使用一次性密钥和固定的身份查询命令。两次新连接的结果相隔 12 分 04 秒，连接前后均为亮屏、未锁定。未连续监测中间时段。这两次连接没有覆盖锁屏。

Both test packages, imported archive, SSH process, keys, proxy and USB mappings were removed. Both release installs remained at version code 105.

已移除两台的验收包、临时镜像、SSH 测试进程与密钥、代理和 USB 映射。两台原有正式版仍为版本码 105。

## Build 9737714 / 后续构建 9737714

The [later build at 9737714](https://github.com/Audrey-cn/omarchy-android/actions/runs/49549275771) clarifies when a paused download must restart. It also includes the [matched PRoot executable and loaders](../../runtime/proot-omarchy/README.md). APK signature and ZIP alignment checks passed on both CI variants. The [strict ELF check](../../scripts/check-native-alignment.py) counted 27/31 aligned libraries in the tested APK and 30/31 in each later APK. It still exits with status 1 on the legacy Tiny ARM32 loader. CI warns only for that exact path and SHA-256.

同一后续构建的两个 APK 都修改了无可用断点时的提示，替换了配套的 Omarchy PRoot 主程序和两个加载器。APK 签名与 ZIP 对齐检查通过。严格检查中，满足 16 KiB 要求的 ELF 从真机验收包的 27/31 增至两份新包各 30/31。旧版 Tiny 的 ARM32 加载器仍为 4 KiB 对齐。CI 只对指定路径和摘要的这一个文件保留告警。可用下面的命令复查。

```sh
python3 scripts/check-native-alignment.py app-acceptance.apk app-release.apk
```

Both phones reported 4096 from `getconf PAGE_SIZE`. The later acceptance APK ran only on the Android 15 phone. The Android 17 warning remains unexplained. [Android page-size testing](https://developer.android.com/guide/practices/page-sizes) still requires separate runtime validation.

两台的实际页大小均为 4096 字节。新验收包只在 Android 15 手机上复测。Android 17 系统提示的具体成因和是否消失仍待确认。还需在 16 KiB 环境运行，另测正式打包版本、预装修复的全新镜像以及新版下载提示。

## USB SSH

**Redmi Note 12 Turbo · Android 15 · 4 KiB · acceptance APK** `bb0cac4b2f21c78aba536e2c7f2c362aa543f080432de0b3607afd7ee27a2655`

For this run we installed the newer acceptance APK with an empty app data directory, imported the same verified image locally and updated the desktop from `1.0.0` to `1.0.31`. Sway and Waybar started before the update. After restart, swaybg also ran. A test-only SSH server listened on loopback and allowed a single identity command, `id -un`. Each check used a new ADB forward and a new SSH client with a pinned host key. We closed both before the next check.

在同一台 Redmi 的新验收环境中，本地导入同一份已校验镜像，手动升级桌面组件，重启后检查 Sway、Waybar 和 swaybg。临时 SSH 服务只监听本机，使用一次性密钥，仅允许执行 `id -un`。每次通过 USB 新建转发，核验服务器密钥，连接结束后关闭会话并移除该次转发。

| State before and after / 连接前后 | Result time / 结果时间 (UTC+8) | Fresh login and command / 新连接与命令 | Client elapsed / 客户端耗时 |
| --- | --- | --- | --- |
| Awake / 亮屏 | 21:34:19 | Exit 0, expected identity / 身份匹配 | 0.48 s |
| Locked and asleep / 锁定且熄屏 | 21:45:23 | Exit 0, expected identity / 身份匹配 | 0.39 s |
| Manually unlocked / 手动解锁 | 21:46:35 | Exit 0, expected identity / 身份匹配 | 0.27 s |

The phone reported external power in all three samples. We confirmed sleep at 21:35:02 and left the device unpolled for 602 seconds. A cross-process clock check then failed before the first reconnect attempt. We verified elapsed time with the original timer and Android’s sleep and wake records. The last sleep and wake timestamps were unchanged and Android reported **623.344 seconds since sleep** before the fresh connection. The result covers one session on a plugged-in phone. The measured times include client setup and command execution.

三次采样均显示接电。21:35:02 确认锁屏熄屏后，连续 602 秒未轮询手机。随后脚本跨进程比对计时器失败，尚未建立转发或发出 SSH 请求。复核原进程计时结果和手机记录时，最近一次休眠和唤醒的时间戳都没有变化。连接前手机自报已熄屏 **623.344 秒**。表中耗时包括客户端启动和命令执行。

This single USB test leaves network reachability, the Pocket Server launcher, VNC, overnight availability and wall power unmeasured. The test package, temporary archive, listener, keys and mappings were removed. The release remained installed.

本次 USB 连接无法说明局域网或远程访问、正式启动器、VNC、整夜在线及插座功耗的表现。验收包、临时镜像、测试服务、密钥与转发均已清理，原正式版保留。
