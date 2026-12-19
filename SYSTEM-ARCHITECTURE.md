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

## 21.02.3 SDK 板级硬件对照

旧 SDK 对照范围仅限 ARS2 板级目标、硬件接口、DTS/启动内存、存储布局、温控/LED/按键、网络队列和 OPP。用户指定的一手发布配置 `https://fw0.koolcenter.com/iStoreOS/ars2/config.buildinfo` 已取回并归档为 `backup/overnight-20261214/sdk-21.02.3/config.buildinfo`，大小 19,543 B，SHA-256 为 `f9ae10b129cf8949ad51633856ff67b4cd9113e95083d9c83a5a3f10dcd81349`。其中明确选择 `CONFIG_TARGET_realtek_rtd129x` 与 `CONFIG_TARGET_DEVICE_realtek_rtd129x_DEVICE_ars2`；结合 `TECHNICAL-REFERENCE.md` 锁定的官方镜像/源码资料，可确认旧代际为 Linux 4.9、Realtek RTD129x 目标。配置亦显示 USB DWC2/DWC3、EHCI/OHCI、USB2/USB3、storage extras 和 exFAT 等板级构建选项。该文件是发布构建配置，不是旧 SDK 完整 `.config`，也不是镜像 `.manifest`；选项只能表示构建配置选择，不能单独证明最终安装镜像文件集合。

| 板级对照项 | 官方 21.02.3 一手参考 | 当前 25.12 ARS2 处理 |
| --- | --- | --- |
| target / kernel / DTS | `realtek/rtd129x` / Linux 4.9；官方 ARS2 DTS 与 4 GiB RAM 定义见 `TECHNICAL-REFERENCE.md` | `armsr/armv8` / Linux 6.12.94，使用 ARS2 专用 DTS；不移植 4.9 二进制模块 |
| USB host 路径 | `config.buildinfo` 中选择 DWC2/DWC3、EHCI、OHCI、USB2/USB3 与存储扩展配置；表示旧发布配置的选择意图 | 当前控制器/DTS 由 6.12 ARS2 树维护；RTL8153、exFAT 已测，双口完整带宽/UAS 矩阵仍未全覆盖 |
| eMMC / overlay / rescue | 官方 8 GB eMMC 与旧 21.02 安装器布局；install_a 可写范围含主/gold/rescue 等多个区域 | 当前 p3 overlay 与固定分区保护边界保持不变；sysupgrade 只写允许的 kernel/DTB/p1/fw table，rescue 保留，Docker 数据留在 SATA |
| SATA / 外设 | 官方 DTS 声明 SATA/M.2 SATA；其 GPIO `led-io` 无可靠软件消费者证据 | 保留当前已验收 SATA 数据面，不猜写 SATA LED GPIO |
| 风扇 / thermal / GPIO LED / 按键 | 官方 DTS/只读资料记录 85°C active trip、回差和 GPIO 引脚功能 | 当前 thermal zone、85/82°C 控制路径与 130°C critical trip 保留；无实际风扇时不把 GPIO 状态当物理风流；已确认灯效按实测维护，按键不执行破坏性操作 |
| RPS / XPS | 官方旧 NIC 队列掩码 eth0 RX=`a`、TX=`7`；eth1 RX=`5`、TX=`e` | 当前 RPS=`e/e`，XPS sysfs 空/无节点按实际记录；不照搬旧掩码，先以多轮 softnet/IRQ/CPU 证据决定 |
| CPU OPP / PMIC | 官方表含 300–1400 MHz；ARS2 专用已知参考 800 MHz=875 mV、900 MHz=900 mV，另有 suspend OPP | 当前集成候选只构建并限制 800/900 MHz userspace OPP；当前设备 PMIC 读回 1000 mV 有独立专项未决，不据旧 SDK 直接归因或开放其他档位 |
| HWNAT | 官方 ARS2 配置为 L2-only | 当前保持 L2 + 软件 NAT，不启用 L3/L4 offload |
| 内存参数 | 官方 config 设 `vm.extra_free_kbytes=102400` | 当前无足够内存压力证据，不移植该参数 |

### 对照范围与证据限制

这次板级对照使用官方 `config.buildinfo`、锁定的官方固件/DTS/源码资料、当前 ARS2 config/DTS/image Makefile 和真机只读采样；未进行 21.02.3 SDK 编译。用户明确不要求对照 OpenClash/xfrpc 旧 SDK 包依赖或版本兼容，故不把它们纳入此表；两项组件后续按当前 feeds/候选固件选择性打包和真机验收处理。`config.buildinfo` 不能替代旧镜像 `.manifest`，因此不据其推断旧官方镜像实际安装的所有包。



`DEVICE_PACKAGES`、target 默认包和固件 `.manifest` 分别代表选择意图、依赖展开和实际安装内容，不能混用。若没有可信旧固件 `.manifest`，只记录证据缺失，不根据 SDK 目录推测旧镜像实际安装内容。

当前目标从旧 `realtek/rtd129x` 迁移到 `armsr/armv8`，但目标名称变化本身不是性能瓶颈证据。性能判断仍以真机 CPU、软中断、接口计数和负载数据为准。
