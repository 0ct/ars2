# ARS2 技术规格与验证状态

本文是项目当前技术事实源。只描述可复现配置、真机验证和明确限制，不记录调试流水账。

## 目标平台

| 项目 | 配置 |
| --- | --- |
| 设备 | LinkEase EasePi ARS2 |
| SoC | Realtek RTD1296，四核 Cortex-A53，aarch64 |
| 系统 | iStoreOS 25.12，`armsr/armv8` |
| 内核 | Linux 6.12.94 |
| 上游主树 | `d3e9c963ef8943602c8bade202af62185d0e16d5` |
| 官方参考 | iStoreOS 21.02.3 `r16974-17b7b13984` |
| 构建输入 | `upstream.lock` 固定主树和 9 个 feeds |

## 真机支持矩阵

| 功能 | 实现 | 验证结果 |
| --- | --- | --- |
| SMP | 私有 `rtk-spin-table` | `possible/present/online=0-3`，重启后保持四核 |
| 内存 | 两段 RAM，排除 32 MiB MMIO 窗口 | 约 4 GiB 可用；3 GiB 逐页读写通过 |
| WAN | 板载 `eth0`，DHCP | 公网 IPv4/IPv6、默认路由和 DNS 正常；当前 1000 Mb/s Full。真实 ARS2→Windows Wi-Fi 路径单/四流中位数为 701.117/828.984 Mbit/s 上传、673.617/767.474 Mbit/s 下载，接口 error 增量为 0；旧百兆外部因素排查已关闭，NAT/PPPoE 等矩阵仍独立验收 |
| LAN | 板载 `eth1` 加入 `br-lan` | 千兆全双工，客户端 DHCP、TCP、HTTP 正常 |
| NAT | 软件 NAT + RPS | Mac 有线客户端经 ARS2 的真实 GitHub IPv4、百度 IPv6 HTTPS 均为 HTTP 200；最终 CI 另完成临时 netns 客户端 NAT TCP，TTL=63、ASSURED conntrack 和单/四流双向三轮通过，临时网络已清理 |
| LuCI | 完整 LuCI、iStore、QuickStart、ttyd | 首页请求、链路显示、CPU 温度和页面升级校验通过 |
| DNS | 公共 DNS + 运营商 DNS | IPv4/IPv6、AAAA 和多路径解析正常 |
| Docker | Docker、Compose、containerd、runc | 容器跨升级和重启运行，存储位于 SATA |
| SATA | Realtek AHCI/PHY | ata1 6.0 Gbps，原 ext4 分区挂载，不格式化 |
| eMMC | HS200，p3 overlay | 配置和软件包记录持久化 |
| USB 维护网络及存储 | RTL8153B 驱动及固件 | Realtek RTL8153 已实测 SuperSpeed、千兆 Full、DHCP 和单/四流双向 TCP；Fanxiang FF958 U盘已实测原始读取。维护候选 run `47875528868` 已完成 exFAT 只读挂载、受控写入/读回/卸载和 SFTP 上传下载校验；当前 stable `v25.12.5-ars2.8` 仍不含 exFAT |
| LED | GPIO 红/绿灯；WAN netdev/PHY 路径；LAN RTL8211F PHY LED | 系统灯已验证；WAN 右侧绿灯的空闲常亮、活动连续闪烁、拔线熄灭和插回恢复均已实物确认；LAN PHY 1 页 `0xd04` 寄存器 16 写入 `0x6c11`，链路、活动及拔插恢复均已验证 |
| 温控与风扇 | RTD129x thermal + `gpio-fan` | 连续温度读数和 QuickStart 显示正常；85°C 启用风扇，3°C 回差 |
| 按键 | 轮询 GPIO + evdev | reset/power 仅记录事件，不自动重启、关机或恢复出厂 |
| 看门狗 | RTD119X restart | 正常重启多次验证 |
| 升级 | 强制 usign/ucert 验签的 ARS2 sysupgrade | 本地签名镜像的命令行校验与升级、配置保留和断电恢复通过；页面与命令行共用相同校验实现 |
| I2C / PMIC | ARS2 专用 DesignWare 轮询 + G2227 客户端 | VERSION=0xdb，DC2 selector 和实际 `cpudvs` 可重复读回 |
| 受限 DVFS | cpufreq-dt、userspace governor、800/900 MHz | 900 MHz/900 mV 与 800 MHz/875 mV 已验证；20 次往返和并发 ping 通过；合并候选已包含，正式 stable 不包含 |

QuickStart 首页“固件更新”指向 `/admin/system/flash`。当前用户配置的 WAN zone `input=ACCEPT` 必须保留，LAN 管理可用。

## 固件基线

### 当前 stable Release

`v25.12.5-ars2.8` 已完成 CI 构建、全部资产 SHA-256、正式公钥验签、真机 sysupgrade、rescue、24 小时稳定性、stable/latest 发布和公网直连下载校验。

| 对象 | 值 |
| --- | --- |
| sysupgrade SHA-256 | `2e3099d94969de7b40994fd4a8c4473129c5258dd012f54cd5c4adb58777b3fe` |
| sysupgrade 大小 | 155,904,803 B |
| kernel vermagic | `dd16a69e9d597ac1fce7aef6d6274046` |
| CI run | `47636718874` |
| 固件公钥指纹 | `bbd9fa16c5b13031` |

公网 Release 资产已逐项下载校验，直连镜像 SHA-256 与已验收 artifact 一致。设备端 `ars2-ota list` 可见新 stable；本次没有自动执行设备端 OTA 升级，因为设备已运行同一镜像。

### stable 真机验收版本

stable 验收时设备运行 CI run `47636718874`、提交 `9830eace667999a73da5f9e55385fc6cf54a6430` 的 stable，镜像 SHA-256 为 `2e3099d94969de7b40994fd4a8c4473129c5258dd012f54cd5c4adb58777b3fe`，kernel vermagic 为 `dd16a69e9d597ac1fce7aef6d6274046`。它不包含 DVFS，已完成正式 CI、签名/payload 校验、真机 `sysupgrade -T`、一次保留配置 sysupgrade 和自动重启，以及 kernel、22 扇区 DTB、p1、fw table 四段精确回读。四核、内存、网络、管理页面、SATA、USB、Docker/Jellyfin、温控和 LAN 性能回归通过；对应 rescue 已完成真实错误 payload 拒绝、正常 `WRITE_OK`、一次重启和恢复后四段/配置/应用验收。rescue 后正式 24 小时采样和 WAN 灯实物对应均已通过，已作为 `v25.12.5-ars2.8` stable/latest 发布。

旧本地候选 `bdce2580f7e4a3c018caec5d2deaf75ef3ef65891b08c23573565d25fd2329e3` 保留为独立 DVFS 回退基线，支持 I2C 轮询、G2227 读回和 800/900 MHz userspace DVFS；其真实调频调压、20 次往返和并发 ping 已验收，但不属于当前 CI 镜像。

旧合并候选 run `48905728102`、提交 `052bdede1bbf9eaa6e669b2fed2a671ca406c810` 的独立重采 `combined-final-24h-restart-20261214.jsonl` 已 PASS：288 条、86400 秒、0 次不可达，boot、800 MHz/875000 µV 和 userspace 基线不变，接口 error 与 SATA CRC 无增长，Jellyfin healthy；温度为 71.321–75.419°C。

当前真机运行 25.12.6 / Linux 6.12.94，来自最终 run `49401280435`、提交 `882bda8ecf31794dd60e65776810ab3eade27187`，boot ID 为 `c15530b2-f3b3-494e-99be-aeeaddb59220`；正式 CI、独立 artifact 校验和保留配置升级均通过。前一阶段 run `49369233325`、提交 `d90feaf…` 的 6.12.94 回退已修复 6.12.112 的 SATA 故障，随后实测的 Docker snapshotter 和 xfrpc 5.11.1004 修复也已包含在最终 run 中。OpenClash/Mihomo 的安装、有效/无效配置、DIRECT TCP/UDP、DNS、真实 IPv6、页面及停止恢复已验证，xfrpc 的真实 TCP/UDP 与 Lua CBI 页面也已验证。最终 24 小时采样正在进行，完成前不发布新 Release。

### 历史回滚基线

以下历史完整 Linux 构建的 `.img` 已实际 sysupgrade 并验证认证、配置、应用和受管文件同步，保留为旧设备回滚材料。正式 Release 以 `v25.12.5-ars2.7` 的 CI 产物和 SHA256SUMS 为准。

| 对象 | 文件 | SHA-256 | 大小 |
| --- | --- | --- | ---: |
| sysupgrade | `output/ars2-25.12-release-sysupgrade.img` | `7eb338a63209c320459b1e4804c73fe54586a7c9d271b78c216078660ca0b9b2` | 155,904,000 B |
| kernel | `output/ars2-25.12-kernel-release-hdrfix.bin` | `c932df1087da8a5f7eb0ec70e460343c3667b3d1f91ae5db6430e3c26937c4b3` | 21,672,448 B |
| DTB（对齐） | `output/ars2-dtb-release.pad.bin` | `620c1e306d5d179458059e976c3aa30b341ccb162e87bb872eb5e5c30a325f22` | 10,240 B |
| 主 fw table | `output/ars2-fwtable-release.bin` | `53651c10b4f6cb2910d3d169721c4b2c79f5600c4a956a263ab1285dcc533899` | 512 B |
| p1 | `output/ars2-p1-release.pad.img` | `3b681a3b9e27cee4faab5364c0a44cf6156d401a87a028a6202896c4b382cbd3` | 134,209,536 B |
| rescue 脚本 | `scripts-mac/flash_release.sh` | `989c281ba2eacd9809d136851171e69bdc46650f4d692450624089c33365c0e9` | 文本 |

integrated 和 quad-final 仅作为旧设备恢复材料。正式 Release 的线上产物仍以 CI 实际输出和 SHA256SUMS 为准。

## 关键实现

- **统一驱动集成**：`mac_integrate.sh` 在全新树或已有构建树中同步 eMMC、GMAC、SATA 和 HWNAT，确保 sysupgrade 使用的 kernel 包含启动盘驱动。
- **四核启动**：私有 `rtk-spin-table` ops 使用 `ioremap()`、32 位 `writel_relaxed()` 和 `sev` 启动次级 CPU。
- **完整内存**：两段 RAM 避开 32 MiB MMIO/RBUS 窗口，保留厂商其他内存洞；不关闭内核 `ioremap` 保护。
- **温控**：RTD129x 传感器使用厂商的两次 ARM 写入、18 位有符号读数和换算；85°C active trip 控制风扇。
- **链路状态**：`get_link_ksettings` 报告端口速率和双工，`ndo_open` 触发 `linkwatch_fire_event()`。
- **接收调度**：通过标准 `packet-steering` 平台钩子将 NIC IRQ 留在 CPU0，关闭 RFS 全局应用亲和表，纯 RPS 使用 CPU1–3，避免单流被送回 IRQ 核；schema 5 自动迁移。
- **CPU 频率与电压**：SCPU clock 提供动态只读 `recalc_rate`；本地候选另以 cpufreq-dt + userspace governor 支持已验收的 800/900 MHz，默认 DTS 不挂 CPU supply，两个 DVFS 开关默认关闭。
- **首页稳定性**：Unix socket 有界等待，i18n 请求有界取消，普通 GET 仅一次退避重试，POST 不重放。
- **页面升级**：独立 `flash_ars2.js` 避免旧缓存；页面 RPC 超时为 120 秒，只执行一次完整 `sysupgrade --test`；上传或 RPC 失败会关闭检查窗口并允许重试。ARS2 OTA 的状态变更复用 LuCI POST/token 校验，拒绝 GET 和无有效 token 的 POST。
- **DNS**：WAN/WAN6 配置国内公共 DNS 并保留运营商 DNS，`filter_aaaa=0`。
- **Docker 存储与恢复**：data root 位于 `/mnt/*` 时最多等待存储 45 秒；不可用则失败，不回退到 tmpfs。dockerd 异常退出后由 procd 按默认退避策略重启。
- **taskd 启动状态**：`task_add` 将 procd 注册失败返回给 LuCI；重复启动仍被拒绝，停止后可重新注册。
- **APK overlay**：以新 ROM 为基线合并真实 upper 应用，旧 kmod 不继承；索引原子替换并保留回滚副本。提交中断后保留首个一致备份，并由 pending 标记支持再次收敛。
- **OpenClash/Mihomo 安装恢复**：包脚本失败或核心复制中断后可重试；安装标记只在脚本未完成时触发卸载重装，已有用户配置不被覆盖，正常重跑不重复安装。
- **xfrpc 配置恢复**：所有 UCI section 先写入临时 ini，校验失败保留上一份可用配置，全部成功后原子替换；补丁器对重复执行保持幂等。

- **升级写入**：旧表失效后依次写 p1、DTB、kernel 和新表，每步 sync 和 SHA-256 回读。

## 性能

以下结果均在当前实测 **800 MHz CPU**（SCPU PLL 1.6 GHz、二分频）下取得；不能直接与官方 1.4 GHz 样本比较绝对性能。

| 场景 | 结果 |
| --- | ---: |
| LAN 单流 / 四流（纯 RPS，三轮中位数） | 约 940.0 / 941.1 Mbit/s |
| 800/900 MHz LAN 四流（上传 / 下载，三轮中位数） | 941.156/941.277 与 941.201/941.254 Mbit/s，均达千兆上限 |
| Windows↔ARS2 LAN 四流（800 MHz/1000 mV，上传 / 下载，三轮中位数） | 947.951/948.259 Mbit/s；接口 error 增量为 0 |
| 最终 CI 候选 LAN 四流（只读 800 MHz，上传 / 下载，三轮中位数） | 923.613/946.051 Mbit/s；相对上行基线回退 2.567%/0.233%，接口 error 增量为 0 |
| 最终 CI 候选真实 WAN→Windows Wi-Fi（单流上传 / 下载，三轮中位数） | 701.117/673.617 Mbit/s |
| 最终 CI 候选真实 WAN→Windows Wi-Fi（四流上传 / 下载，三轮中位数） | 828.984/767.474 Mbit/s；接口 error 增量为 0 |
| 最终 CI 候选 netns→NAT→Windows Wi-Fi（单流上传 / 下载，三轮中位数） | 621.428/476.735 Mbit/s |
| 最终 CI 候选 netns→NAT→Windows Wi-Fi（四流上传 / 下载，三轮中位数） | 770.933/753.157 Mbit/s；TTL=63、ASSURED conntrack，临时网络已清理 |
| LAN 双向 8 秒 5 轮（RPS 流哈希） | 高速轮约 874–937 Mbit/s/方向且无 drop；碰撞轮约 367–422，伴随单核约 98% 和 softnet drop |
| LAN→WAN NAT 单流 / 四流（历史基线） | 约 688 / 778 Mbit/s |
| 真实物理 NAT TCP 单流 / 四流（100 Mb/s 上联 + Mac 无线 WAN 侧） | 发送约 96.9 / 97.1，接收约 93.8 / 93.7 Mbit/s |
| NAT 64 B UDP 单流 / 四流（客户端与 NAT 同在 ARS2） | 发送约 14.6–15.1 / 49.6 Mbit/s；四流接收约 49.0，丢包约 0.91%，四核接近满载 |
| 15 分钟 LAN + Jellyfin + SATA 并发 | 约 936.1 Mbit/s，结束温度 82.27°C，SATA/SMART 与容器正常 |
| SATA 临时文件写入 / 读取 | 约 202.5 / 456.4 MB/s |
| 隔离 netns flowtable 单流 | 约 5.48 → 6.73 Gbps，未默认启用 |

Windows LAN 对照使用 Windows iperf3 3.22.1 与设备 iperf3 3.22，每轮 8 秒、四流、双向各三轮；原始 JSON 和前后计数保存在本地 `backup/lan-windows-20261206/`。上传三轮为 947.951、948.726、927.180 Mbit/s，下载为 940.598、948.259、948.386 Mbit/s；该结果只证明 Windows↔LAN 路径，不替代 WAN 侧吞吐验收。

最终 CI 候选升级后使用相同方法复测，上传三轮为 919.103、923.613、929.527 Mbit/s，下载为 942.743、946.051、948.658 Mbit/s；原始证据位于 `backup/ci-47636718874/lan/`。测试期间接口 error 和 SATA CRC 增量为 0，Jellyfin healthy，风扇在高温负载下正常启用。

真实 WAN 测试拓扑为 ARS2 `eth0` 经上联到 Windows Wi-Fi 端点，私网地址仅保留在本地证据；Windows 报告无线链路 1.2 Gbps。单流和四流双向各三轮、每轮 10 秒，原始 JSON、CPU、retransmits、前后计数和风扇证据位于 `backup/ci-47636718874/wan/`。该结果只关闭旧百兆外部因素，不替代 NAT/PPPoE 等矩阵。

NAT 对照使用临时 netns/veth 客户端和相同 Windows Wi-Fi 端点，原始 JSON、conntrack、TTL、前后计数及清理证据位于 `backup/ci-47636718874/nat/`；私网地址不进入公开文档。

这些是短时测试，不构成长期稳定性承诺。四核和 RPS 不代表硬件 NAT；flowtable 的真实 WAN 兼容性和长期稳定性仍需验证。物理 NAT TCP 路径受 100 Mb/s 上联限制，不代表设备最高 NAT 吞吐；64 B UDP 同时包含 ARS2 上的客户端发包开销，是纯转发能力的保守下限，不能据此断言小包上限。双向低速轮已定位到两个 TCP 流的 RPS 哈希碰撞：高速轮多核共同工作，低速轮一个 RPS 核约 98% 并产生 softnet drop。默认不通过增大 backlog 或包级轮询掩盖问题，以免增加延迟或 TCP 乱序。

## 明确限制

完整缺陷和适配边界集中维护于 [KNOWN-ISSUES.md](KNOWN-ISSUES.md)，后续修复依赖与验收标准见 [ROADMAP.md](ROADMAP.md)，资源优化边界见 [OPTIMIZATION.md](OPTIMIZATION.md)。

- L3/L4 硬件 NAT 未启用。
- CPU 热插拔和厂商 TEE 电源管理不在支持范围。stable 仅提供只读 800 MHz 时钟；本地候选的 800/900 MHz userspace DVFS 已验收，其他档位和自动 governor 未开放。
- CI 签名 stable Release、真实公网 OTA 下载和 LAN→WAN IPv4/IPv6 HTTPS 已验证。
- WAN 旧百兆外部因素已由真实 WAN 吞吐关闭；WAN 右侧绿灯的常亮、活动、拔线和插回也已全部实物验收。其余网络矩阵和 USB/SATA 覆盖限制不因这些结果自动消失。
- Docker registry mirror 可配置，公共镜像的可用性不作保证。

## 构建与发布

```sh
make prepare
make build
make verify
```

CI 使用独立下载、完整编译、产物校验和必要文件上传。tag 构建需要 `ARS2_SYSUPGRADE_SIGNING_KEY`，并校验固定的 usign/ucert 固件公钥。Release 只保留固件、manifest、SHA256SUMS、固件公钥和恢复脚本，不发布 APK/kmod 仓库。

公开仓库不包含私钥、现场地址或临时密码。设备恢复材料、构建产物和本地 authorized keys 不进入 Git。
