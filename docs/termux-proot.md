# 在独立的 Termux 中安装 Ubuntu 24.04 桌面

这条路线用 Termux 原生 Sway 和单独安装的 [Termux:X11](https://github.com/termux/termux-x11)。一体 APK 的 Ubuntu 和这里的容器互相独立。

在 ARM64 手机上的 Termux 私有主目录中检出本仓库。先安装 Termux:X11 安卓应用，再进入仓库执行以下命令。

```bash
bash install.sh --mode proot
bash ~/start-omarchy-noble.sh
```

启动后保持终端会话打开。退出 Sway 或按 Ctrl+C 停止本次会话。如果已有程序占用显示号 `:0`，换一个空闲编号，例如 `OMARCHY_X11_DISPLAY=:2 bash ~/start-omarchy-noble.sh`。启动器不会清理其他桌面的进程或套接字。

## 重装、升级与旧容器

- 首次安装使用 [proot-distro 5.x](https://github.com/termux/proot-distro/blob/v5.12.0/README.md#storage-layout) 的 `ubuntu:24.04` 和专用名称 `omarchy-noble`。查看该环境可用 `proot-distro login omarchy-noble`。
- 旧的 `ubuntu` 保留原样，不自动迁移文件。原先的 `~/start-omarchy.sh` 若已存在也会保留。迁移前先备份原容器。旧布局的首次登录可能触发 [proot-distro 自动迁移](https://github.com/termux/proot-distro/blob/v5.12.0/README.md#legacy-migration)。
- 安装器会拒绝接管同名的个人容器、旧布局的同名目录或没有本项目安装记录的目录。确认来源和备份前请保留它们。
- 已通过版本与架构检查的容器若在软件包配置时中断，可重跑安装命令。升级时请先关闭桌面。已有 Sway 与 Fcitx5 配置会保留，受管命令或专用启动器被本地修改后，安装器会报告冲突并保留修改。APT 已做的修改不会自动回滚。
- 安装器生成的记录 `omarchy-termux-v1.json` 位于该容器的 `rootfs` 旁边。备份整个部署时一并保留该记录和启动器。单独恢复 Ubuntu 文件树不包含这些宿主文件。

已通过隔离命令模拟验证安装与升级分支、配置保护和套接字选择。仍需在 ARM64 Termux 上验收实际下载、安装、显示、快捷键、输入法和音频。
