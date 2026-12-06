# ARS2 官方固件与 install_a 技术参考

本文汇总官方 21.02.3、install_a 静态分析和当前实现的差异。反汇编结论来自静态只读分析，没有执行 install_a。函数名来自日志字符串，结构体语义仍可能包含推断。

## 官方参考版本

| 项目 | 值 |
| --- | --- |
| 官方固件 | `openwrt-21.02.3-r16974-17b7b13984-realtek-rtd129x-ars2-squashfs.install.img` |
| 官方公布 SHA-256 | `ffa26d14701eebf7a323aa66610c55ad04f88a4c325cea9668be8daf15bccb27` |
| 对应源码提交 | `17b7b13984454be9ccae46d7862af37504a3a98a` |
| 内核系列 | Linux 4.9 |
| rootfs | 128 MiB SquashFS |

官方设备规格为四核 RTD1296、4 GiB DDR4、8 GB eMMC、双千兆网口、双 USB 3.0 和 SATA/M.2 SATA。官方 DTS 使用 `rtd1296-4GB.dtsi`，内存范围为 `0xffff0000`。

## install_a 样本

| 项目 | 值 |
| --- | --- |
| 大小 | 945,668 B |
| SHA-256 | `6eafc9c10409d7b44c7be9032d43a897bc59ea398f44c0811292ccf66de91749` |
| 格式 | ELF32 little-endian ARM EABI5，静态链接，stripped |
| 入口 / main | `_start=0x111b8`，`main=0x107b4` |
| 可见版本串 | `DHC install_a (JH version), date:Jan 5 2018, time:14:18:01 REV:178738M` |

它是整机安装器，不是仅替换主系统的 sysupgrade。可写主/gold fw table、rescue、kernel、DTB、audio、MBR 和分区；是否写 bootcode 由配置决定。

### 参数与外部行为

- `-o UPGR____` 用于官方保留配置路径，但内部标志的完整下游作用未解出。
- `-r` 禁止安装器自行重启，由调用者处理。
- `-t`、`-z` 打印未实现；`-s`、`-b` 没有 switch 分支。
- 本地 tar 和 URL 安装都可触发解包、外部命令和写盘。
- 会调用 tar、dd、mount、umount、resize2fs 等外部程序；部分路径还包含 TEE、factory 和 NAND 工具。

### fw table 格式

主表 496 B、gold 表 288 B，均以 `VERONA__` 开头：

- offset 8：u32 校验和；
- offset 12：版本 2；
- offset 20/24/28：表容量、分区描述长度、固件描述长度；
- 32 B 头之后为 48 B 分区条目和 64 B 固件条目；
- 固件条目包含类型、RAM target、flash offset、原始长度、对齐长度和 SHA-256。

校验和为 `[12, 32 + 分区描述长度 + 固件描述长度)` 的逐字节累加。官方主/gold 的 9 个固件条目均与包内文件大小和 SHA-256 一致。

当前 ARS2 表为 3 个分区加 5 个固件条目，因此 `[12:496]` 正确。结构变化时校验范围必须同步，现有守卫会拒绝未知表。

### 关键静态路径

| 地址 | 功能与边界 |
| --- | --- |
| `0x11848` | 本地 tar 安装入口 |
| `0x1dee4` | 特定运行期条件下写入 `RESCUE__` 签名；实际偏移和消费者未知 |
| `0x2390c` | eMMC 安装流程，包含 gold、主固件、rescue 和 rootfs |
| `0x1dbe8` | 可向 eMMC boot0/boot1 的 `0x20800` 写四字节标记；是否被调用未知 |

官方整包可能重写 gold/rescue 和 MBR。官方 MBR 只有 p1/p2，没有当前设备使用的 p3 overlay。当前设备的 factory layout 与 2024 官方包偏移也不同，因此不能直接运行该安装器。

官方 `do_stage2` 不检查 `platform_do_upgrade` 返回值便继续卸载和重启；静态读码还显示 install_a 的 INSTALL FAIL 分支可能以 0 退出。当前 ARS2 实现采用旧表失效、逐段回读和致命错误不自动重启，故障语义更保守。

## 与当前 25.12 的主要差异

| 维度 | 官方 21.02.3 | 当前移植 |
| --- | --- | --- |
| 内核 / Docker | 4.9 / Docker 20.10 | 6.12.94 / Docker 29 |
| SMP | 四核 `rtk-spin-table` | 四核同一启动语义，已验证 |
| 内存 | 官方可见 4 GiB | 两段 RAM 排除 32 MiB MMIO 窗口；约 4 GiB 和 3 GiB 实际读写已验证 |
| 温控 | RTK thermal、85°C active trip、3°C 回差 | RTD129x thermal zone、同温层风扇控制和连续读数已验证 |
| 调频与调压 | G2227 + cpufreq-dt，官方 300–1400 MHz 表 | 本地候选仅开放已验收的 800/900 MHz userspace 切换；其他档位未开放 |
| 网络 | Realtek HWNAT，官方内核同样为 L2-only | 双口 L2 数据面和软件 NAT；无完整 L3/L4 hook 来源 |
| 升级 | install_a 整机写入 | 只写主表、kernel、DTB、p1 |
| 包管理 | opkg | apk，精确 ABI 的签名 kmod 仓库 |
| Docker 存储 | 默认可位于系统 overlay | 等待真实 SATA，失败不回退 tmpfs |
| 按键 | 可重启、关机或恢复出厂 | 仅记录输入事件 |
| DNS / IPv6 | 默认过滤 AAAA | 公共 + 运营商 DNS，AAAA 正常 |

官方独有的预装应用、远程服务、完整调频档位和旧电源管理路径不等于当前必须移植。尤其是 LinkEase/DDNSTO 等外联服务、破坏性按键和旧电源管理路径，不应未经审查默认开启。

## 已确认与仍未知

当前设备的只读备份已确认 eMMC boot0/boot1 为全零，主/gold 表可独立校验；没有依赖 install_a 的启动恢复。实际 p1 写入断电后，rescue 恢复已验证。

官方温度寄存器、换算和风扇温层已完成移植；4 GiB 也已通过显式排除 MMIO 窗口实现并完成真机验证。当前候选已具备 I2C/G2227 和受限 800/900 MHz DVFS 的真实证据；其他频率、跨分频、部分 HWNAT 能力以及若干 GPIO 与外壳灯的一一对应仍需源码、原理图或新的实测证据，不通过猜寄存器实现。

## 第一方来源

- [ARS2 官方文档](https://doc.linkease.com/zh/guide/easepi-ars2/)
- [官方固件、配置和更新记录](https://fw.koolcenter.com/iStoreOS/ars2/)
- [官方 r16974 源码提交](https://github.com/istoreos/istoreos/commit/17b7b13984454be9ccae46d7862af37504a3a98a)
- [官方 ARS2 DTS](https://raw.githubusercontent.com/istoreos/istoreos/17b7b13984454be9ccae46d7862af37504a3a98a/target/linux/realtek/dts-4.9/ars2.dts)
- [官方基础 DTSI](https://raw.githubusercontent.com/istoreos/istoreos/17b7b13984454be9ccae46d7862af37504a3a98a/target/linux/realtek/dts-4.9/rtd1296-base.dtsi)
- [官方 eMMC 布局](https://raw.githubusercontent.com/istoreos/istoreos/17b7b13984454be9ccae46d7862af37504a3a98a/target/linux/realtek/image/config/emmc_8gb.json)
- [官方升级 platform.sh](https://raw.githubusercontent.com/istoreos/istoreos/17b7b13984454be9ccae46d7862af37504a3a98a/target/linux/realtek/base-files/lib/upgrade/platform.sh)
- [OpenWrt sysupgrade 源码](https://raw.githubusercontent.com/openwrt/openwrt/openwrt-25.12/package/base-files/files/sbin/sysupgrade)
- [apk-tools 手册](https://raw.githubusercontent.com/alpinelinux/apk-tools/master/doc/apk.8.scd)

BPI-W2 和其他 RTD129x 项目只作为同代参考，不作为 ARS2 官方实现的同源证明。
