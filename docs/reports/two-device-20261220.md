# Omarchy Android · Installed-device and screen-off test / 双机现有安装与熄屏实测

2026-12-20 · [Community procedure](../device-compatibility-testing.md) · [Issue #9](https://github.com/Audrey-cn/omarchy-android/issues/9) · [Issue #10](https://github.com/Audrey-cn/omarchy-android/issues/10)

Two existing installations started their desktops and executed guest terminal commands. Both also passed a normal desktop stop/relaunch and opened Alacritty again from the app grid. After an unpolled screen-off interval, a fresh authenticated SSH command succeeded on the Android 15 device. The Android 17 device retained its desktop processes, with an inbound TCP reachability failure already present while awake.

两台现有安装都进入桌面、执行终端命令，且正常关闭并重新启动桌面后均能从应用列表再次打开 Alacritty、执行命令。无轮询熄屏静置后，Android 15 设备新建 SSH 并执行命令成功；Android 17 设备保留桌面进程，但亮屏时已经存在外部 TCP 入站连通性问题。

| | Redmi Note 12 Turbo / 23049RAD8C | 25102RKBEC |
| --- | --- | --- |
| Android / API | 15 / 35 | 17 / 37 |
| Vendor ROM | OS3.0.5.0.VMRCNXM | OS4.0.8.0.XPMCNXM |
| APK | v1.0.6 / code 106 | v1.0.5 / code 105 |
| Guest / page size | Bundled PRoot / 4096 B | Bundled PRoot / 4096 B |
| Desktop | 1.0.35 | 1.0.30 |
| Install method | Existing installation | Existing installation |
| Desktop and terminal marker + `pwd` | PASS | PASS |
| Normal desktop stop, restart, app grid, terminal marker + `pwd` | PASS | PASS |
| Power at idle start/end | Battery, 84% / 84% | External power, 100% / 100% |
| Keyguard at idle start | Non-secure, showing, asleep | Showing, device locked, display off, dozing |
| Omarchy background app-op | `RUN_ANY_IN_BACKGROUND: ignore` observed | Default allow observed |
| Foreground keepalive at start/end | Present / present | Present / present |
| Desktop processes at start/end | Same PIDs (PRoot, Sway, Waybar, Alacritty) | Same PIDs (PRoot, Sway, Waybar, Alacritty) |

## Desktop restart / 桌面重启

Both devices were stopped from the in-app Control Center → Stop Desktop confirmation after the remote tests. All observed PRoot, Sway, Waybar and Alacritty processes exited. Launching the existing Android app again restored the same wallpaper and bar, and new Sway and terminal PIDs were observed. Alacritty was selected from the app grid and `echo OMARCHY_TEST_OK; pwd` returned the expected marker and a directory.

远程测试后，两台均从应用内控制中心确认关闭桌面，受检 PRoot、Sway、Waybar、Alacritty 进程退出。再次启动原应用恢复同一壁纸和顶栏，观察到新桌面及终端 PID，从应用列表打开 Alacritty 后执行同一标记及目录命令成功。

## Fresh remote connection / 新建远程连接

Both devices ran temporary OpenSSH 9.6p1 servers bound to their respective private IPv4 addresses, accepting only a disposable public key and forcing `id -un`. Password login, forwarding and PTY were disabled. The Mac reached the private network through an existing tunnel interface. The timed probe used direct SSH to the private device address, without ADB forwarding or connection reuse. Both wireless ADB sessions and setup mappings were disconnected before the idle timer.

两台临时 OpenSSH 仅监听各自私有 IPv4，使用一次性公钥、固定身份查询命令，禁用密码认证、转发与 PTY。Mac 通过既有隧道路由访问私网；测试直接连接手机私有地址，未用 ADB 转发或复用连接。开始计时前断开两台无线 ADB 和安装脚本所用临时转发。

| Probe | Redmi Note 12 Turbo | 25102RKBEC |
| --- | --- | --- |
| Awake | PASS · exit 0 / identity match · 0.555 s | FAIL · external TCP connection not established |
| Idle interval | 605.004 s without probes or open remote sessions | Same independent idle interval |
| Fresh screen-off | PASS · exit 0 / identity match · 0.744 s | TCP timeout (4.012 s); locked SSH validation NOT TESTED because the awake baseline failed |
| After unlock / wake | PASS · exit 0 / identity match · 0.604 s | TCP timeout (4.014 s) |
| VNC auth / display / input | NOT TESTED | NOT TESTED |

Android `power_screen_state` events show no screen-on transition during the timed interval. Redmi screen off at 23:24:52.247 and on at 23:35:56.959. Android 17 off at 23:25:13.305 and on at 23:35:51.151 (UTC+8). The client completed the 605.004-second timer at 23:35:41.638 and executed the two sequential remote probes before either screen-on event. Subsequent client/phone clock checks found roughly one second or less of difference. The first phone used a non-secure keyguard, so this is explicitly a screen-off/non-secure-keyguard result. The second phone was in the Android power `Dozing` state at start; this does not establish Android deep idle mode or imply all-day residency.

两端屏幕事件证实静置期间没有亮屏，且两个新连接探测均在亮屏之前完成。计时结束为 23:35:41.638，Redmi 后续亮屏 23:35:56.959，Android 17 为 23:35:51.151。随后对表的差异约一秒以内。Redmi 为非安全锁屏，结果限定为熄屏且显示非安全锁屏的工况。Android 17 在开始时处于 PowerManager 的 Dozing 状态，这并不确证进入 Android 深度待机模式，也无法说明整夜可用性。

## Android 17 reachability isolation / 入站网络归因

The temporary server started and its SSH banner could be read from the Android host via its own private IPv4 address. A separate Redmi client could not obtain its banner (5-second timeout), while the Android 17 device could obtain the Redmi's SSH banner (0.345 s). The Mac could obtain the Redmi's authenticated command result throughout. Both phones had an existing VPN transport. The evidence isolates a device/path-specific inbound reachability failure before SSH authentication, independent of screen state. VPN filtering, OEM restrictions and network policy remain candidates and require separately controlled comparisons. No network or battery settings were changed during the experiment.

临时 SSH 服务确实监听，在 Android 17 手机自身可读取 SSH 协议标识；Redmi 对它的同端口探测超时（5 秒），Android 17 访问 Redmi 则成功（0.345 秒）。Mac 在同一环境中可以完成 Redmi 的 SSH 认证和命令执行。两台手机均已有 VPN 传输。证据将问题缩小到认证前、特定设备/路径的入站连通性环节，且与是否锁屏无关。VPN 过滤、厂商网络限制及网络策略仍需单独对照验证。实验未改变网络和电池设置。

Both temporary guest servers stopped and reported cleanup; their temporary config and keys, transferred scripts, host client key and ADB reverse mappings were removed. The test port was verified closed on both devices before restarting. / 两台临时服务均正常结束并报告清理，临时配置、密钥、脚本、客户端密钥及 ADB 转发均已清理，重启前复核测试端口无监听。

This short real-device test does not cover fresh installations, the public Pocket Server launcher's configuration, configured VNC authentication/input, secure locked successful SSH, one-hour/overnight tests, or wall power. The original production APKs were used.

本次短时真机使用现有正式 APK，未覆盖全新安装、正式 Pocket Server 的配置流程、VNC 认证与交互、安全锁屏 SSH 成功、1 小时及整夜可用性和插座功耗。
