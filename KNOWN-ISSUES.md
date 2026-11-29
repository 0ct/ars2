# ARS2 已知缺陷与适配边界

本文集中记录尚未修复、尚未适配或验证覆盖不足的事项。它是发布前的限制说明，不代表其中每项都已决定实施。已验证能力以 `PROJECT.md` 为准。

## 构建、发布与 OTA

### KI-01：sysupgrade 产物契约不一致

**级别：高，发布阻断项。**

预期使用 `.img` 作为升级镜像，且 `ars2-sysupgrade.bin` 应已停止生成；但当前 tag 的 `ref/armsr-image-Makefile` 仍包含 `IMAGES := sysupgrade.bin`，`ars2-ota` 也固定使用 `ars2-sysupgrade.bin`。

这不是单纯修改 README 后缀的问题。需要统一：

- OpenWrt image Makefile 和实际生成文件；
- CI 校验路径、artifact 和 Release 文件名；
- manifest 字段、SHA256SUMS、OTA 下载名和设备校验；
- README、PROJECT 和 UPGRADE 中的示例。

在完成前，不能认定 tag 的 CI/Release/OTA 链路可用。

### KI-02：GitHub OTA 默认直连，缺少加速器配置

当前默认下载地址为 `https://github.com/.../releases/download/...`，版本查询使用 `https://api.github.com/...`。在部分网络中可能超时或失败。

需要支持可配置的下载加速前缀，例如 `https://gh-proxy.com/`，同时保留直连回退和自定义地址。Release 下载与 GitHub API 查询应分别处理，不能假定一个代理同时支持两者。不得为了绕过错误而关闭 TLS 校验。

### KI-03：首个 tag 尚未完成 CI/Release/OTA 闭环

`v25.12.5-ars2.1` 已创建，但 CI 改为手动执行，当前没有 stable Release。只有 tag 构建成功、资产校验通过、真机验收并晋升 stable 后，OTA 才会列出该版本。

本地候选通过 `sysupgrade -T` 不等于线上 Release 已验收；本地候选哈希也不能代替 CI 产物哈希。

### KI-04：旧实验脚本仍存在

`scripts/` 中仍保留早期 WSL、诊断和整包写入脚本，可能使用旧地址或旧布局。当前入口和 `scripts/README.md` 已明确禁止直接用于设备，但更稳妥的长期处理是移除或隔离这些脚本。

## 首页与硬件适配

### KI-05：CPU 温度仍未知

当前系统没有 CPU thermal zone，只有 gpio-fan 的 cooling device/hwmon。QuickStart 显示“—”是避免伪造读数，并不表示温度功能已经实现。

需要找到可确认兼容的 RTD1296 传感器驱动、寄存器和标定依据，再接入 thermal zone 与风扇 cooling map。没有证据前不显示 0℃ 或猜测温度。

### KI-06：仅暴露低 2 GiB 内存

官方规格为 4 GiB，当前为避免 `0x98000000` 外设窗口问题只暴露低 2 GiB。官方厂商内存重映射机制尚未掌握，不能直接扩大 DTS memory 范围。

### KI-07：硬件 NAT 未适配

当前双网口使用已移植的数据面和软件 NAT。L3/L4 硬件 NAPT/offload 未启用，不能将驱动名 `hwnat` 或官方配置项当作硬件加速已经生效。

### KI-08：风扇、调频和电源管理未完整适配

- 没有真实温度驱动的自动风扇控制。
- CPU 调频、电压调节和厂商 TEE 电源管理未实现。
- 不采用官方 G2227 poweroff 路径；其关机后需要重新插拔电源的限制仍需单独评估。

### KI-09：部分指示灯与按键功能未适配

- 红/绿系统灯可用，但官方网口灯和 SATA 活动灯未完整适配。
- reset/power 当前只记录输入事件，不执行重启、关机或恢复出厂。这是有意的安全默认，不是完整复刻官方行为。

### KI-10：USB 与存储的兼容性覆盖有限

RTL8153B 和当前 SATA 磁盘已验证，但 USB 供电映射仍沿用可用的 rescue 配置，与官方主系统描述不同。所有 USB/UAS 桥接设备、双口 SuperSpeed、第二 SATA 口和不同文件系统的兼容性未逐一证明。

## 安全与恢复

### KI-11：没有强制 sysupgrade 签名信任链

manifest 和 SHA-256 只能发现损坏或不一致。设备有 `usign`，但没有 `ucert`，当前未启用 `REQUIRE_IMAGE_SIGNATURE`。

APK 的 EC 签名与 OpenWrt usign/ucert 固件签名不同，不能混称。启用强制签名前必须同时解决密钥持久化、公钥预置和旧系统迁移。

### KI-12：升级不是原子 A/B，恢复测试只覆盖已验证场景

系统只有一套主 kernel 和 p1。已验证 p1 写入阶段断电后可通过 rescue 恢复，但这不证明所有写入时点都能无人值守恢复，也不证明不需要 TTL/rescue。

当前 rescue 守卫只识别绑定基线和已知失效表；未知主表会拒绝写入。跨版本、跨布局和恢复材料的长期兼容性需另行验证。

### KI-13：root 空密码是显式但高风险的当前选择

LAN 默认可管理，WAN 管理输入为 `REJECT`。空密码设备不得暴露到不受信网络，正式使用应设置密码并优先使用密钥登录。

## 验证与运行边界

### KI-14：长期稳定性和完整性能矩阵尚未完成

当前已有短时吞吐和 5 分钟 NAT + Jellyfin + SATA 并发测试，但长期运行、双向 TCP/UDP、小包、复杂 VLAN、EEE、大量连接和多机型外设覆盖不足。

Docker registry mirror 是可配置的外部服务，公共可用性不作保证。应用商店的在线内容、上游镜像和第三方容器同样不在本项目的可用性承诺内。
