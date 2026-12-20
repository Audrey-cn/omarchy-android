# Community device and lock-screen testing / 社区机型与锁屏测试

[Device compatibility #9](https://github.com/Audrey-cn/omarchy-android/issues/9) · [Lock-screen reconnect #10](https://github.com/Audrey-cn/omarchy-android/issues/10) · [Device report form](https://github.com/Audrey-cn/omarchy-android/issues/new?template=device_report.yml)

## English

An existing installation is enough. One useful report records the exact device and software combination, one terminal restart, and optionally one independent 10-minute lock-screen trial. Longer trials, other network paths and failed attempts are welcome too.

### 1. Record the test environment

- Exact device model, Android version/API and vendor ROM/build, root status, and route (bundled rootless app, external Termux PRoot, or root chroot).
- APK version/build (release or acceptance), image ID if known, desktop version, and installation method (existing install, fresh download, offline import or upgrade). In the Ubuntu terminal, `omarchy-component-update status --json` can show the installed desktop version. Skip unknown values.
- For server tests, record the real launcher/service used, SSH/VNC implementation, network path (USB forwarding, Wi-Fi LAN, VPN/Tailscale, or a private-IP route through a client VPN), battery policy, charger and starting/ending charge. Record whether the phone uses a secure lock or a non-secure keyguard, and whether a debugger remained attached. Record whether an existing wake lock was active, if known.

Use the same environment throughout each trial. Do not reinstall, clear data, change battery restrictions or expose ports to the internet merely to perform a test. Treat a separate configuration as a separate trial.

### 2. Desktop compatibility (Issue #9)

| Check | Pass criterion |
| --- | --- |
| Desktop start | Desktop and usable app grid are visible. Record startup errors, missing background or page-size warnings separately. |
| Terminal | Open Alacritty from the app grid. Run `printf 'OMARCHY_TEST_OK\n'; pwd` in an empty shell and verify the marker and a directory are displayed. Redact personal paths. |
| Desktop restart | Save any work, close the test terminal, and use the normal Stop Desktop/Start Desktop controls. Reopen Alacritty and repeat the same command. Record whether manual recovery was needed. |
| Optional | Report display, rotation, touch, IME, peripherals, browser and audio separately. Only mark a feature that you actually exercised. |

If restarting a working desktop would interrupt another task, record restart as NOT TESTED. An open terminal window by itself does not establish command execution.

### 3. Background and locked reconnect (Issue #10)

Follow the [server setup guide](always-on-home-server.md#english) if you have already configured SSH or VNC. Use a trusted client and existing credentials. Keep VNC on loopback and tunnel it over SSH where supported; verify the SSH host key. Do not disable authentication. If no service is configured, mark it NOT TESTED.

1. **Awake control.** With the phone awake, establish a new SSH session from the second device and run `id -un; printf 'OMARCHY_SSH_OK\n'`. Confirm the expected identity and marker. If using VNC, open a fresh tunnel and viewer, authenticate, check that the expected desktop is visible, and type `printf 'OMARCHY_VNC_OK\n'` into an empty guest terminal. Confirm the output. Close SSH, viewer and tunnel entirely. Leave the server and desktop running.
2. **Idle trial.** Lock the phone, confirm display off and note the time. Start a standalone timer on the client. Wait at least 600 seconds without polling the phone, keeping a live session, sending pings, or touching the phone. Keep the power and network connection unchanged. A USB route usually supplies power and is a distinct case from Wi-Fi on battery. Disconnect any wireless ADB transport used for setup before starting the timer, if possible. A phone with a non-secure keyguard should be reported as screen-off/non-secure keyguard.
3. **Fresh connection while locked.** Before waking the phone, repeat the same fresh SSH or VNC check. For OpenSSH, disable connection reuse with the command below. Record connection/command time and the stage where any failure occurred. Confirm the phone is still locked and off after the attempt. When ADB is available after the attempt, the unchanged last wake/sleep timestamps and keyguard state can corroborate the interval without waking the device. If testing multiple services, use a separate full idle interval for each so the first reconnect cannot influence the second. VNC over SSH includes a new tunnel as part of its trial.
4. **Recovery control.** If the locked attempt fails, have the owner unlock the phone and repeat the same probe without restarting the server first. Record whether unlock alone helped; if additional recovery is needed, record its exact steps. If the device woke during the locked attempt, report that separately and run a fresh interval before claiming a locked pass.
5. For one hour or overnight, repeat with a separate idle interval. Report actual elapsed seconds. A fresh connection after one interval establishes reachability at that time; continuous availability, process survival throughout the entire interval, Android Doze state and power usage require separate evidence.

Example SSH probe, using the SSH configuration or verified host, port and user already used for the awake test. Replace the placeholders locally. Authentication prompts are handled by the tester, and no credentials belong in a report.

```sh
ssh -S none -o ControlMaster=no -o ConnectTimeout=10 -p PORT USER@HOST \
  'id -un; printf "OMARCHY_SSH_OK\n"'
```

Use a bounded client attempt (for example, cancel after 30 seconds if authentication or the command hangs). Record timeout separately from authentication or command failure. For a fresh VNC tunnel, close previous tunnels first, use a free local port and the correct existing remote port, and connect the viewer only after the tunnel is ready. A TCP/RFB handshake is evidence of reachability only.

### 4. Report format

Use PASS, FAIL or NOT TESTED for individual observations. Use NOT TESTED for a locked interval that was interrupted, did not reach its planned duration, or lost its baseline; explain the reason. An awake baseline failure should be reported as a failure of that baseline rather than as a locked regression. Keep the report free of serial numbers, IPs, account names, keys, passwords, tokens and personal screenshots.

Copy this template into the device report form. Include the link in #9 and/or #10. If a report already exists for the same model, comment there with a new row for the tested combination instead of filing a duplicate.

```text
Date / tester:
Device / Android API / ROM:
Root status / runtime route:
APK type and version / image ID / desktop version:
Install method:
Desktop start / terminal command / restart / terminal after restart:
Warnings, recovery, optional feature results:

Trial (one per service, network, power and idle duration):
Service and launcher / network path / power and battery policy:
Awake control (SSH command OR VNC auth / frame / input):
Keyguard security / screen-off confirmed at start and end / debugger state:
Idle target / actual seconds / no probes during idle:
Fresh locked SSH transport / authentication / command:
Fresh locked VNC transport / authentication / visible desktop / input:
Client elapsed seconds / error stage:
After unlock (without restart) / further recovery:
Evidence (redacted):
```

## 简体中文

已有安装即可参与，优先测试当前实际使用的版本。一次有用的报告至少包含准确的机型和软件组合、一次终端启动与重启后测试，可选一次独立的 10 分钟锁屏实验。

1. **环境记录。** 写下完整型号、Android/API、厂商 ROM、Root 状态、运行路线、一体包或验收包版本、镜像 ID、桌面版本和安装方式。服务器实验再记录启动器、网络（USB、局域网或 VPN）、电池策略、是否接电、起止电量和已知唤醒锁情况。注明是否为有认证的锁屏、是否连接调试器，以及客户端是否通过 VPN 路由访问私有 IP。不必为了测试重装、清空桌面或修改系统设置。
2. **兼容性。** 打开桌面和应用网格，从网格启动 Alacritty，在空终端执行 `printf 'OMARCHY_TEST_OK\n'; pwd`，确认标记和目录出现。保存正在进行的工作后使用普通停止/启动桌面入口，重新打开终端并执行同一命令。记录黑屏、页面大小警告、手动恢复等情况。个人路径须脱敏。无法安全重启时标记 NOT TESTED。
3. **亮屏对照。** 按[服务器指南](always-on-home-server.md#简体中文)使用已经配置的服务，使 SSH 成功认证、执行 `id -un` 和输出标记。VNC 则分别核对认证、桌面可见和空终端输入后的标记输出。关闭客户端、隧道和所有测试连接，保持服务与桌面运行。
4. **无干扰静置。** 锁定并熄屏，在另一台设备计时，至少 600 秒不接触手机、不轮询、不保持旧 SSH/VNC 连接。保持网络和供电不变。USB 转发、Wi-Fi、电池以及 VPN 是独立工况。若使用无线 ADB 做准备，尽可能在开始计时前断开调试连接。无安全锁的手机应明确标为熄屏且显示非安全锁屏。
5. **锁屏新建连接。** 未唤醒手机之前使用上文 SSH 命令或新建的 SSH 隧道及 VNC 客户端重复测试。分别记录传输、认证、命令或显示、交互阶段是否通过和耗时。确认尝试后仍锁屏熄屏。SSH 与 VNC 分别静置一轮，避免前一次重连干扰后一次。登录握手成功不代表远程操作成功。
6. **失败恢复。** 如锁屏尝试失败，先由机主手动解锁，按原配置重试，不先重启服务；仍失败则描述进一步恢复操作。发生中途唤醒或未满足静置时长的实验应写 NOT TESTED 并说明原因。延长至 1 小时或整夜时需要单独计时，10 分钟结果只说明该时刻可以重连。

请使用上方模板，逐项填写 PASS（通过）、FAIL（失败）或 NOT TESTED（未测），并清除地址、账户名、序列号、令牌、密钥、密码和个人画面。[提交设备报告](https://github.com/Audrey-cn/omarchy-android/issues/new?template=device_report.yml)，并在 #9 或 #10 中附报告链接。同一型号的其他软件组合可直接补充到已有报告下。

## Evidence matrix / 实测证据矩阵

Each reference row describes the exact tested combination. Earlier acceptance builds remain distinct from released apps and new community reports. / 以下记录分别对应实际测试的软件组合，历史验收包和正式版及新提交分别记录。

| Model / Android | APK / route / desktop | Terminal | Terminal after restart | Fresh locked SSH | Fresh locked VNC | Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| Redmi Note 12 Turbo / 15 | v1.0.6 release / bundled PRoot / 1.0.35 | PASS | PASS | PASS (private network via client tunnel, battery, 605 s, non-secure keyguard) | NOT TESTED | [Dec 20 test](reports/two-device-20261220.md) |
| 25102RKBEC / 17 | v1.0.5 release / bundled PRoot / 1.0.30 | PASS | PASS | NOT TESTED (awake inbound TCP baseline failed) | NOT TESTED | [Dec 20 test](reports/two-device-20261220.md) |
| Redmi Note 12 Turbo / 15 | v1.0.5 release / bundled PRoot / initial image | FAIL | NOT TESTED | NOT TESTED | NOT TESTED | [Initial release test](reports/device-evidence.md) |
| Redmi Note 12 Turbo / 15 | Acceptance 135cde4 / bundled PRoot / 1.0.31 | PASS | NOT TESTED | NOT TESTED | NOT TESTED | [Dec 15 device test](reports/two-device-20261215.md) |
| 25102RKBEC / 17 | Acceptance 135cde4 / bundled PRoot / 1.0.31 | PASS | NOT TESTED | NOT TESTED | NOT TESTED | [Dec 15 device test](reports/two-device-20261215.md), 4 KiB device with warning |
| Redmi Note 12 Turbo / 15 | Acceptance 9737714 / bundled PRoot / 1.0.31 | NOT TESTED | NOT TESTED | PASS (USB, plugged in, 623 s, temporary loopback SSH) | NOT TESTED | [Dec 15 USB SSH test](reports/two-device-20261215.md#usb-ssh) |

New rows belong to the reported device/build/route and must link to redacted evidence. Keep independent operator reports separate; do not combine results from different builds into a single PASS. / 新记录按机型、构建和路线分别增加，保留证据链接，来自不同构建的结果不得合并为通过。
