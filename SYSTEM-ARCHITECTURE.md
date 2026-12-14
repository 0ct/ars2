# ARS2 系统架构与集成边界

当前真机基线与待验收候选用文字和虚线区分；旧 SDK 只提供对照证据，不直接提供可安装模块。

```mermaid
flowchart TB
    ISP["上级网络 / Internet"]
    CLIENT["家庭客户端"]
    ADMIN["管理员与 Windows 测试机"]

    subgraph ARS2["EasePi ARS2 · RTD1296 · iStoreOS 25.12.5"]
        subgraph BOARD["板级硬件"]
            SOC["RTD1296 · 4× Cortex-A53 · 4 GiB RAM"]
            EMMC["8 GiB eMMC<br/>系统与持久化 overlay"]
            SATA["SATA 磁盘<br/>ext4 / Docker 数据"]
            USB["双 USB 3.0"]
            M2["M.2 SATA"]
            FAN["GPIO 风扇控制<br/>当前设备无主动散热风扇"]
            TEMP["SoC 温度传感器"]
            PMIC["G2227 PMIC"]
        end

        subgraph NET["网络接口与内核数据面"]
            WAN["eth0 · WAN"]
            LAN["eth1 · LAN"]
            BR["br-lan"]
            L2["Realtek HWNAT<br/>已知为 L2 数据面"]
            ROUTE["Linux 路由与软件 NAT"]
            FW["firewall4 · nftables"]
            DNS["dnsmasq<br/>当前真机精简版；候选 full/nftset"]
        end

        subgraph SERVICES["系统服务"]
            LUCI["LuCI / iStoreOS 管理"]
            DOCKER["Docker / containerd"]
            JELLY["Jellyfin"]
            LINK["LinkEase"]
            OC["OpenClash LuCI<br/>待完成安装"]
            CORE["Clash Meta 核心<br/>待完成部署"]
        end

        subgraph THERMAL["温度与调频"]
            THERM["thermal zone<br/>85°C 风扇启动 · 82°C 停止"]
            CPUFREQ["当前 800 MHz / 875 mV<br/>900 MHz / 900 mV 已完成受控验收"]
        end
    end

    subgraph SDK["21.02.3 SDK / 官方固件参考"]
        DTS["ARS2 DTS<br/>硬件描述、风扇、按键、LED、SATA/USB"]
        PACKAGES["设备包选择与固件 manifest"]
        STEERING["RPS/XPS 网络队列配置"]
        OPP["G2227 / OPP 频率电压表"]
    end

    ISP --> WAN
    WAN --> L2
    L2 --> ROUTE
    ROUTE --> FW
    FW --> LAN
    LAN --> BR
    BR --> CLIENT

    DNS --> CLIENT
    FW --> DOCKER
    SATA --> DOCKER
    DOCKER --> JELLY
    DOCKER --> LINK

    OC -. "DNS 与代理策略，集成待验收" .-> DNS
    OC -. "配置与服务控制" .-> FW
    OC --> CORE
    CORE --> ROUTE

    ADMIN --> LUCI
    ADMIN --> WAN
    ADMIN --> LAN

    TEMP --> THERM
    THERM --> FAN
    CPUFREQ --> SOC
    PMIC -. "电压调节能力，按已验收范围使用" .-> CPUFREQ

    SOC --- EMMC
    SOC --- SATA
    SOC --- USB
    SOC --- M2

    DTS -. "板级实现对照" .-> BOARD
    PACKAGES -. "包选择对照" .-> SERVICES
    STEERING -. "只作为待测参考" .-> NET
    OPP -. "不能直接移植旧内核档位" .-> THERM
```

## 挂载点与介质边界

当前挂载布局不是 eMMC 故障，也不应合并成只保留 `/rom`：

- `/rom` 是 p1 上只读 SquashFS，显示 100% 已用是正常设计；可写配置由 p3 的 `/overlay` 提供，`overlayfs:/overlay` 挂载到 `/` 是同一 overlay 的组合视图，不是另一份重复数据。
- `/tmp`、`/mnt` 和 `/dev` 是 RAM 中的 tmpfs，不是额外 eMMC 分区。`/mnt` 的 4 MiB 仅用于挂载点隔离，`/dev` 的 512 KiB 用于设备节点；`/tmp` 必须保留，签名 sysupgrade 解包校验、OpenClash/Mihomo 下载和临时测试都依赖它。
- `/mnt/sda2` 当前来自 SATA 磁盘，与 eMMC p3 是不同物理介质。Docker/Jellyfin 数据继续留在 SATA，避免把容器数据写入 eMMC 或在磁盘未挂载时静默落到错误位置。容器条目的 overlay 也只是同一 SATA 数据面的视图。
- 不为了消除挂载条目而合并分区，不改变 eMMC 布局，不把 overlay 移到依赖额外硬件的 SATA。永久保持 bootloader、rescue/gold rescue 不变，sysupgrade 不得破坏 rescue。

## 21.02.3 SDK 针对性对照

旧 SDK 仅用于理解 ARS2 原始设计。当前实现以 25.12.5 源码、当前内核 ABI 和真机读数为准。

| 对照项 | 旧 SDK 证据 | 当前处理 |
| --- | --- | --- |
| SATA | 两个 SATA 口声明 MISC GPIO 11/12 的 `led-io`，但没有可靠软件消费者 | 保留已验证 SATA 数据面，不猜写 SATA 灯 GPIO |
| USB | 禁用部分 EHCI/OHCI/U2 路径，保留 DWC3 | 当前 RTL8153 和 exFAT 已验证；双 USB 全速率与 UAS 仍属于未测矩阵 |
| eMMC/overlay | 旧设备定义采用 8 GiB 布局 | 当前 overlay 与恢复布局保持不变，Docker 数据继续位于 SATA |
| 风扇与温控 | MISC GPIO15、85°C active trip 和回差控制 | 当前保留 85°C/82°C 控制路径及 130°C critical trip；设备无实际风扇，不把 GPIO 状态当作物理散热证据 |
| LED 与按键 | MISC GPIO97/98 红/绿灯，GPIO 按键包 | 当前红/绿及 WAN 灯已验收；按键仅记录事件，不增加误触写盘行为 |
| RPS/XPS | eth0 RX=`a`、TX=`7`；eth1 RX=`5`、TX=`e` | 当前双口 RPS 均为 `e`；先采集多轮 softnet/IRQ/CPU，不照搬旧掩码 |
| OPP | 800 MHz=875000 µV，900 MHz=900000 µV | 与当前已验收值一致；1400 MHz 有 `opp-suspend`，不开放其他频点 |
| 设备包 | 旧定义含 kmod-tun、UAS、GPIO fan/LED 等 | 当前 fw4 使用 kmod-nft-tproxy 和 dnsmasq-full nftset，不使用旧 fw3 kmod-ipt-tproxy 路径 |
| 内存 | 旧 SDK 设置 `vm.extra_free_kbytes=102400` | 当前没有内存压力证据，不移植该值 |
| HWNAT | 厂商网络栈 | 维持已知 L2-only 边界，不启用 L3/L4 硬件 NAT |

当前集成候选另加入 OpenClash/Mihomo 的 fw4/nftables 依赖和 xfrpc/LuCI。xfrpc 上游页面的通用 `config xfrpc` 与启动脚本的 typed sections 模型不同，候选通过严格锚点补丁同时保留两者，并让页面启动开关直接控制 `common.enabled`；最终状态以 CI 和真机 TCP/UDP 验收为准。

`DEVICE_PACKAGES`、target 默认包和固件 `.manifest` 分别代表选择意图、依赖展开和实际安装内容，不能混用。若没有可信旧固件 `.manifest`，只记录证据缺失，不根据 SDK 目录推测旧镜像实际安装内容。

当前目标从旧 `realtek/rtd129x` 迁移到 `armsr/armv8`，但目标名称变化本身不是性能瓶颈证据。性能判断仍以真机 CPU、软中断、接口计数和负载数据为准。
