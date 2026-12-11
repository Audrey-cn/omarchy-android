# Always-On Pocket Server · 常驻口袋服务器

[English](#english) · [简体中文](#简体中文)

## English

An idle ARM64 Android phone or tablet with 8 GB or 16 GB of RAM can run SSH jobs, lightweight services and Oria agent tasks around the clock. A fanless device is silent, and a healthy battery acts as a built-in UPS during short power cuts. Treat roughly 3 W at the wall as a planning estimate for a lightly loaded device. Measure your own setup, since the screen, radio, charger and workload affect draw.

Run the standard mode from **Termux on the Android host**, using a checkout in Termux's private home directory. Oria connects to the Termux user and can enter an installed Ubuntu PRoot guest with `proot-distro login ubuntu`. The APK's desktop and its guest are separate. The launcher is manual, including after a reboot. For phones running Clash or FlClash in VPN mode, see [Clash / Proxy VPN Coexistence & Tailscale Login](#clash--proxy-vpn-coexistence--tailscale-login).

### Android / OEM anti-sleep checklist

- Enable **Developer options → Stay awake** while plugged in. Leave Termux in the foreground and reduce display brightness. [Android developer options](https://developer.android.com/studio/debug/dev-options)
- Lock or pin Termux in **Recents** if your ROM offers a background-retention lock. Set **App battery usage → Unrestricted** for both Termux and Tailscale, or exempt them from battery optimization using the equivalent OEM menu.
- Enable **Auto-start** or background activity for both apps where available. Grant the permissions needed for their services, including notifications and Tailscale's VPN prompt. Recheck these settings after ROM updates.
- On **Android 12+**, review phantom process restrictions. Where available, turn on **Developer options → Disable child process restrictions**. On Android 12L/13 and supported later builds, the ADB equivalent is:

  ```bash
  adb shell settings put global settings_enable_monitor_phantom_procs false
  ```

  For Android 12.0, the older cap can be raised with `adb shell device_config put activity_manager max_phantom_processes 2147483647`. It can be reset by the OS and does not remove every process-kill condition. These manual settings affect the whole device. Use USB debugging on a trusted computer, then turn debugging off. Verify the result by leaving the device idle and reconnecting from a second device. [Termux discussion and Android version references](https://github.com/termux/termux-app/issues/4388)

### Power and battery health

Use an OEM-supported **80% charge limit** or **bypass charging** where available. If you use a smart plug instead, set a schedule based on the device's measured drain and leave enough reserve for outages. Check whether turning the plug off also lets the screen sleep. Keep the device ventilated and use a compatible charger and cable. Take a swollen, damaged or unusually hot device out of service. [Charge limits](https://www.samsung.com/us/support/troubleshoot/TSG10013504/) · [Battery safety](https://www.samsung.com/hk_en/support/mobile-devices/how-do-i-ensure-that-my-samsung-mobile-device-is-powered-by-safe-batteries/)

### Tailscale and Termux setup

1. Install the official **Tailscale Android app**, approve its VPN configuration and join the tailnet used by your Oria client. Android's VPN service supplies the TUN interface without root. Allow the SSH port in your tailnet policy. A router port forward is unnecessary. [Tailscale for Android](https://tailscale.com/docs/install/android)
2. In Termux, run `pkg install openssh` if `sshd` is missing. Put the Oria client's **public** SSH key in `~/.ssh/authorized_keys`. Set the directory to mode `700` and the file to `600`. Keep the private key on the client. The launcher requires public-key authentication when it starts its own SSH listener. If you already run SSH on the selected port, that listener keeps its own configuration.
3. New Ubuntu images include OpenSSH client/server, WayVNC and Tailscale. Online installs also attempt to add these packages to older images. This optional package step can fail without aborting the installation. To start the guest’s OpenSSH server manually, first generate its device-specific host keys with `ssh-keygen -A`. `tailscale status` and `tailscale ip -4` query a CLI-accessible local daemon. Android’s app runs its VPN separately, so those commands can fail while the VPN works. The launcher also checks `tun0` and `tailscale0`. If Android hides the interface address, copy the device’s IPv4 from the app and supply it as `TAILSCALE_IP`. [Tailscale CLI reference](https://tailscale.com/docs/reference/tailscale-cli)

### Start the server and connect from Oria

From the repository directory in Termux:

```bash
./scripts/home-server-mode.sh --once
./scripts/home-server-mode.sh
# If the VPN address is hidden, substitute the IP shown in the app:
TAILSCALE_IP=100.90.80.70 ./scripts/home-server-mode.sh
```

The default SSH port is `8022`. Use `--ssh-port PORT` to change it. The status screen uses a black background and moves the dim text every 30 seconds. `--no-screen` leaves the initial snapshot visible without redrawing. `--once`, `--check` and `--dry-run` print a snapshot without starting services or acquiring the wake lock. Keep Termux visible for the live session. **Ctrl+C** releases the app-wide Termux wake lock and stops listeners started by the launcher. An existing SSH listener keeps running.

On the tailnet client that runs Oria, use the displayed SSH command from its terminal. Replace the example IP and username with the device's values. When prompted, compare the SSH host fingerprint with the device's host key.

```bash
ssh -p 8022 u0_a123@100.90.80.70
```

For a graphical session, install TigerVNC in Termux and create a VNC password before launching. This creates a virtual X display `:1`. Start any required X apps on it using `DISPLAY=:1` from Termux. The APK's Sway desktop runs on its own display. [Termux X11 packages](https://github.com/termux/x11-packages)

```bash
pkg install x11-repo
pkg install tigervnc
mkdir -p "${XDG_CONFIG_HOME:-$HOME/.config}/tigervnc"
vncpasswd "${XDG_CONFIG_HOME:-$HOME/.config}/tigervnc/passwd"
./scripts/home-server-mode.sh --with-vnc
```

VNC listens on the phone's `127.0.0.1:5901`. From the Oria client, keep the SSH tunnel open and point a VNC viewer at the client's `127.0.0.1:5901`.

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:5901:127.0.0.1:5901 -p 8022 u0_a123@100.90.80.70
```

If the phone uses `--vnc-port PORT`, change the forwarding destination port. If the client port is taken, use a free local port and enter that port in the viewer. [TigerVNC SSH forwarding](https://github.com/TigerVNC/tigervnc/blob/master/unix/vncserver/vncserver%40.service.in)

### Clash / Proxy VPN Coexistence & Tailscale Login

Ubuntu guests running **desktop-v1.0.28 or later** include the `omarchy-pocket-server` command. Existing guests can add OpenSSH, WayVNC and Tailscale through **Install → Service → Tailscale**. For guest desktop sharing, configure `~/.config/wayvnc/config` with `enable_auth=true`, a username and password, and TLS certificate and private key paths. Run `omarchy-pocket-server --with-tailscale --with-vnc` from a terminal in the active Sway session. WayVNC listens on loopback for access through an SSH tunnel. [WayVNC configuration reference](https://manpages.ubuntu.com/manpages/noble/man1/wayvnc.1.html#configuration)

Clash or FlClash in VPN mode can intercept LAN traffic or its replies, making inbound LAN SSH or VNC fail. Android allows only one active VPN service per user profile. With `--with-tailscale`, the launcher starts `tailscaled --tun=userspace-networking` even when `/dev/net/tun` exists. The daemon uses regular sockets and leaves the Android VPN slot to Clash or FlClash. Its outbound traffic still needs to reach Tailscale through the active network and proxy rules. [Android VPN service](https://developer.android.com/reference/android/net/VpnService) · [Tailscale userspace networking](https://tailscale.com/docs/concepts/userspace-networking)

1. Run `omarchy-pocket-server --with-tailscale` inside the Ubuntu guest and keep the launcher running. In a chroot with a private `/run`, start it from an interactive guest shell with `omarchy-pocket-server --with-tailscale --no-screen &` and run the login commands from that same shell. The guest socket is `/run/tailscale/tailscaled.sock` and the persistent state is `/var/lib/tailscale/tailscaled.state`. On older guests, use `./scripts/home-server-mode.sh` from a checkout with the same arguments.
2. Run `tailscale --socket=/run/tailscale/tailscaled.sock up --ssh` from a shell that can see the socket. If you use a Termux build that supports Tailscale SSH, copy the displayed command, which uses a socket under `$PREFIX`.
3. On first login, the CLI prints a one-click `https://login.tailscale.com/a/...` URL and waits for you. If an agent is guiding setup, take over at this prompt. Open the printed link in your browser, sign in to the same tailnet as the Oria client, complete any MFA and approve the device. If your tailnet requires device approval, have an admin approve it. Return to the terminal once the CLI completes. [Tailscale Linux sign-in](https://tailscale.com/docs/install/linux)
4. Run `tailscale --socket=/run/tailscale/tailscaled.sock ip -4` or use the launcher’s address after it refreshes. From a client on the same tailnet, verify `ssh -p 22 USER@TAILSCALE_IP` with the guest username your tailnet policy permits. Tailscale SSH serves port `22` on the tailnet and uses the tailnet’s network and SSH access rules. The standard Termux launcher uses OpenSSH on `8022`. [Tailscale SSH access rules](https://tailscale.com/docs/features/tailscale-ssh)
5. In Oria, open **Settings → Pocket Server → Commands and agent guidance**. Choose **Let Oria guide first-time SSH setup** and provide the verified Tailscale address, port `22` and guest username. After connecting, the guide can identify Omarchy from the remote shell. Oria’s host probe recognizes Omarchy markers and selects direct SSH/VNC when it detects the pocket server. For desktop setup, use **Already connected? Set up desktop and Tailscale**. Keep VNC on loopback and connect through an SSH tunnel if the SSH server and policy allow forwarding.

If `tailscaled` exits with `netlinkrib: permission denied` in PRoot, Android is blocking the Linux binary’s interface discovery. Userspace mode bypasses the TUN device, while the daemon still needs a build that can discover interfaces in that environment. Use a rooted chroot with access to interface information or a Tailscale build that supports both Android’s interface restrictions and Tailscale SSH. [Tailscale interface discovery issue](https://github.com/tailscale/tailscale/issues/17311)

## 简体中文

闲置的 8 GB 或 16 GB ARM64 安卓手机、平板，可以全天运行 SSH 任务、轻量服务和 Oria Agent。无风扇设备运行安静，健康的内置电池能在短时停电时充当 UPS。轻负载可按插座侧约 3 W 粗估，实际功耗请用功率计测量，屏幕、网络、充电器和任务都会影响结果。

请在 **Android 宿主的 Termux** 中运行，仓库应放在 Termux 私有主目录。Oria 连接到 Termux 用户。如已安装 Ubuntu PRoot，可在 SSH 会话中执行 `proot-distro login ubuntu` 进入。APK 桌面使用独立的 guest。重启后，需要手动启动常驻模式。

### Android / 厂商系统防休眠清单

- 打开**开发者选项 → 充电时保持唤醒**，保持 Termux 在前台并调低屏幕亮度。[Android 开发者选项](https://developer.android.com/studio/debug/dev-options)
- 如果系统支持，在**最近任务**里锁定 Termux。将 Termux 和 Tailscale 的**应用耗电管理**设为**无限制**，或加入电池优化白名单。
- 为两个应用开启系统提供的**自启动**和后台活动权限。授予运行所需的权限，包括通知和 Tailscale 的 VPN 授权。系统更新后重新检查。
- **Android 12+** 需检查 Phantom Process Killer。若系统提供**开发者选项 → 停用子进程限制**，请启用该开关。Android 12L、13 及支持此设置的较新系统可从电脑运行：

  ```bash
  adb shell settings put global settings_enable_monitor_phantom_procs false
  ```

  Android 12.0 可用 `adb shell device_config put activity_manager max_phantom_processes 2147483647` 提高子进程上限。系统可能重置上限，且仍可能因其他条件回收进程。这些命令影响整台设备。仅在可信电脑上开启 USB 调试，用完关闭。让设备闲置一段时间，再通过另一台设备重连验证。[Termux 讨论与版本说明](https://github.com/termux/termux-app/issues/4388)

### 电池寿命与长期供电

优先使用厂商提供的 **80% 充电上限**或**旁路充电**。若用智能插座，按实测耗电量安排供电周期并留足停电余量，同时检查断开充电后设备是否进入休眠。保持通风，使用兼容的充电器和线材。出现鼓包、破损或异常发热时，停止使用。[充电上限](https://www.samsung.com/us/support/troubleshoot/TSG10013504/) · [电池安全](https://www.samsung.com/hk_en/support/mobile-devices/how-do-i-ensure-that-my-samsung-mobile-device-is-powered-by-safe-batteries/)

### 配置 Tailscale 和 Termux

1. 安装官方 **Tailscale Android App**，同意 VPN 授权，和 Oria 客户端加入同一个 tailnet，并在 tailnet 策略中放行 SSH 端口。Android 的 VPN 服务提供免 Root 的 TUN 接口，无需在路由器上转发端口。[Tailscale Android 安装指南](https://tailscale.com/docs/install/android)
2. 如果 Termux 中没有 `sshd`，运行 `pkg install openssh`。将 Oria 客户端的 SSH **公钥**加入 `~/.ssh/authorized_keys`，目录权限设为 `700`、文件权限设为 `600`，私钥留在客户端。启动器新开的 SSH 监听器要求公钥认证。指定端口已有 SSH 服务时，沿用它的配置。
3. 新版 Ubuntu 镜像预装 OpenSSH 客户端和服务端、WayVNC 与 Tailscale。在线安装时也会尝试为旧镜像补装这些软件，软件源不可达时继续安装。首次手动启动 Ubuntu 内的 OpenSSH 服务前，先用 `ssh-keygen -A` 生成本机主机密钥。`tailscale status` 和 `tailscale ip -4` 查询 CLI 能访问的本地守护进程。Android App 的 VPN 独立运行，即使隧道正常，CLI 也可能查询失败。启动器还会检查 `tun0` 和 `tailscale0`。若系统隐藏接口地址，可在 App 中复制本机 Tailscale IPv4 并通过 `TAILSCALE_IP` 传入。[Tailscale CLI 参考](https://tailscale.com/docs/reference/tailscale-cli)

### 启动并从 Oria 连接

在 Termux 中进入仓库目录：

```bash
./scripts/home-server-mode.sh --once
./scripts/home-server-mode.sh
# 若 VPN 地址不可见，将下例 IP 换成 App 显示的地址：
TAILSCALE_IP=100.90.80.70 ./scripts/home-server-mode.sh
```

默认 SSH 端口为 `8022`，可通过 `--ssh-port PORT` 修改。状态屏使用纯黑背景，每 30 秒移动一次暗色文字。`--no-screen` 保留首次输出并停止重绘。`--once`、`--check`、`--dry-run` 只打印一份状态，不启动服务或持有唤醒锁。常驻时保持 Termux 在前台。按 **Ctrl+C** 退出会释放 Termux 全局唤醒锁并停止本次启动的监听器，已有的 SSH 服务会继续运行。

在运行 Oria 的同一 tailnet 客户端上，从终端执行状态屏显示的 SSH 命令。将示例用户名和 IP 换成设备实际值，首次连接时核对设备的 SSH 主机密钥指纹。

```bash
ssh -p 8022 u0_a123@100.90.80.70
```

需要图形会话时，在 Termux 安装 TigerVNC 并设置 VNC 密码。它会启动虚拟 X 显示 `:1`，可从 Termux 用 `DISPLAY=:1` 在该显示上启动 X 应用。APK 的 Sway 桌面有自己的显示会话。[Termux X11 软件包](https://github.com/termux/x11-packages)

```bash
pkg install x11-repo
pkg install tigervnc
mkdir -p "${XDG_CONFIG_HOME:-$HOME/.config}/tigervnc"
vncpasswd "${XDG_CONFIG_HOME:-$HOME/.config}/tigervnc/passwd"
./scripts/home-server-mode.sh --with-vnc
```

VNC 监听手机上的 `127.0.0.1:5901`。在 Oria 客户端保留下列 SSH 隧道，再用 VNC 客户端连接本机的 `127.0.0.1:5901`。

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:5901:127.0.0.1:5901 -p 8022 u0_a123@100.90.80.70
```

如手机使用 `--vnc-port PORT`，相应修改隧道的目标端口。如果客户端本地端口被占用，另选空闲本地端口并在 VNC 客户端中填入该端口。[TigerVNC SSH 转发说明](https://github.com/TigerVNC/tigervnc/blob/master/unix/vncserver/vncserver%40.service.in)

### Clash / FlClash VPN 共存与 Tailscale 登录

Ubuntu guest 从 **desktop-v1.0.28** 起内置 `omarchy-pocket-server` 命令。旧版 guest 升级后，可通过**安装 → 服务 → Tailscale**补装 OpenSSH、WayVNC 和 Tailscale。如需共享 guest 桌面，在 `~/.config/wayvnc/config` 中设置 `enable_auth=true`、用户名、密码以及 TLS 证书和私钥路径，然后从正在运行的 Sway 桌面终端执行 `omarchy-pocket-server --with-tailscale --with-vnc`。WayVNC 仅监听本机回环地址，通过 SSH 隧道访问。[WayVNC 配置参考](https://manpages.ubuntu.com/manpages/noble/man1/wayvnc.1.html#configuration)

Clash 或 FlClash 的 VPN 模式可能接管局域网流量或回包，导致局域网 SSH、VNC 连不上。使用 `--with-tailscale` 时，`tailscaled` 通过普通套接字使用用户态网络，即使容器内有 `/dev/net/tun`，也会把 Android VPN 位置留给 Clash 或 FlClash。代理规则仍需允许 Tailscale 的出站流量。[Android VPN 服务](https://developer.android.com/reference/android/net/VpnService) · [Tailscale 用户态网络](https://tailscale.com/docs/concepts/userspace-networking)

1. 在 Ubuntu guest 中运行 `omarchy-pocket-server --with-tailscale` 并保持启动器运行。若 chroot 的 `/run` 独立，在交互式 shell 中用 `omarchy-pocket-server --with-tailscale --no-screen &` 启动，然后在同一 shell 中登录。旧版 guest 也可从仓库目录运行 `./scripts/home-server-mode.sh`，使用相同参数。
2. 运行 `tailscale --socket=/run/tailscale/tailscaled.sock up --ssh`。如果直接在 Termux 中运行启动器，以屏幕显示的 `$PREFIX` 下的套接字路径为准。
3. 首次登录时，命令会打印 `https://login.tailscale.com/a/...`。若有 Agent 引导，此时请手动接管，在浏览器打开链接，登录到与 Oria 客户端相同的 tailnet，完成多因素验证与设备授权。需要管理员批准设备时，等批准完成后再回到终端。
4. 用 `tailscale --socket=/run/tailscale/tailscaled.sock ip -4` 查看地址，从同一 tailnet 的客户端以策略允许的 Ubuntu 用户名测试 `ssh -p 22 USER@TAILSCALE_IP`。在 Oria 的 **设置 → 口袋服务器 → 快捷命令与 Agent 引导** 中选择首次 SSH 引导，提供这个地址、端口和用户名。连接后，引导可以检查远端环境中的 Omarchy 标记，识别口袋服务器。

若 PRoot 中出现 `netlinkrib: permission denied`，说明 Android 限制了 Linux 版守护进程获取网络接口信息。此时可使用能够读取接口信息的 Root chroot，或同时支持 Android 接口限制和 Tailscale SSH 的构建。[Tailscale 接口发现问题](https://github.com/tailscale/tailscale/issues/17311)
