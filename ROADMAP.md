# ARS2 修复与验收路线图

本文把 `KNOWN-ISSUES.md` 中的限制转换为可执行任务。优先级表示实施顺序，不表示未验证功能已经失效。每项必须保留可回退版本；实际 sysupgrade、重启、断电和 rescue 均需当次授权。

## P0：下一版 stable 的发布门槛

### R0.1 完成最新候选的构建与真机闭环

**范围**：最新 main 中的 QuickStart、HWNAT、USB、`iso_reset`、恢复脚本和 ARS2-only 构建修改。

**下一步**：

1. 完成最新提交的 CI，检查 QuickStart Lua、镜像签名、内部 payload 和唯一 artifact。
2. 下载同一 run 的签名 `.img`，核对 SHA-256，执行真机 `sysupgrade -T`。
3. 备份当前 fw table、实际长度的 kernel/DTB/p1 和配置后，获得授权再升级。
4. 回归四核、内存、SSH、LuCI、QuickStart、双网口、SATA、USB、Docker、温度和重启。

**当前进展**：run `47636718874` 的 CI、签名/payload、真机 `sysupgrade -T`、保留配置升级、自动重启、四段回读、启动后功能/性能、对应 rescue、正式 24 小时采样和 WAN 灯实物对应均已通过；已作为 `v25.12.5-ars2.8` stable/latest 发布。

**完成标准**：写入四段回读一致；禁止区域不变；无新增内核异常；实物灯效和原有应用不回归；性能回退不超过 5%。

### R0.2 验证恢复而不是只验证脚本语法

**下一步**：用同一候选生成恢复材料，加入升级前和升级后已知 fw table/p1 哈希守卫，在有人值守的 rescue 中执行一次。

**当前进展**：最终 CI 定向脚本已在救援系统中真实拒绝错误 kernel，正常路径逐段回读后输出 `WRITE_OK`；一次重启后四段哈希、网络、配置和应用均恢复。未知表和未知 p1 拒绝由隔离演练覆盖，没有为测试故意破坏真实布局。

**完成标准**：脚本拒绝未知布局和错误文件；正常路径逐段回读成功；恢复后网络、配置和应用可用。中途失败不得自动连续重试或重启。

### R0.3 排除 WAN 百兆协商的外部因素

**下一步**：确认当前上联端口和线缆的千兆能力；2026-12-06 只读复检已为 1000 Mb/s Full，继续用 WAN 侧服务器做真实吞吐对照，保持当前驱动不变。

**当前进展**：真实 ARS2 eth0→Windows Wi-Fi 路径已完成单/四流、双向各三轮，所有中位数均超过 673 Mbit/s，接口 error 增量为 0，旧百兆外部因素排查已关闭。结果受 Wi-Fi 波动影响，不代表 NAT 或有线极限。

**完成标准**：记录协商速率、双工、误码和真实吞吐。若仍只有 100 Mb/s，再立项检查 GPHY/MDIO/时钟；不得强制设速掩盖问题。

### R0.4 完成基本稳定性门槛

**下一步**：在真实 LAN→WAN、SATA 和 Docker 负载下运行 24 小时，采样温度、内存、接口错误、SATA SMART/CRC 和服务状态。

**当前进展**：rescue 后的正式采样已通过：288 次、86400 秒、0 次不可达，最大间隔 309.6 秒；boot ID、800 MHz 和 1100000 µV 基线不变，接口 error 和 SATA CRC 增量为 0，Jellyfin healthy，严重内核日志为 0。结束时配置、双千兆、LuCI/QuickStart 和 OTA 正常。原始日志与报告为 `backup/ci-47636718874/ars2-ci-final-24h-20261206.jsonl`、`ci-final-stability-result.json` 和 `final-device-health.txt`。

当前合并候选的独立重采也已通过：288 条、86400 秒、0 次不可达、最大间隔 307.2 秒；boot、800 MHz/875000 µV 和 userspace 基线不变，接口 error 与 SATA CRC 增量为 0，Jellyfin healthy，温度 71.321–75.419°C。证据为 `backup/followup-20261207/combined-final-24h-restart-20261214.jsonl` 和 `combined-restart-stability-result.json`。

新增 Rust `trends` 子命令，可对多份 JSONL 输出内存、温度、负载、基线、服务和接口计数趋势。两份既有完整日志的分析与 `report` 均已实际通过；趋势结果用于发现后续诊断线索，不改变稳定性 PASS 的含义，也不把线性拟合当作泄漏证明。

**完成标准**：无 panic、死锁、持续错误增长或服务退出；结束时配置、网络、存储和 OTA 仍可用。

### R0.5 上游、OpenClash/Mihomo 与 xfrpc 集成候选

**范围**：同步锁定主树和 feeds，保留 ARS2 固定网络、签名升级、存储、看门狗和受限 DVFS；加入 OpenClash 的 fw4/nftables、dnsmasq-full/nftset 和完整依赖，以及 xfrpc/LuCI 的 TCP/UDP 支持。

**当前进展**：旧 run `49295328623` 已因 rpcd-mod-rrdns 的 CMake 旧策略失败，未生成 artifact。lucihttp、rpcd-mod-luci 和 rpcd-mod-rrdns 已纳入严格适配器，后两者的生产 APK 均在 Kiri 真实生成。官方 OpenClash `v0.48.002`、Mihomo `v1.19.35` 的尺寸和散列已锁定，核心 ARM64 可执行性及有效/无效 YAML 预检通过；20 个依赖的真实 defconfig 闭包通过。xfrpc 的真实 UCI TCP/UDP 配置生成和本地 frps 工具预检通过。上述均不等于真机部署或服务验收。

Kiri Ubuntu 24.04 的 `ars2-build` 已完成完整固件构建，最后一次恢复构建 5:15.51、退出 0；本地独立测试密钥签名后，验签、payload、布局、rootfs 和既有镜像检查通过，OpenClash/xfrpc 所需文件和 kmod 均存在。`make verify` 的 74 项测试及 ShellCheck 通过。临时测试签名镜像不用于真机，正式 artifact 仍须来自绑定新提交的 CI。第二台独立 `ars2-verify` 用于后续定向验证，不与全量构建共享可写树。

研究分支的 9 项本地改进已合入集成主线，合并提交为 `2209c2afa21865acc5dae81705fa8b6c79b600bf`。其中关闭 YJIT 消除了完整 Rust host 构建，两条 rpcd 的组件登记与实际 apply 调用链均已验证；并行签名准备、失败保存 ccache 和 Go 内容寻址 key 进入正式 CI 对照。

run `49347334721`、提交 `2209c2a…` 的正式 CI、artifact、定向恢复材料、设备验签、保留配置升级和四段回读均已通过。真机发现 Linux 6.12.112 下 SATA 双口持续 link down，Docker 遵守保护未写 tmpfs；该候选因此失败，不启动其最终 24 小时采样。当前内核 A/B 锁回旧候选已验收的 6.12.94，并匹配旧提交 `d3e9c963…` 的 generic/armsr 内核基线，保留上游用户态 `d981564d…`、OpenClash/xfrpc 和全部检查；80 项测试通过，Kiri 完整构建已在 7:27.12 内成功，独立测试签名、payload、布局、rootfs 和所需 kmod 检查均通过。

run `49369233325` 已升级真机并恢复 SATA。随后实测修复 Docker 27 的 containerd snapshotter 兼容、OpenClash 安装器可执行位、xfrpc 5.11.1004 协议数据及 Lua CBI 页面；OpenClash 的 DIRECT 功能、故障停止和共存回归通过。CI run `49392072351` 另暴露 host 缓存逐文件 touch 破坏 Autotools 依赖，现改为 host/dl 同 epoch，并已在 Kiri 真实通过签名前置。

最终 run `49401280435`、提交 `882bda8…` 已通过正式 CI、独立镜像校验、保留配置升级、四段回读、DVFS、final 服务回归及 OpenClash/xfrpc 页面复核。当前唯一剩余发布门槛是正在进行的最终 24 小时采样，日志为 `integrated-final-24h-49401280435.jsonl`。

Windows 防火墙未获管理员权限，因此 xfrpc 已使用同设备官方 ARM64 frps 0.72.0 验证真实 TCP/UDP；跨设备 LAN 拓扑仍标未测。采样完成前不改代码、不发布新 Release。

SATA 回归的一手源码研究已完成第一轮，结论为 INCONCLUSIVE。6.12.94 与 6.12.112 的首次 link down 是共有暂态，差异在于后续恢复窗口。`196bfdf…` 仅是 workqueue 路径弱候选，其他已审查 ATA/DTB/LED 差异没有形成根因证据。相邻的 6.12.111 基线已完成 Kiri 完整构建和独立签名镜像验收，实际 kernel release 为 6.12.111，payload、rootfs、布局和恢复包均通过。下一步只在主目标完成且当次授权允许时执行真机单步判别，再决定 111..112 或 102..103 的范围；只有真机恢复、磁盘枚举和挂载全部通过才算有效。

当前诊断工作树提供最小 MDIO 错误传播候选。初始化中的五组 `write_mdio_reg()` 调用均检查并返回错误，失败时记录 PHY 索引，成功路径的写入顺序和值保持不变。Kiri 使用已有 `/root/ars2-sata-111` 完整构建环境，在 `/root/ars2-mdio-error-propagation/kernel` 独立副本中完成目标 ARM64 对象编译，原树散列未变。行为测试和结构检查已通过，真机验证仍为 **not_tested**。该候选只关闭错误吞没造成的诊断缺口，不宣称修复 SATA 回归。证据见 `.audit/mdio-error-propagation-20261215.md`。

**边界**：没有真实订阅，使用 DIRECT 配置验证本地闭环；真实节点、订阅更新和 chnroute 标为未测/WIP。PPPoE 继续受真实账号条件限制。没有功率计时不推导功耗，未经多轮复现不修改 RPS/XPS。

### R0.6 完成 Dropbear CVE-2026-146431 候选的发布与真机闭环

**范围**：将当前 2025.89-r3 完整 backport 到 OpenWrt `93ddf3c2bff121497338718660fd3c68289826f7` 的 2026.95 包状态，保留授权文件、root 空密码兼容、现有 SSH 密钥/登录方式和 WAN `input=ACCEPT`。修复来源为 https://github.com/openwrt/openwrt/pull/27374 ，官方公告说明主要修复位于 bundled libtomcrypt。

**当前进展**：严格补丁和构建输入安全门已登记。Kiri 独立目录 `/root/ars2-dropbear-cve-2026-146431-r2` 的 `make verify` 通过 134 项测试，preflight 真实执行该补丁为 PASS；真实 `package/network/services/dropbear/compile` 生成 `dropbear-2026.95-r1.apk`，tarball 和 APK SHA-256 分别为 `931b8ed5…0ad36`、`653290d5…6945c`。同一 ARM64 二进制经 QEMU 完成临时 ED25519 host key、临时非 root 用户的公钥登录及命令执行，测试材料已清理。证据为 `.audit/kiri-dropbear-make-verify-r2.log`、`kiri-dropbear-preflight-r2.json`、`kiri-dropbear-compile-r2-relocated.log` 和 `kiri-dropbear-ssh-regression-r2.log`。这些结果不等于真机验收。

**下一步**：由绑定新提交的正式 CI 生成完整签名镜像；经当次授权后执行保留配置升级，复核 ED25519/RSA host key 和授权文件不变、缺失的 ECDSA host key 按上游规则生成，以及 root/既有密钥登录、命令执行和 WAN 管理路径。不得将本地 QEMU 结果当作稳定版验收。

**完成标准**：正式 artifact、签名、payload、真机升级与回读通过；授权文件和既有登录行为不回归；真机 SSH 与 WAN 路径通过后才可评估 stable 晋升。

## P1：核心使用体验与兼容性

### R1.1 WAN 灯物理对应与插拔联动

**已知证据**：官方使用 ISO 29、LED pattern 和 ISO 27/28 `etn_led`；当前 ISO 29 标准 netdev 实验无实物效果，但 WAN 活动时已有明显闪烁。

**下一步**：先记录当前未改寄存器时的链路、活动、拔插和颜色，再决定是否需要研究 ASIC 直驱或 pinmux。不得重复已无效的 ISO 29 试验。

**当前进展**：当前 CI 候选的实物验收已通过。WAN 右侧绿灯在链路空闲时常亮，真实 WAN 四流时与上游同步连续活动闪烁，停止后恢复；拔线熄灭，插回恢复常亮。只读日志同时记录 `Link detected` 和 `brightness` 的对应变化，未写 GPIO/pinmux/ASIC。证据为 `backup/wan-led-20261207/`。本项完成，不再重复 ISO 29 或 ISO 27/28 旧实验。

**完成标准**：明确实物灯位和信号来源；链路、活动、拔线、插回均通过；不回归网络性能。

### R1.2 完整网络场景矩阵

**范围**：PPPoE、双向 TCP/UDP、小包、大量连接、复杂 VLAN、EEE、IPv6 和 flowtable。

**WIP**：PPPoE 需要真实宽带账号，近期无法测试，保持 WIP，不宣称通过或失败，也不阻塞其他独立项目。

**已取得的真实 NAT 证据**：隔离 LAN 客户端经 ARS2 NAT 访问 Mac WAN 侧，ping TTL=63；TCP 单/四流跑满当前百兆上联；64 B UDP 单流受客户端 CPU 限制，四流发送约 49.6 Mbit/s、接收约 49.0 Mbit/s、丢包约 0.91%。临时 netns/veth 已清理。小包结果包含客户端开销，不能当作纯转发上限。

**最终 CI NAT 证据**：临时 netns/veth 客户端经 br-lan 和软件 NAT 到 Windows Wi-Fi 端点，网关 TTL=64、上游 TTL=63，conntrack 回程目的为 ARS2 WAN 且 ASSURED。单流上传/下载中位数 621.428/476.735 Mbit/s，四流 770.933/753.157 Mbit/s；接口 error、SATA CRC 增量为 0，Jellyfin healthy，临时 netns/veth/地址全部清理。客户端与 NAT 同 SoC，结果是保守下限，不代替独立物理客户端。

**下一步**：每项先建立软件 NAT 基线，再单独测试优化项。flowtable 必须先证明真实 WAN 的 conntrack、NAT、Docker 和重连行为。

**完成标准**：结果包含拓扑、轮数、中位数、CPU 分布和错误计数；优化不得牺牲连接跟踪或恢复能力。

### R1.3 USB/SATA 兼容性矩阵

**下一步**：按“枚举→供电→链路→吞吐→热插拔→长时间运行”测试双 USB、UAS、第二 SATA 和不同文件系统。

**当前进展**：Realtek RTL8153 已完成 SuperSpeed、千兆 Full、DHCP、单/四流双向 TCP、清理和板载 WAN 恢复，rx/tx errors 为 0。Fanxiang FF958 U盘完成 USB 2.0 枚举、exFAT 分区识别和 256 MiB 原始读取（约 40.9 MB/s），无 I/O 错误。当前 stable `v25.12.5-ars2.8` 缺 exFAT 驱动；维护候选 run `47875528868` 已完成 exFAT 只读挂载、受控测试文件写入/读回/删除/卸载和 SFTP 实际上传下载，校验一致且无测试期 I/O 错误。原始证据为 `backup/followup-20261207/usb/`、`sftp-test.sha256` 和 `storage-device-validation.json`。

**完成标准**：每种设备记录 VID/PID 或磁盘型号、链路速率、错误计数和挂载结果；失败项进入独立缺陷，不笼统标记整个子系统不可用。

### R1.4 定义按键的安全行为

**下一步**：先确定短按、长按和恢复出厂的交互及防误触策略，再实现。默认继续保持只记录事件，直到用户明确选择行为。

**完成标准**：误触不写 flash；恢复出厂需要明确长按时长和可见反馈；所有写盘路径仍可回退。

## P2：底层硬件能力与性能

### R2.1 CPU DVFS

这是独立项目，不能只添加 OPP 表。

**依赖顺序**：

1. 采集当前基线：已实测 CPU 为 **800 MHz**（PLL 1.6 GHz、二分频），空闲和负载下相同；G2227 DC2 实测为 **1000 mV**（selector 16），实际功耗仍未知，不能用 BogoMIPS 或频率反推电压；
2. 已完成独立只读 `clk-ars2-scpu.c` 及真机验收：启动注册 800000000 Hz，`clk_summary` 和标准 `clk_rate` 均读回 800 MHz，负载下相同，enable/prepare count 为 0；驱动没有 set_rate、enable/disable、PM 或寄存器写路径；
3. 复用主线 DesignWare I2C master，而非移植完整厂商状态机；已实测 comp_type=0x44570140、版本 1.14a，clock/reset 已就绪。为 ARS2 compatible 增加无 IRQ 轮询入口，并以第二段 DT 资源描述 mux 寄存器，只在该 compatible 下把 SCL/SDA mux 从 0 设为官方值 1；不伪造 GIC 中断、不改 PFUNC、不写 reset/clock gate。本地候选已完成完整构建和 sysupgrade/恢复包 payload 校验，并已通过保留配置的真机 sysupgrade 和启动验收。6.12 源码审计确认 `ACCESS_POLLING` 会跳过 `devm_request_irq`，轮询原始中断状态并处理同一传输状态机，超时路径为 `-ETIMEDOUT`，不存在无 IRQ 时等待 completion 的路径。后续 optional-IRQ 修正版也已纳入完整 DVFS 候选，启动日志中 I2C 控制器不再报告预期的 ENXIO；当前设备运行的是已完成 800/900 MHz 验收的版本；
4. 已实现无 regcache、无 MFD 子设备、无 poweroff 的 G2227 客户端，先读 VERSION，再读 DC2_NRMVOLT(0x10) 并核对 32 档电压表；默认配置不提供 set_voltage，DT 不挂 cpu-supply、不写 regulator 约束。只读版本已真机读回 VERSION=0xdb（rev219）、DC2 selector=16、cpudvs=1000000 µV，100 次连续读取一致。源码另有默认关闭的 `REGULATOR_ARS2_G2227_DVFS` 开关，提供档位校验、保留高位、I2C 错误传播、互斥和写后读回；在专用 DVFS 镜像中已完成真实 900 MHz/900 mV 和 800 MHz/875 mV 写入验证；
5. 核对 `pll_scpu` 的 lock、分频、旁路和调压时序；同代源码的只读寄存器映射已与 ARS2 实测完全对齐，动态只读 recalc 已验收。写路径存在 ready 错误被吞掉、外层忽略错误和可写 debugfs，不能原样移植。`CLK_ARS2_SCPU_DVFS` 默认关闭；专用候选只允许 800/900 MHz，保持二分频不变，SSC 按 update→频率→enable→ready 顺序执行，超时返回 `-ETIME`，成功后用 recalc 读回。真实 800→900→800 MHz 切换及 20 次往返均已通过。后续加固候选在写 SSC 前强制确认当前为二分频，否则返回 `-EOPNOTSUPP`，并用同一 spinlock 保护 recalc 的 PLL/分频读回，避免切换中的混合状态；该候选已完成默认完整构建、显式 DVFS 对象编译和默认对象逐字节恢复验证，恢复包已生成，但尚未刷入；跨分频 glitch workaround 和其他档位仍未开放。2026-12-15 并发审计又确认两个缺陷：`clk_hw_get_rate()` 只读 CCF 缓存，不能作为硬件读回；6.12 `clk_change_rate()` 丢弃 `.set_rate()` 错误，使 OPP 可能把失败当成成功。本分支已改为直接调用 `ars2_scpu_recalc_rate()`，并新增 `312-clk-propagate-rate-errors.patch` 传播错误、保留失败前的 `req_rate` 并发送 abort 通知。KUnit 故障注入在旧实现返回 0，在修复后返回 `-EIO`；全部 CCF KUnit 为 50 通过、22 跳过、0 失败，6.12.94 的 CCF 与 SCPU 对象编译通过。修复尚未刷入或做真机故障注入；
6. 接入 cpufreq-dt，逐档验证频率与电压；6.12 的 `dev_pm_opp_set_rate()` 已保证升频先调压、降频先调频，时钟错误传播依赖上一项的 CCF 修复。G2227 只修改 DC2_NRMVOLT 低 5 位、保留高位、传播 I2C 错误并读回 selector；DT 保留官方 800000–1187500 µV 约束和 boot-on/always-on。专用 DTS 只含官方 800/900 MHz、875/900 mV，四核共享 OPP 和 cpudvs；默认 DTS 不变。候选使用 userspace governor，启动保持 800 MHz，只有显式写 scaling_setspeed 才切换。真机已完成 900 MHz/900 mV、800 MHz/875 mV 及 20 次往返；并发网关 ping 25/25、0% 丢包，SATA CRC=0、Jellyfin healthy、无严重内核日志。完整证据在本地 `backup/dvfs-800-900-tested-20261206/`；其他档位仍需逐个验收；
7. 测试空闲/负载功耗、温度、网络吞吐和长时间稳定性。已完成 800/900 MHz 三轮四流 LAN 对比：上传中位数 941.156/941.201 Mbit/s，下载 941.277/941.254 Mbit/s，均达到千兆上限，900 MHz 没有吞吐收益。旧 DVFS 基线采样未完成 24 小时，且尚无功耗测量，不据此推断更高频率的收益；

I2C/G2227 候选的真机验收门槛：启动无总线超时或 panic；`0-0012` 绑定只读驱动；启动日志报告 VERSION 和 DC2 原始读数；`regulator_summary` 的 `cpudvs` 与 32 档表一致；SCPU 仍为 800 MHz，且网络、SATA、Docker 不回归。验收只执行读取，不能用 `i2cset`、regulator 写 sysfs 或 OPP 调频代替证据；失败时回退到只读 SCPU clock 基线。远程只读检查统一使用 `ARS2_SSH_KEY=/path/to/key scripts-mac/verify_i2c_g2227.sh`；脚本会等待 Jellyfin 健康检查最多 120 秒，避免启动暂态误报。该组合候选已完成真机 sysupgrade、完整脚本验收、100 次电压读取和四段 eMMC 哈希回读，证据保存在本地 `backup/i2c-g2227-tested-20261206/`。

完整 DVFS 候选的受控测试命令为 `ARS2_SSH_KEY=/path/to/key scripts-mac/test_dvfs_800_900.sh`。脚本只在 cpufreq-dt、userspace governor、精确的两个 OPP 和首次启动的 800 MHz/1000 mV 全部匹配时，才通过 scaling_setspeed 依次验证 900 MHz/900 mV 和 800 MHz/875 mV；不包含直接 PMIC/MMIO 写、刷机或重启命令。该测试已完成一次真实往返，并通过额外 20 次往返和并发 ping 验收；脚本中的 OPP 列表匹配已验证可处理尾部空格。

**完成标准**：每档频率和电压有读回证据；调频无 panic、数据损坏或网络回归；确实获得可测的功耗或温度收益。缺少时序资料时停止，不猜寄存器。

### R2.2 软件转发优化

**下一步**：先 profiling IRQ、RPS、checksum、skb 拷贝和锁竞争，再选择 flowtable 或驱动热路径优化。千兆链路决定了端到端不可能提升 100 倍。5 轮 8 秒双向测试已确认低速与 RPS 流哈希碰撞对应：高速轮多核共同工作且无 drop，低速轮单核约 98% 并出现 softnet drop。默认不增大 backlog 或做包级轮询；后续先确认硬件是否提供 RSS/多队列，测试报告也必须记录流数和 CPU 分布。

**C0/C1 本地切片**：`scripts-windows/ars2_network_reliability.py` 已把现有 RPS/softnet 记录转换为可重复运行的受控多流诊断。工具使用既有 iperf3 服务端，只在本机启动客户端，通过 SSH 读取 `/proc/net/softnet_stat`、接口计数器和 RPS/XPS；不包含配置写入或自动优化。JSON 保存拓扑、方向、轮数、流数、客户端/服务端端口、UTC 时间戳、吞吐、每核 softnet 与接口计数原值和增量，以及 RPS/XPS 一致性。对端服务端就绪后，可运行 `python scripts-windows/ars2_network_reliability.py --key /path/to/key --server 192.0.2.10 --direction bidirectional --rounds 5 --streams 4 --duration 20 --output .audit/rps-current-repro.json`。12 项本地行为测试和既有真实 iperf3 JSON 解析核对通过；另在 Kiri 用 iperf3 3.16 实际跑通上传、下载和双向调用，双向使用 8 个连接。该 loopback 验证只证明工具兼容真实 iperf3，不代表路由器性能或异常复现；真机执行为 **not_tested**，尚未据此复现或排除 softnet drop。

**C3 本地切片**：`scripts-windows/ars2_rx_drop_diag.py` 将 eth0 `rx_dropped` 的源码审计转换为可复跑的只读诊断。运行 `python scripts-windows/ars2_rx_drop_diag.py --key /path/to/key --duration 30 --output .audit/c3-rx-drop.json`。工具通过 SSH 读取 eth0、softnet 和 HWNAT ASIC Port 4 前后计数，从 `trace_pipe` 只捕获窗口内新增的 `skb:kfree_skb`，按 protocol、reason、location 聚合并输出确定性 JSON。协议映射包含未知 `0xfffa` 和 IEEE1905.1 `0x893a`。`quantity_match` 分别记录 `rx_dropped` 增量、`UNHANDLED_PROTO` 事件数、是否相等，以及是否存在正增量且相等；全局 tracepoint 没有接口字段，数量相等不能单独完成 eth0 归因，因此报告保留 `c3_status=INCONCLUSIVE`。

工具只在原 enable 为 0 时启用 `kfree_skb`，远程退出清理和本地最终清理都会恢复原值并读回。tracepoint 或 asicCounter 不可读、格式字段缺失、计数倒退或恢复失败都会返回失败 JSON。工具不清空旧 trace，不修改 `current_tracer`、trace buffer、RPS/XPS/backlog 或其他网络配置，不安装依赖，不启动 tcpdump，不生成流量。18 项本地行为测试覆盖解析、增量、协议映射、缺失字段、失败 JSON 和正常/失败/超时恢复；这些测试只验证工具行为。真机 trace 为 **not_tested**，尚无逐帧证据确认或排除 Linux `UNHANDLED_PROTO` 路径。

**完成标准**：相同拓扑三轮以上对比；真实 NAT 吞吐、延迟和 CPU 有改善；SATA/Docker 并发及 24 小时运行不回归。

## P3：可选能力和工程效率

### R3.1 PMIC 真正关机

只有在 I2C/G2227 前置驱动完成后实施，必须作为显式可选项。验收包括 SATA flush、SOFTOFF 和重新拔插电源恢复；不改变默认看门狗重启路径。

### R3.2 CI 缓存连续验收

至少连续三次记录 host/cache 命中、ccache 统计、总耗时和镜像正确性。若仍达不到 20–45 分钟热缓存目标，再评估 feeds 缓存或 runner；付费资源需单独确认。

### R3.3 软件包与依赖审计

依据实际安装清单、rootfs 文件大小和依赖链逐项判断。优先删除未使用且可独立排除的包，不删除 LuCI、iStore、QuickStart、Docker、签名和诊断必需组件。固定布局下的体积边界见 `OPTIMIZATION.md`。

## 暂不立项

- 无一手资料的 L3/L4 HWNAT hook 重建；
- 猜测 SATA 灯 GPIO、PMIC 位域或 PLL 时序；
- 默认开启 LinkEase/DDNSTO 等外联服务；
- 为追求体积数字改变 eMMC 布局或削弱固件签名；
- 未测量的“删一半代码”或端到端“100 倍性能”。
