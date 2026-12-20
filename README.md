# YLink 远程桌面

[下载客户端](https://desk.yystudio.com.cn/download/) · [发布记录](https://github.com/YubaiNya/rustdesk-yystudio/releases) · [构建状态](https://github.com/YubaiNya/rustdesk-yystudio/actions/workflows/build.yml) · [许可与归属](NOTICE.md)

这是独立维护的 RustDesk 源码定制版。安装包内置 YYStudio 的 ID 服务器、API 地址和服务器公钥。新安装默认使用这套服务器，已有用户设置优先。控制端与被控端应使用相同的服务器配置。中继留空，由服务器下发。客户端不含个人账号、密码、私网凭据或服务器私钥。

## Windows 和 Android

当前开发与发布范围仅限 Windows 和 Android。首次从 YYStudio 升级到 YLink 请从下载页安装，保留原应用数据。Windows 建议使用 MSI，Android 沿用原应用标识和签名。macOS、Linux 与 iOS 的下载和更新清单保留在 1.5.6。

两端都用 YLink 时，加密桌面会话可以根据收到的视频帧和解码队列情况控制发送速度。只有尚未发送的连续鼠标悬停坐标会合并。Android 操作 Windows 时，单指点击在抬手时交给 Windows 判断单双击。

保留原有 P2P 优先、代理和显式中继设置。仅当使用内置服务且没有指定中继时，被控端才会用临时回环消息比较两条中继线路。测试覆盖被控端到中继的往返时间，无法代表另一端网络。握手失败时会申请新的中继连接并重新验证加密身份。已建立的连接不做无缝换线。临时选择中继不再写入永久设置，旧版已保存的“始终中继”仍由用户管理。

## 同账号设备

[查看使用和安全说明](account/README.md) · [我的设备](https://desk.yystudio.com.cn/me/remote)

从定制版 1.5.6 开始，已验证的被控设备可以自动进入登录账号的个人地址簿。需要免输固定密码时，请按账号策略启用，使用动态码的账号需在各端完成验证。原固定密码、连接提示和主机本地权限仍生效。

## 选择安装包

| 平台 | 选择 | 注意事项 |
|---|---|---|
| Windows | x64 或 ARM64，EXE 或 MSI | 无商业 Authenticode 证书。需要安装模式才能使用后台更新。注意与原版共用产品标识和用户配置。 |
| macOS | Apple 芯片或 Intel，DMG | 仅本地签名，未经 Apple 公证。系统可能阻止运行。请遵守设备安全策略。 |
| Linux | x64 或 ARM64，DEB、RPM、openSUSE RPM | 选择与发行版匹配的包。可选定时升级见下文。 |
| Android | ARM64、ARMv7 或 x86_64，APK | 独立应用 ID 和发布签名。后续升级须使用同一签名。 |
| iOS / iPadOS | ARM64 待签名 IPA | 需要合法的开发者签名和描述文件，不能直接安装。也可用 [App Store 原版](https://apps.apple.com/app/id1581225015) 手工填入公开配置。 |

**使用前**请确认安装来源和校验值，特别是没有系统发行证书的平台。Windows 和 macOS 的更新受安装模式、后台服务及系统签名策略约束。Android 和 iOS 会提示新版本，安装仍需遵守平台规则。首次使用请自己设置设备访问密码。

公开下载无需登录。账号由站点管理员创建。直接访问他人设备需要获得明确授权。任何人均可从本仓库或安装包取得连接参数，不能把公开的服务器公钥当成防滥用的密码。

## 发布过程

1. [构建工作流](.github/workflows/build.yml) 按小时检查上游最新稳定发布，忽略预发布和回退。定时任务实际触发时间由 GitHub 决定。YLink 在上游补丁号和 Flutter 构建号的基础上各加二。每轮固定到解析出的提交，两个平台使用同一份 [源码修改程序](tools/customize.py)。编译任务不持有发行私钥。
2. [发布工作流](.github/workflows/publish.yml) 只接受本仓库主分支的完整成功任务。它检查对应源代码、版本、包头与文件清单，使用独立证书签署 APK，并用 Ed25519 为更新清单签名。最后核对远端文件再发布。安全检查失败时保留线上版。
3. 下载站每十分钟读取 GitHub 稳定版，通过签名验证并核对所有包后，原子切换版本清单。安装包由 GitHub Releases 提供。服务器仅保存公开的更新资料。发布前的预览页面不提供未验证的文件。
4. YLink 使用单独的更新地址及独立签名公钥，保留上游元数据签名和文件校验。自动安装不可用时可从下载页手动更新。个人设置和应用数据请在升级前自行备份。

[GitHub 的定时任务说明](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) 提醒，公开仓库长期无活动可能暂停定时任务。维护人员可在 Actions 中重新启用并运行。若上游更换依赖、构建接口或配置结构，请检查失败步骤，修正后手动触发构建。故障期间自动更新保持在上一个发布版。

<a id="linux-updates"></a>
## Linux 自动更新（旧版通道）

在已安装 YYStudio 版 RustDesk 的 Linux 桌面上可选启用。适用于使用 systemd、Python 3、python3-cryptography、curl、dpkg 或 rpm 的系统。升级会更换本机已安装的 rustdesk 软件包，可能打断会话，建议在无人使用的维护窗口运行。不要在仅运行 hbbs/hbbr 的服务器上安装这个客户端更新任务。

先从可信的本仓库提交取得 `linux/` 目录和 `profile.json`，核对文件来源。在仓库根目录运行以下命令。这些命令以 Debian / Ubuntu 为例，Fedora 把 `deb` 改为 `rpm`，openSUSE 改为 `suse.rpm`。

```bash
fmt=deb
sudo install -d -m755 /usr/local/lib/yy-rustdesk /etc/yy-rustdesk
sudo install -m644 profile.json linux/upgrade.py /usr/local/lib/yy-rustdesk/
sudo install -m644 linux/yy-rustdesk-update@.service linux/yy-rustdesk-update@.timer /etc/systemd/system/
sudo systemctl daemon-reload
python3 -I /usr/local/lib/yy-rustdesk/upgrade.py "$fmt"
```

最后一条命令仅检查版本。确认允许每天在本机时间 03:40 至 03:50 内自动检查安装后执行以下两条命令。检查会拒绝错误签名、异常地址、同版本、降级和不匹配的软件包。

```bash
sudo touch "/etc/yy-rustdesk/enable-$fmt"
sudo systemctl enable --now "yy-rustdesk-update@$fmt.timer"
```

查看运行情况可使用 `journalctl -u "yy-rustdesk-update@$fmt.service"`。停用可执行 `sudo systemctl disable --now "yy-rustdesk-update@$fmt.timer"`。在维护时段关机的设备可运行 `sudo systemctl start "yy-rustdesk-update@$fmt.service"` 主动检查。

## 构建和审计

- [原项目](https://github.com/rustdesk/rustdesk) 使用 AGPL-3.0。每个发布版另附 `rustdesk-版本-yystudio-source.tar.gz`，包含该版本改动后的完整源代码、hbb_common 和上游 SHA。GitHub 自动生成的 Source code 归档仅为本控制仓库。
- 可在具有对应平台工具链的电脑上展开完整源码包，按其中的上游构建步骤重建。也可先检出上游稳定标签及其子模块，然后在控制仓库根目录运行 `python3 tools/customize.py /path/to/rustdesk`。修改程序只针对干净的上游源码执行一次，遇到未知结构时中止。
- [profile.json](profile.json) 中的服务器公钥、更新公钥、Android 证书指纹用途不同。签名私钥只能保存在受控的发布环境，切勿放入本仓库。若自行派生版本，请换用自己的服务器、仓库、签名密钥和证书，并同步修改校验与发布域名。
- 可在隔离的 Linux 环境运行 `python3 tools/test_channel.py` 验证更新清单和切换逻辑。完整性摘要在每次发布的 SHA256SUMS 中，签名元数据为 `rustdesk-update.json` 和 `rustdesk-update.json.sig`。
