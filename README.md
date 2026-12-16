# EasePi ARS2 · iStoreOS 25.12

面向 **LinkEase EasePi ARS2（RTD1296）** 的专用 iStoreOS 25.12 移植。仓库只支持这一款设备，不是通用 OpenWrt 固件，也不支持从官方 21.02 页面直接首刷。

## 功能状态

- 四核 Cortex-A53、约 4 GiB 可用内存，Linux 6.12.94，正常重启与看门狗复位。
- 真实 CPU 温度、QuickStart 温度显示和 85°C 风扇 GPIO 控制；当前设备没有主动散热风扇，散热验收以实测温度为准。
- 板载 `eth0` WAN 和 `eth1` LAN，支持 IPv4/IPv6、软件 NAT 和公共/运营商 DNS。
- LuCI、iStore、QuickStart、ttyd、DiskMan 和 Docker/Compose。
- SATA 原分区挂载、eMMC overlay 持久化、USB RTL8153B 维护网络。
- ARS2 专用 sysupgrade，保留配置，逐段写入并回读校验。
- 已验证升级中途断电后的 rescue 恢复。

当前 stable 为 `v25.12.5-ars2.8`，镜像 SHA-256 为 `2e3099d94969de7b40994fd4a8c4473129c5258dd012f54cd5c4adb58777b3fe`，复用 CI run `47636718874`、固件提交 `9830eace667999a73da5f9e55385fc6cf54a6430` 的 artifact。它已完成正式 CI、签名/payload、真机升级和四段回读、rescue、真实 WAN、隔离 NAT、WAN 灯及 rescue 后 24 小时验收，并已完成 stable/latest 发布和公网直连下载校验。旧 800/900 MHz DVFS 版本保留为独立本地回退候选，不包含在该 stable 中。

详细支持范围和性能见 [PROJECT.md](PROJECT.md)。

## 获取固件

正式固件发布于 [GitHub Releases](https://github.com/0ct/ars2/releases)。每个 Release 应包含：

- `ars2-sysupgrade.img`：设备升级包；
- `manifest.json`：版本、大小、SHA-256 和内核 ABI；
- `SHA256SUMS`：全部发布文件校验；
- `ars2-sysupgrade-signing-public-key.pub`：固件验签公钥；
- `ars2-rescue-flash.sh`：从同一镜像生成、绑定 fw table 和 payload 哈希的恢复脚本。

Release 不再附带 APK/kmod 仓库；设备继续使用上游软件源。

只有页面明确列出的 stable Release 才会被设备端 OTA 接受。CI 生成的 prerelease 需要先经过真机验收，再晋升为 stable。

## 从源码构建

仓库通过 `upstream.lock` 固定 iStoreOS 主树和全部 feeds。构建不会把上游完整历史复制进本仓库。

```sh
make prepare
make build
```

其他常用入口：

```sh
make verify                 # Python 单元测试、ShellCheck、Shell 语法和 diff 检查
make -C .build/istoreos ... # 已准备构建树中的 OpenWrt 目标
```

- 默认构建目录：`.build/istoreos/`。
- `feed-install.json` 驱动按需 Feed 安装，清单只控制源包链接。`selected` 由 `scripts/install_feeds.py --check-config` 对照最终 `.config` 和真实 Package 元数据精确校验，防止功能变化；`metadata_only` 仅用于元数据完整性，不参与包选择校验。
- macOS 使用 `scripts-mac/mac_setup.sh`；Linux 使用 `scripts/apply_ars2.sh`。
- 只有显式设置 `ARS2_AUTHORIZED_KEYS` 才注入 SSH 公钥。
- 不生成 ARS2 不使用的 initramfs 或通用 EFI 固件。

## 升级与恢复

在已经运行本移植的设备上，使用 LuCI **系统 → 备份与更新** 上传固件，默认保留设置。首页“固件更新”进入同一页面。

平台只更新主 fw table、主 kernel、主 DTB 和 p1；不写 bootloader、rescue、gold、MBR、p2、p3 或 SATA。升级不是原子 A/B，操作前仍应备份配置并准备 TTL/rescue。

完整格式、校验和恢复说明见 [UPGRADE.md](UPGRADE.md)。

## CI 与签名

构建可在 **Actions → Build ARS2 → Run workflow** 手动启动；仅当 PR 修改 `upstream.lock` 时自动运行同一套构建验证，避免未经编译的上游更新被合入。可手动选择 main 或已有 tag；选择 `v*` tag 运行时会生成 prerelease。静态检查、Rust CLI 和固件构建并行执行，Release 等待全部检查通过。固件产物按输入内容、runner ABI 和签名模式缓存；命中后仍重新执行签名、payload、rootfs、QuickStart 和主机端测试，缓存验证失败会自动完整重建。

仓库使用持久 secret `ARS2_SYSUPGRADE_SIGNING_KEY` 对 sysupgrade 进行 OpenWrt usign/ucert 签名。固定公钥位于 `ref/ars2-sysupgrade-signing-public-key.pub`，CI 会校验签名身份。

sysupgrade 已启用强制 usign/ucert 验签，页面和写盘前都会检查签名；APK 签名使用另一套密钥，不能替代固件签名。`v25.12.5-ars2.8` 已完成 CI 签名、全部资产校验、真机升级、rescue、24 小时稳定性、stable Release 和真实公网下载验收，边界见升级文档。

## 安全说明

当前用户选择 root 空密码，LuCI 会持续提示设置密码。WAN zone `input=ACCEPT` 是用户明确保留的当前配置；LAN 默认可管理。不要擅自修改认证或该区域配置，也不要将空密码设备直接暴露到不受信网络。

## 文档

| 文件 | 内容 |
| --- | --- |
| [PROJECT.md](PROJECT.md) | 技术规格、支持矩阵、产物哈希、性能和限制 |
| [SYSTEM-ARCHITECTURE.md](SYSTEM-ARCHITECTURE.md) | 当前系统、旧 SDK 对照和候选集成的架构边界 |
| [UPGRADE.md](UPGRADE.md) | sysupgrade 格式、写入顺序、故障与 rescue 恢复 |
| [HARDWARE.md](HARDWARE.md) | 网口、存储、GPIO、性能和未实现硬件能力 |
| [HARDWARE-EVIDENCE.md](HARDWARE-EVIDENCE.md) | HWNAT、LED、调频和电源管理的一手证据与反汇编 |
| [TECHNICAL-REFERENCE.md](TECHNICAL-REFERENCE.md) | 官方 21.02.3、install_a 反汇编和第一方参考 |
| [KNOWN-ISSUES.md](KNOWN-ISSUES.md) | 当前已知缺陷、未实现能力和验证边界 |
| [ROADMAP.md](ROADMAP.md) | 按优先级排列的修复任务、依赖和验收标准 |
| [OPTIMIZATION.md](OPTIMIZATION.md) | 构建、镜像、运行时和维护成本的优化边界 |
| [scripts/README.md](scripts/README.md) | 构建、打包和上游同步工具 |
| [tools/ars2-cli/README.md](tools/ars2-cli/README.md) | Windows、Linux、macOS 主机端验收工具，以及新会话直接调用说明 |

## 源码组织

- `rtd1296-ars2.dts`：ARS2 设备树主副本。
- `components.json`：自研组件、上游对应路径及集成后禁止/必需项的机器可读清单。
- 远程 `ars2` feed：[0ct/ars2-feed](https://github.com/0ct/ars2-feed) 由 `upstream.lock` 固定到提交 `e46690e50b498f8d9323eb8ae5b0233b318f5a07`；其中 `luci-app-ars2-xfrpc` 提供原有 xfrpc Lua CBI 页面，`DEPENDS` 仅保留 `+xfrpc +luci-base`，`CONFLICTS:=luci-app-xfrpc` 同时用于 ipkg 互斥和经 `scripts-mac/patch_apk_conflicts.py` 转换的 APK 负依赖。APK 3.0.5 已实测会在旧包已安装时以 breaks 拒绝新包，删除旧包后可成功安装；守护程序及其补丁仍使用上游 `xfrpc`。
- `port/`：厂商驱动主副本，修复必须回写对应目录。
- `istoreos-tree/`：应用到上游的 ARS2 覆盖层，不是完整上游镜像。
- `ref/`：参考文件、构建注入文件和公开签名公钥。
- `scripts/`、`scripts-mac/`：当前构建与恢复工具。
- `scripts-windows/`：Windows/Python 跨平台只读监测工具。
- `tools/ars2-cli/`：Rust 编写的跨平台只读验收、报告与发布资产核验工具；新会话先读其 README。
- `output/`、`backup/`：本地构建和恢复材料，不进入 Git。
