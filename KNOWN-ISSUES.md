# ARS2 已知缺陷与适配边界

本文集中记录尚未修复、尚未适配或验证覆盖不足的事项。它是发布前的限制说明，不代表其中每项都已决定实施。已验证能力以 `PROJECT.md` 为准。

## 构建、发布与 OTA

### 已关闭：KI-01 / KI-02

- 构建、CI、Release、OTA 和文档已统一使用 `ars2-sysupgrade.img`，旧 `.bin` 不再生成。
- OTA 页面已提供可保存和清空的下载加速前缀；直连与代理拼接均通过真实下载、SHA-256 和 `sysupgrade -T` 验证。
- 升级会保留认证信息并更新受管 overlay 文件，避免旧页面遮挡新 ROM。

### 已关闭：KI-03

`v25.12.5-ars2.7` 已完成手动 tag 构建、固件签名、全部资产 SHA-256、真机 sysupgrade、stable/latest 发布和设备端 OTA 下载验证。当前镜像的 SHA-256 为 `7b340805e6d0238e42e37fc4e4d5646bbfe02660372569833b82184a20b5d4a2`。

设备通过本地 HTTP 服务取得同一份公开 Release 文件并完成 manifest、签名和 `sysupgrade -T`；由于 WAN 未上联，公网 API 和直连下载仍需上联后补验。

### 已关闭：KI-04

旧 WSL、诊断和整包写盘脚本已从 `scripts/` 删除；目录只保留当前构建、上游同步和签名 kmod 工具。

## 首页与硬件适配

### 已关闭：KI-05 / KI-06

- RTD129x thermal 驱动已按厂商传感器源码和同代 6.x 实现接入。真机连续读数正常，QuickStart 显示实际温度；85°C active fan trip、3°C 回差和 130°C critical trip 已注册。
- DTS 使用两段内存，排除 `0x98000000–0x981fffff` 的 MMIO/RBUS 窗口，同时保留厂商其他保留洞。真机约 4 GiB 可用，四核、3 GiB 逐页读写、eMMC、SATA、USB、温控和 Docker 回归通过；没有关闭内核 `ioremap` 的 RAM 保护。

### KI-07：硬件 NAT 不属于官方 ARS2 的已验证能力

当前双网口使用已移植的 L2 数据面和软件 NAT。官方内核配置同样为 `CONFIG_RTL_HW_L2_ONLY=y`，L3/L4、HW_NAPT 和 HARDWARE_NAT 均未编译，真机 ASIC netif 显示 `Routing disabled`。现有源码只有表操作和 hook 声明，没有完整协议栈 hook 实现。因此保持 `offload_enable=0`，不移植缺乏来源的 L3/L4 路径。证据见 `HARDWARE-EVIDENCE.md`。

### KI-08：调频和电源管理未完整适配

- 真实温度驱动的自动风扇控制已完成并验证。
- CPU 调频、电压调节和厂商 TEE 电源管理未实现。已有 OPP/电压表，但 6.12 缺少 SCPU PLL、I2C 控制器和 G2227 稳压器驱动，不能只添加 OPP 表。
- 不采用官方 G2227 poweroff 路径。反汇编和同代源码只确认 PMIC 位写入，尚缺 I2C/regmap 前置驱动，且官方说明关机后需重新插拔电源。

### KI-09：部分指示灯与按键功能未适配

- 红/绿系统灯可用。ISO 29 的标准 gpio-leds/netdev 实测没有实物变化，因此 WAN 灯未修复。只读寄存器对照发现 ISO 27/28 当前为 GPIO、官方为 `etn_led`；临时切换没有取得实物有效证据，模块已卸载且寄存器已恢复。
- 官方固件会向 LAN 的 RTL8211F 写入 LED 配置 `0x6c11`。完整 PHY ID 匹配已完成本地候选真机验收：启动日志、绿色链路、活动闪烁、拔线熄灭和插回恢复均通过；LAN 与 WAN 的闪烁频率和亮度差异由不同硬件灯控路径导致，不属于未修复缺陷。正式 stable 发布仍需使用 CI artifact 完成发布验收。
- 离线设备断电后时钟可能早于 CI 证书的 `validfrom`，此时验签会正确拒绝镜像。先把系统时间同步到当前时间，再执行 `sysupgrade -T`；不要用 `-F` 绕过。
- LAN 的 RTL8211F LED 写入目标、官方值和数据手册位域均已确认；当前候选只复现官方值，不试写其他组合。官方 `led-io` 没有读取者，MISC 11/12 实际是 I2C4 复用脚，不能作为 SATA 灯使用。
- reset/power 当前只记录输入事件，不执行重启、关机或恢复出厂。这是有意的安全默认，不是完整复刻官方行为。

### KI-10：USB 与存储的兼容性覆盖有限

RTL8153B 和当前 SATA 磁盘已验证，但 USB 供电映射仍沿用可用的 rescue 配置，与官方主系统描述不同。所有 USB/UAS 桥接设备、双口 SuperSpeed、第二 SATA 口和不同文件系统的兼容性未逐一证明。

## 安全与恢复

### 已关闭：KI-11

本地独立测试密钥和正式 CI 密钥均已完成真实签名镜像的 `sysupgrade -T` 和写盘升级。`ucert` 追加签名成功却返回 1 的上游问题已用精确补丁修复，失败路径仍返回非零。`v25.12.5-ars2.7` 包含固定 CI 公钥、`REQUIRE_IMAGE_SIGNATURE=1` 和写盘前重复验签，已完成 stable Release 和设备端 OTA 下载验证。

Release 同时附带从同一镜像生成的 `ars2-rescue-flash.sh`，并静态检查语法；没有在本次验证中实际进入 rescue 执行它。

APK 的 EC 签名与 OpenWrt usign/ucert 固件签名不同，不能混称。

### KI-12：升级不是原子 A/B，恢复测试只覆盖已验证场景

系统只有一套主 kernel 和 p1。已验证 p1 写入阶段断电后可通过 rescue 恢复，但这不证明所有写入时点都能无人值守恢复，也不证明不需要 TTL/rescue。

当前 rescue 守卫只识别绑定基线和已知失效表；未知主表会拒绝写入。跨版本、跨布局和恢复材料的长期兼容性需另行验证。

### KI-13：root 空密码是显式但高风险的当前选择

LAN 默认可管理，WAN 管理输入为 `REJECT`。空密码设备不得暴露到不受信网络，正式使用应设置密码并优先使用密钥登录。

## 验证与运行边界

### KI-14：长期稳定性和完整性能矩阵尚未完成

当前已有短时吞吐、隔离 netns 的 flowtable A/B，以及 15 分钟 LAN + Jellyfin + SATA 并发测试和后续数小时只读复查。flowtable 在隔离环境单流提升约 23%，但未默认启用；真实 WAN、PPPoE、双向 TCP/UDP、小包、复杂 VLAN、EEE、大量连接和 24 小时运行仍需验证。

Docker registry mirror 是可配置的外部服务，公共可用性不作保证。应用商店的在线内容、上游镜像和第三方容器同样不在本项目的可用性承诺内。
