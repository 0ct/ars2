# ARS2 硬件支持与网络实现

## 当前能力

ARS2 的板载 WAN/LAN L2 数据面已移植并通过真机验证，软件路由和软件 NAT 可用。stable 的四核 Cortex-A53 固定运行在 **800 MHz**（PLL 1.6 GHz、二分频）并提供只读时钟；本地候选已验证 800/900 MHz userspace DVFS。驱动或节点名中的 `hwnat` 是厂商网络栈名称，不代表 L3/L4 硬件转发已经生效。

| 接口 | 默认角色 | 官方拓扑 |
| --- | --- | --- |
| `eth0` | WAN，DHCP | HWNAT MAC4，成员掩码 `0x10`，嵌入式 GPHY，PHYAD4，VLAN 8 |
| `eth1` | LAN，加入 `br-lan` | HWNAT MAC5，成员掩码 `0x20`，外置 RTL8211F，PHYAD1，VLAN 9 |

官方设备树包含 RGMII 和 PHY 两侧延迟配置。不能机械替换为 `rgmii-id`，否则可能在两侧重复增加延迟。

## 驱动修复

`port/hwnat/rtl_nic.c`：

- `netdev_state_change()` 外部获取 RTNL，避免通知路径锁顺序问题。
- close 使用非阻塞 `cancel_work()`，避免持有 RTNL 时 `flush_work()` 自死锁。
- RTD1295 LAN 单播直接 TX；需要软件校验和的 `CHECKSUM_PARTIAL` 包先经过 `skb_checksum_help()`。
- `get_link_ksettings` 报告速率、双工和协商状态；`ndo_open` 触发 linkwatch，避免已有链路停留 `UNKNOWN`。

`port/gmac/r8169soc.c` 的 OCP helper 使用文件内 `static` 声明，消除 missing-prototype 警告；这不是功能开关。

## 真机验证

- WAN DHCP、默认网关、公网 IPv4/IPv6 正常；当前为 1000 Mb/s Full，并已完成真实 WAN 单/四流双向吞吐验收。Mac 有线客户端经 ARS2 的真实 IPv4/IPv6 HTTPS 均为 HTTP 200。
- LAN 客户端获得 `192.168.100.0/24` 地址，TCP 和 HTTP 正常。
- 独立 netns 验证 LAN→WAN ping、HTTPS 和软件 NAT。
- 未观察到持续增长的接口错误、RTNL WARN 或 kernel panic。
- LAN RTL8211F LED0/LED2 按官方 `0x6c11` 配置运行，启动日志、绿色链路、活动闪烁、拔线熄灭和重新插入恢复均已确认。间歇 50 Mbit/s UDP 的 6 轮测试中，每轮 3 秒流量对应活动变化，3 秒停止后稳定绿灯。
- LAN 与 WAN 的灯控路径和硬件计时器不同，闪烁频率及亮度不同属于实测硬件特性，不通过修改功能位调整。
- RPS 后 LAN 单流和四流的三轮中位数分别约 940.0 和 941.1 Mbit/s；真实 NAT 四流历史基线约 778 Mbit/s。
- 15 分钟 LAN + Jellyfin + SATA 并发约 936.1 Mbit/s，SATA、SMART 和容器正常；SATA 直读约 365.5 MB/s。

测试口径、CPU 核数和并发条件见 `PROJECT.md`。短时测试不等于长期稳定性证明。

## GPIO、存储和外设

| 功能 | 当前实现与边界 |
| --- | --- |
| 红/绿灯 | MISC GPIO 98/97，高有效；已验证 |
| 温控 | RTD129x 传感器，真实 CPU thermal zone 和 hwmon；连续读数及首页显示正常 |
| I2C / PMIC | DesignWare 轮询与 G2227；VERSION=0xdb，实际 DC2 电压可读回 |
| 受限 DVFS | 本地候选的 cpufreq-dt + userspace 支持 800/900 MHz；真实调频调压和 20 次往返通过 |
| 风扇/温控 | 标准 `gpio-fan` 85°C 启动、82°C 停止的控制路径已验证；当前设备未安装主动散热风扇，实际降温依赖受限 DVFS，不把 GPIO 状态当作物理风扇运行证据 |
| reset | MISC GPIO 100，低有效，`KEY_RESTART`；只记录事件 |
| power | ISO GPIO 5，低有效，`KEY_POWER`；只记录事件 |
| 内存 | 约 4 GiB；两段 RAM 排除 32 MiB MMIO 窗口，3 GiB 逐页读写通过 |
| SATA | Realtek AHCI/PHY；ata1 6.0 Gbps，原分区只读识别后按需挂载 |
| USB | 两个 DWC3/xHCI host，RTL8153/RTL8153B 维护网络可用；已实测千兆 DHCP 与 TCP。维护候选已真机验收 exFAT 和 SFTP，当前 stable `v25.12.5-ars2.8` 仍不含这些新增项 |
| eMMC | HS200，p3 overlay 持久化 |

按键默认不执行重启、关机、恢复出厂或写 flash。SATA 不使用未经确认的电源 GPIO。

## 未实现能力

实施顺序与验收标准见 [ROADMAP.md](ROADMAP.md)。

- L3/L4 硬件 NAPT/offload 未启用。
- SATA 活动灯和现代 LED trigger 的其他对应关系未完整建立；WAN 右侧绿灯及 LAN RTL8211F 官方灯效均已验证。
- 其他 DVFS 档位、自动 governor、跨分频切换和厂商 TEE 电源管理未开放；800/900 MHz 仅限已验收本地候选。
- 双向 TCP/UDP、小包、复杂 VLAN、EEE 和长期压力仍需独立验证。

任何硬件加速实验都必须保留可回退的软件 NAT 基线，并单独审计 conntrack、flow 和 RTNL 路径。

## 参考

- [ARS2 官方产品与使用文档](https://doc.linkease.com/zh/guide/easepi-ars2/)
- [iStoreOS ARS2 官方固件与更新记录](https://fw.koolcenter.com/iStoreOS/ars2/)
- [BPI-W2 同代时钟实现](https://github.com/BPI-SINOVOIP/BPI-W2-bsp/blob/rtk1296_ow/linux-rtk/drivers/soc/realtek/rtd129x/hw_nat/AsicDriver/rtd129x_clk.c)
- [BPI-W2 同代 rtl_nic.c](https://github.com/BPI-SINOVOIP/BPI-W2-bsp/blob/rtk1296_ow/linux-rtk/drivers/soc/realtek/rtd129x/hw_nat/rtl_nic.c)
- [ARS2 硬件移植证据核查](HARDWARE-EVIDENCE.md)

官方配置和真机符号证明 ARS2 的 HWNAT 为 L2-only，软件 NAT 是正确基线。BPI-W2 仅是同代参考，不是 ARS2 官方驱动逐字节同源证明。
