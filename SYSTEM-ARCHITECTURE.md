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
            DNS["dnsmasq<br/>当前精简版，未含 nftset"]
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