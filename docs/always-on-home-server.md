# Always-On Pocket Server · 常驻口袋服务器

[English](#english) · [简体中文](#简体中文)

## English

[Oria companion settings](https://github.com/Audrey-cn/Oria/blob/master/docs/guides/android-omarchy-bot-computer.md) · [Device evidence](reports/device-evidence.md) · [Which image includes the launcher?](reports/initial-desktop-20261215.md#english)

Run SSH jobs on an ARM64 phone or tablet while it stays reachable. **About 3 W at the wall** is a planning estimate under light load. No power trace or uptime guarantee accompanies that figure. [Test reconnection and measure your setup](#lock-screen-test) before relying on it.

### Choose where SSH should land

| Target | Run on the phone | What the client reaches |
| --- | --- | --- |
| [Rootless app](initial-install.md#english) or [root chroot](root-chroot.md) | Open a terminal in the running Ubuntu desktop. Run `command -v omarchy-pocket-server`, then `omarchy-pocket-server --once`. | Ubuntu. Optional WayVNC shares this Sway desktop. |
| Separate Termux host | In a repository checkout in Termux's private home, run `./scripts/home-server-mode.sh --once`. | Termux. Optional TigerVNC creates another display, `:1`. An installed Termux PRoot can be entered with `proot-distro login ubuntu`. The app guest is separate. |

`--once`, `--check` and `--dry-run` print status only. They start no services and take no wake lock. If the command is missing in Ubuntu, check `omarchy-component-update status --json`. The launcher shipped in [desktop-v1.0.28](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-v1.0.28). [Update the component](component-updates.md#english) and use **Install → Service → Tailscale** for missing OpenSSH, WayVNC or Tailscale packages.

Choose one SSH route. The default is OpenSSH on `8022`, reachable via a trusted LAN or the Android Tailscale app. For guest Tailscale SSH on `22`, follow [the separate login steps](#clash--proxy-vpn-coexistence--tailscale-login). **VNC is off by default** on both routes.

### Android / OEM anti-sleep checklist

On Android 14 and later, the active desktop uses a user-visible special-use foreground service; the ongoing desktop notification has a stop action. Android 15 and later restrict background `dataSync` services to a shared six-hour budget per day, so image downloads remain separate from the interactive desktop session. Android and vendor power/process restrictions can still interrupt a session. [Service types](https://developer.android.com/develop/background-work/services/fgs/service-types) · [Foreground service timeouts](https://developer.android.com/develop/background-work/services/fgs/timeout)

- For a plugged-in foreground session, **Developer options → Stay awake** can keep the screen on. Dim it and record the display state. Run the [lock-screen test](#lock-screen-test) separately with the display off. [Android developer options](https://developer.android.com/studio/debug/dev-options)
- If your ROM restricts background activity, check **Recents** locking, battery optimization, notifications and auto-start for the host you chose (Omarchy Android or Termux), any external X11 app and the Android Tailscale app if used. Recheck after ROM updates.
- If processes keep disappearing on **Android 12+**, review phantom process restrictions. The following optional changes affect the whole device. Check the existing value before changing it. Some ROMs provide **Developer options → Disable child process restrictions**. On supported Android 12L/13 and later builds the ADB equivalent is

  ```bash
  adb shell settings put global settings_enable_monitor_phantom_procs false
  ```

  For Android 12.0, the older cap can be raised with `adb shell device_config put activity_manager max_phantom_processes 2147483647`. It can be reset by the OS and does not remove every process-kill condition. These manual settings affect the whole device. Use USB debugging on a trusted computer, then turn debugging off. Verify the result by leaving the device idle and reconnecting from a second device. [Termux discussion and Android version references](https://github.com/termux/termux-app/issues/4388)

### Power and battery health

Use an OEM-supported **80% charge limit** or **bypass charging** where available. If you use a smart plug instead, set a schedule based on the device's measured drain and leave enough reserve for outages. Check whether turning the plug off also lets the screen sleep. Keep the device ventilated and use a compatible charger and cable. Take a swollen, damaged or unusually hot device out of service. [Charge limits](https://www.samsung.com/us/support/troubleshoot/TSG10013504/) · [Battery safety](https://www.samsung.com/hk_en/support/mobile-devices/how-do-i-ensure-that-my-samsung-mobile-device-is-powered-by-safe-batteries/)

### Tailscale and Termux setup

1. For a local test, use a trusted LAN. For a tailnet connection, install the [Tailscale Android app](https://tailscale.com/docs/install/android), approve the VPN prompt, join the same tailnet as the client and allow the selected SSH port in your policy. No router port forwarding is required. OpenSSH follows the device's SSH bind settings. Setting `TAILSCALE_IP` only changes the displayed address and does not restrict LAN access.
2. In the **target account** (Ubuntu or Termux), add the client's **public key** as its own line in `~/.ssh/authorized_keys`. Set directory mode `700` and file mode `600`. Keep the private key on the client. If Termux lacks `sshd`, run `pkg install openssh`.
3. A new OpenSSH listener requires public-key authentication. In Ubuntu the launcher generates missing host keys when none exist. A detected SSH listener on this port keeps its original authentication settings and may belong to another environment on the phone. Check the account and host fingerprint, or pick an unused port with `--ssh-port PORT`.

### Start the server and connect from Oria

Run **one** command in the matching terminal and keep it running in the foreground.

| Ubuntu desktop | Termux checkout |
| --- | --- |
| `omarchy-pocket-server` | `./scripts/home-server-mode.sh` |

`--no-screen` disables the periodic redraw while services keep running. Android's Tailscale app runs independently of the Linux CLI. If the address is hidden, use the IPv4 shown by the app or prefix the launch command with `TAILSCALE_IP=100.90.80.70` using your own value.

On the client, replace the example user and IP below with the values for your chosen environment. Verify the host fingerprint against the phone on first connection, then check `id -un` and `pwd`. Use the same verified address, port and username in Oria.

```bash
ssh -p 8022 u0_a123@100.90.80.70
```

### Optional desktop sharing

**Ubuntu** · In `~/.config/wayvnc/config` (or `$XDG_CONFIG_HOME/wayvnc/config`), set `enable_auth=true`, `username`, `password`, `certificate_file` and `private_key_file`. Protect the credentials and use a viewer that supports the configured authentication. From a terminal in the active Sway session, start `omarchy-pocket-server --with-vnc`. For guest Tailscale SSH, use `omarchy-pocket-server --with-tailscale --with-vnc` instead in step 1 of [the login procedure](#clash--proxy-vpn-coexistence--tailscale-login). Stop a previous launcher first. [WayVNC configuration](https://manpages.ubuntu.com/manpages/noble/man1/wayvnc.1.html#configuration)

**Termux** · Stop the earlier launcher, install TigerVNC and set a password. This opens a virtual X display `:1`. Start X apps there with `DISPLAY=:1` in Termux. [Termux X11 packages](https://github.com/termux/x11-packages)

```bash
pkg install x11-repo
pkg install tigervnc
mkdir -p "${XDG_CONFIG_HOME:-$HOME/.config}/tigervnc"
vncpasswd "${XDG_CONFIG_HOME:-$HOME/.config}/tigervnc/passwd"
./scripts/home-server-mode.sh --with-vnc
```

**Client** · Both launchers bind VNC to the phone's `127.0.0.1:5901` by default when enabled. If SSH forwarding is allowed, open this tunnel on the client with your verified SSH user and IP. Use `-p 22` for guest Tailscale SSH. Keep the tunnel open, connect the viewer to the client's `127.0.0.1:5901` and authenticate with the VNC credentials. An `RFB 003.008` greeting only confirms that the tunnel reached a VNC server. Verify authentication, a visible desktop and keyboard input separately.

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:5901:127.0.0.1:5901 -p 8022 u0_a123@100.90.80.70
```

If the phone uses `--vnc-port PORT`, change the forwarding destination port. If the client port is taken, use a free local port and enter that port in the viewer. [TigerVNC SSH forwarding](https://github.com/TigerVNC/tigervnc/blob/master/unix/vncserver/vncserver%40.service.in)

### Clash / Proxy VPN Coexistence & Tailscale Login

This route runs Tailscale SSH in Ubuntu on port `22`. It skips the launcher's OpenSSH step. Stop the earlier launcher before switching.

Clash or FlClash in VPN mode can intercept LAN traffic or its replies, making inbound LAN SSH or VNC fail. Android allows only one active VPN service per user profile. With `--with-tailscale`, the launcher starts `tailscaled --tun=userspace-networking` even when `/dev/net/tun` exists. The daemon uses regular sockets and leaves the Android VPN slot to Clash or FlClash. Its outbound traffic still needs to reach Tailscale through the active network and proxy rules. [Android VPN service](https://developer.android.com/reference/android/net/VpnService) · [Tailscale userspace networking](https://tailscale.com/docs/concepts/userspace-networking)

1. Run `omarchy-pocket-server --with-tailscale` in the Ubuntu guest and leave it running. Add `--with-vnc` only after configuring [desktop sharing](#optional-desktop-sharing). Use a second shell in the same guest for login. If chroot has a private `/run`, launch with `omarchy-pocket-server --with-tailscale --no-screen &` in an interactive shell and log in there. The socket is `/run/tailscale/tailscaled.sock` and state is kept at `/var/lib/tailscale/tailscaled.state`.
2. Run `tailscale --socket=/run/tailscale/tailscaled.sock up --ssh` from a shell that can see the socket. If you use a Termux build that supports Tailscale SSH, copy the displayed command, which uses a socket under `$PREFIX`.
3. On first login, the CLI prints a one-click `https://login.tailscale.com/a/...` URL and waits for you. If an agent is guiding setup, take over at this prompt. Open the printed link in your browser, sign in to the same tailnet as the Oria client, complete any MFA and approve the device. If your tailnet requires device approval, have an admin approve it. Return to the terminal once the CLI completes. [Tailscale Linux sign-in](https://tailscale.com/docs/install/linux)
4. Run `tailscale --socket=/run/tailscale/tailscaled.sock ip -4` or use the launcher’s address after it refreshes. From a client on the same tailnet, verify `ssh -p 22 USER@TAILSCALE_IP` with the guest username your tailnet policy permits. Tailscale SSH serves port `22` on the tailnet and uses the tailnet’s network and SSH access rules. The standard Termux launcher uses OpenSSH on `8022`. [Tailscale SSH access rules](https://tailscale.com/docs/features/tailscale-ssh)
5. In Oria, open **Settings → Pocket Server → Commands and agent guidance**. Choose **Let Oria guide first-time SSH setup** and provide the verified Tailscale address, port `22` and guest username. After connecting, the guide can identify Omarchy from the remote shell. Oria’s host probe recognizes Omarchy markers and selects direct SSH/VNC when it detects the pocket server. For desktop setup, use **Already connected? Set up desktop and Tailscale**. Keep VNC on loopback and connect through an SSH tunnel if the SSH server and policy allow forwarding.

If `tailscaled` exits with `netlinkrib: permission denied` in PRoot, Android is blocking the Linux binary’s interface discovery. Userspace mode bypasses the TUN device, while the daemon still needs a build that can discover interfaces in that environment. Use a rooted chroot with access to interface information or a Tailscale build that supports both Android’s interface restrictions and Tailscale SSH. [Tailscale interface discovery issue](https://github.com/tailscale/tailscale/issues/17311)

### Stop and restart

Close the viewer and disconnect SSH. Press **Ctrl+C** in the tunnel terminal, then in the foreground launcher on the phone. For a background job, use `jobs` and bring the matching job to the foreground with `fg %N` first. The [launcher](../core/bin/omarchy-pocket-server) stops only processes it started and releases the Termux wake lock if it acquired one. Pre-existing SSH listeners and the Android VPN can remain active. After reboot, reopen the chosen environment, reconnect the VPN if used, run the same launch command and recreate the tunnel manually.

### Lock-screen test

[Redmi field notes](reports/two-device-20261215.md#usb-ssh) cover one plugged-in phone with a local SSH server over USB. Test the network and services you plan to use separately. For repeatable trials, use the [community device and lock-screen protocol](device-compatibility-testing.md#3-background-and-locked-reconnect-issue-10).

1. Record the device, Android/ROM, host, APK or commit, image and component versions, network, charger and battery settings. With the screen on, open a fresh SSH connection and run `id -un`. If testing VNC, verify both login and visible keyboard input. Disconnect the viewer, tunnel and SSH, leaving the launcher running.
2. Lock the phone, check that its screen stays off and wait **10 minutes** on the same network and power source. Without waking the phone, reconnect from the second device and repeat the checks with a new tunnel if needed.
3. [Report the results](https://github.com/Audrey-cn/omarchy-android/issues/new?template=device_report.yml) separately for SSH, VNC authentication and interactive desktop. Mark untested items, the actual interval, any failed step and whether waking the phone was necessary. Remove addresses, credentials and login links. A 10-minute pass covers only that interval.
4. For a power measurement, use a wall meter and a stable charge level. Report energy in Wh divided by elapsed hours, plus workload, screen state, radio, charger and starting/ending battery level. Keep charging and idle readings separate.

## 简体中文

[Oria 副主机设置](https://github.com/Audrey-cn/Oria/blob/master/docs/guides/android-omarchy-bot-computer.md) · [按版本查真机记录](reports/device-evidence.md) · [镜像中的启动器](reports/initial-desktop-20261215.md)

闲置 ARM64 手机或平板可以用来跑 SSH 任务。**插座侧约 3 W** 仅用于轻负载用电估算，目前没有配套的原始功耗记录，也没有全天在线保证。建议先做[锁屏重连测试](#锁屏重连测试)，再实测功耗。

### 先选 SSH 要连接的环境

| 目标 | 在手机上操作 | 客户端连到哪里 |
| --- | --- | --- |
| [免 Root 一体 App](initial-install.md#新用户首次安装) 或 [Root chroot](root-chroot.md) | 在已启动的 Ubuntu 桌面终端执行 `command -v omarchy-pocket-server`，再执行 `omarchy-pocket-server --once`。 | Ubuntu。可选 WayVNC 共享当前 Sway 桌面。 |
| 独立的 Termux 宿主 | 将仓库放在 Termux 私有主目录，在仓库内运行 `./scripts/home-server-mode.sh --once`。 | Termux。可选 TigerVNC 新建 `:1` 显示。若另装了 Termux PRoot，可用 `proot-distro login ubuntu` 进入。APK 的 guest 与它相互独立。 |

`--once`、`--check`、`--dry-run` 只显示状态，不启动服务，也不持有唤醒锁。Ubuntu 中找不到命令时，用 `omarchy-component-update status --json` 检查组件。[desktop-v1.0.28](https://github.com/Audrey-cn/omarchy-android/releases/tag/desktop-v1.0.28) 开始提供此启动器。先[更新桌面组件](component-updates.md)，缺少 OpenSSH、WayVNC 或 Tailscale 时再从「安装 → 服务 → Tailscale」补装。

SSH 选一条路径即可。默认 OpenSSH 用 `8022`，可经可信局域网或 Android 版 Tailscale 连接。若使用 guest 内的 Tailscale SSH，按[单独的登录步骤](#clash--flclash-vpn-共存与-tailscale-登录)连接 `22`。两条路径都**默认关闭 VNC**。

### Android / 厂商系统防休眠清单

Android 14 及以上版本，用户主动启动的桌面会话使用 `specialUse` 前台服务，并提供持续可见的停止入口。Android 15 起后台 `dataSync` 服务每天共享累计六小时的额度，因此镜像下载与持续交互的桌面会话采用不同的服务类型。系统和厂商的电源、进程管理限制仍可能中断会话。[服务类型](https://developer.android.com/develop/background-work/services/fgs/service-types) · [前台服务超时](https://developer.android.com/develop/background-work/services/fgs/timeout)

- 插电前台运行时，可打开「开发者选项 → 充电时保持唤醒」，降低亮度并记录屏幕状态。另行[测试锁屏重连](#锁屏重连测试)时应确认已经熄屏。[Android 开发者选项](https://developer.android.com/studio/debug/dev-options)
- 若系统限制后台活动，检查所用宿主（Omarchy Android 或 Termux）、外部 X11 和 Android 版 Tailscale（如使用）的最近任务锁定、电池优化、通知与自启动设置。系统更新后重新检查。
- **Android 12+** 若频繁回收进程，可检查子进程限制。以下可选设置影响整台设备，改动前请确认原值。部分系统有「开发者选项 → 停用子进程限制」，Android 12L、13 及支持此设置的较新系统也可从电脑运行下列命令。

  ```bash
  adb shell settings put global settings_enable_monitor_phantom_procs false
  ```

  Android 12.0 可用 `adb shell device_config put activity_manager max_phantom_processes 2147483647` 提高子进程上限。系统可能重置上限，且仍可能因其他条件回收进程。这些命令影响整台设备。仅在可信电脑上开启 USB 调试，用完关闭。让设备闲置一段时间，再通过另一台设备重连验证。[Termux 讨论与版本说明](https://github.com/termux/termux-app/issues/4388)

### 电池寿命与长期供电

优先使用厂商提供的 **80% 充电上限**或**旁路充电**。若用智能插座，按实测耗电量安排供电周期并留足停电余量，同时检查断开充电后设备是否进入休眠。保持通风，使用兼容的充电器和线材。出现鼓包、破损或异常发热时，停止使用。[充电上限](https://www.samsung.com/us/support/troubleshoot/TSG10013504/) · [电池安全](https://www.samsung.com/hk_en/support/mobile-devices/how-do-i-ensure-that-my-samsung-mobile-device-is-powered-by-safe-batteries/)

### 配置 Tailscale 和 Termux

1. 本地测试可用可信局域网。若使用 tailnet，安装 [Tailscale Android App](https://tailscale.com/docs/install/android)，同意 VPN 授权，与客户端加入同一个 tailnet，按策略放行选定的 SSH 端口。无需路由器端口转发。OpenSSH 按所在环境的 SSH 配置监听，`TAILSCALE_IP` 只改变显示地址，无法限制局域网访问。
2. 在**实际要登录的账号**（Ubuntu 或 Termux）下，将客户端的 SSH **公钥**单独一行加入 `~/.ssh/authorized_keys`，目录权限设为 `700`、文件权限设为 `600`。私钥留在客户端。若 Termux 中缺少 `sshd`，运行 `pkg install openssh`。
3. 启动器新开的 OpenSSH 服务要求公钥认证。Ubuntu 中没有主机密钥时会自动生成。若指定端口已有 SSH 监听器，会沿用其认证设置，且可能连到手机上的其他环境。请核对账号与主机指纹，或用 `--ssh-port PORT` 改用空闲端口。

### 启动并从 Oria 连接

在对应环境**选一条**命令前台运行，保持终端打开。

| Ubuntu 桌面 | Termux 仓库目录 |
| --- | --- |
| `omarchy-pocket-server` | `./scripts/home-server-mode.sh` |

`--no-screen` 停止周期重绘，服务仍在运行。Android 版 Tailscale 与 Linux CLI 独立运行。若状态屏看不到地址，使用 App 显示的 IPv4，也可在启动命令前加 `TAILSCALE_IP=100.90.80.70`，将示例换为实际地址。

在客户端终端将下例账号和 IP 换成目标环境的实际值。首次连接时核对手机端主机密钥指纹，再运行 `id -un` 和 `pwd` 确认所在环境。Oria 使用同一组已验证的地址、端口和用户名。

```bash
ssh -p 8022 u0_a123@100.90.80.70
```

### 可选的桌面共享

**Ubuntu** · 在 `~/.config/wayvnc/config`（或 `$XDG_CONFIG_HOME/wayvnc/config`）中设置 `enable_auth=true`、`username`、`password`、`certificate_file` 和 `private_key_file`。保护凭据并选择支持对应认证的客户端。先停止之前的启动器，在当前 Sway 会话的终端运行 `omarchy-pocket-server --with-vnc`。若使用 guest 内的 Tailscale SSH，则在[登录步骤](#clash--flclash-vpn-共存与-tailscale-登录)第一步改用 `omarchy-pocket-server --with-tailscale --with-vnc`。[WayVNC 配置参考](https://manpages.ubuntu.com/manpages/noble/man1/wayvnc.1.html#configuration)

**Termux** · 先停止之前的启动器，安装 TigerVNC 并设置密码。它会启动虚拟 X 显示 `:1`，可从 Termux 用 `DISPLAY=:1` 在该显示上启动 X 应用。[Termux X11 软件包](https://github.com/termux/x11-packages)

```bash
pkg install x11-repo
pkg install tigervnc
mkdir -p "${XDG_CONFIG_HOME:-$HOME/.config}/tigervnc"
vncpasswd "${XDG_CONFIG_HOME:-$HOME/.config}/tigervnc/passwd"
./scripts/home-server-mode.sh --with-vnc
```

**客户端** · 两种环境开启 VNC 后默认只监听手机的 `127.0.0.1:5901`。在 SSH 允许转发的前提下，将下例账号和地址替换为已验证的值，使用 guest Tailscale SSH 时改用 `-p 22`。保持隧道运行，用 VNC 客户端连接本机的 `127.0.0.1:5901`，用 VNC 凭据认证。收到 `RFB 003.008` 只说明隧道连到了 VNC 服务，还需分别确认认证、桌面画面和键盘输入。

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:5901:127.0.0.1:5901 -p 8022 u0_a123@100.90.80.70
```

如手机使用 `--vnc-port PORT`，相应修改隧道的目标端口。如果客户端本地端口被占用，另选空闲本地端口并在 VNC 客户端中填入该端口。[TigerVNC SSH 转发说明](https://github.com/TigerVNC/tigervnc/blob/master/unix/vncserver/vncserver%40.service.in)

### Clash / FlClash VPN 共存与 Tailscale 登录

这条路径在 Ubuntu 内运行 Tailscale SSH，使用端口 `22`，启动器跳过 OpenSSH。切换前先停止原启动器。

Clash 或 FlClash 的 VPN 模式可能接管局域网流量或回包，导致局域网 SSH、VNC 连不上。使用 `--with-tailscale` 时，`tailscaled` 通过普通套接字使用用户态网络，即使容器内有 `/dev/net/tun`，也会把 Android VPN 位置留给 Clash 或 FlClash。代理规则仍需允许 Tailscale 的出站流量。[Android VPN 服务](https://developer.android.com/reference/android/net/VpnService) · [Tailscale 用户态网络](https://tailscale.com/docs/concepts/userspace-networking)

1. 在 Ubuntu guest 中运行 `omarchy-pocket-server --with-tailscale`，保持启动器运行。[配置桌面共享](#可选的桌面共享)后才需要加 `--with-vnc`。在同一 guest 里另开终端登录。若 chroot 的 `/run` 独立，在交互式 shell 中用 `omarchy-pocket-server --with-tailscale --no-screen &` 启动，然后在同一 shell 中登录。套接字为 `/run/tailscale/tailscaled.sock`，持久状态保存在 `/var/lib/tailscale/tailscaled.state`。
2. 运行 `tailscale --socket=/run/tailscale/tailscaled.sock up --ssh`。如果直接在 Termux 中运行启动器，以屏幕显示的 `$PREFIX` 下的套接字路径为准。
3. 首次登录时，命令会打印 `https://login.tailscale.com/a/...`。若有 Agent 引导，此时请手动接管，在浏览器打开链接，登录到与 Oria 客户端相同的 tailnet，完成多因素验证与设备授权。需要管理员批准设备时，等批准完成后再回到终端。
4. 用 `tailscale --socket=/run/tailscale/tailscaled.sock ip -4` 查看地址，从同一 tailnet 的客户端以策略允许的 Ubuntu 用户名测试 `ssh -p 22 USER@TAILSCALE_IP`。在 Oria 的 **设置 → 口袋服务器 → 快捷命令与 Agent 引导** 中选择首次 SSH 引导，提供这个地址、端口和用户名。连接后，引导可以检查远端环境中的 Omarchy 标记，识别口袋服务器。

若 PRoot 中出现 `netlinkrib: permission denied`，说明 Android 限制了 Linux 版守护进程获取网络接口信息。此时可使用能够读取接口信息的 Root chroot，或同时支持 Android 接口限制和 Tailscale SSH 的构建。[Tailscale 接口发现问题](https://github.com/tailscale/tailscale/issues/17311)

### 停止与重启

关闭 VNC 客户端、断开 SSH，在运行隧道的终端按 **Ctrl+C**，再到手机前台启动器按 **Ctrl+C**。若先前放在后台运行，用 `jobs` 确认任务号，再用 `fg %N` 将对应任务调回前台。[启动器](../core/bin/omarchy-pocket-server)只停止本次启动的进程，若取得了 Termux 唤醒锁则一并释放。原有 SSH 监听器和 Android VPN 可能仍在运行。重启后手动打开原环境，按需重连 VPN，重跑原启动命令，再建隧道。

### 锁屏重连测试

[Redmi 锁屏记录](reports/two-device-20261215.md#usb-ssh)使用一台接电手机和经 USB 连接的本机 SSH。实际使用的网络和服务仍需单独验证。请按[社区机型与锁屏测试流程](device-compatibility-testing.md#简体中文)记录可比的单独实验。

1. 记录机型、Android/ROM、宿主、APK 或提交、镜像与桌面组件版本、网络、电源和电池设置。亮屏时新建 SSH 连接，运行 `id -un`。若测 VNC，确认能登录、看到画面并输入文字。关闭客户端、隧道和 SSH，保留手机启动器运行。
2. 锁屏并确认熄屏，保持网络和供电不变，等待 **10 分钟**。不要先唤醒手机，直接从另一台设备重新连接，按需新建隧道并重复上述检查。
3. [提交设备报告](https://github.com/Audrey-cn/omarchy-android/issues/new?template=device_report.yml)时，分别记录 SSH、VNC 认证和桌面交互结果。写明未测项、实际时长、失败环节和是否需要亮屏恢复，删掉地址、凭据和登录链接。10 分钟通过只能说明这段时间的表现。
4. 测功耗时，在电量稳定后用插座功率计记录耗电量（Wh）和时长（小时），相除得到平均功率（W）。附上负载、屏幕、网络、充电器、起止电量，分开报告充电和闲置读数。
