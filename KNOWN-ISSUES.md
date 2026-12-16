# ARS2 已知缺陷与适配边界

本文只描述**当前仍存在的限制**。已关闭的问题、已验证能力和正式版本哈希见 `PROJECT.md`；修复顺序与验收标准见 `ROADMAP.md`；官方实现的一手证据见 `HARDWARE-EVIDENCE.md` 和 `TECHNICAL-REFERENCE.md`。

“未验证”不等于“已确认不能使用”。当前 stable 与最新开发候选也必须区分：候选中的修复在对应 CI、真机升级和发布验收完成前，不属于 stable 能力。

## 硬件功能差距

### KI-16：上游 6.12.112 的 SATA 回归已通过回退修复，最终长稳仍在采样

- run `49347334721` 的 6.12.112 真机在 sysupgrade 后持续报告两个 SATA 口 `link down`，2 TB 数据盘未枚举，Docker/Jellyfin 因而不可用；USB exFAT 和 eMMC overlay 正常。DTB 与旧候选逐字节一致，厂商 SATA 源码和 SATA 配置没有针对性删减。
- Docker 存储保护按预期拒绝在 `/mnt` tmpfs 创建数据目录，没有通过改路径或关闭检查掩盖故障。
- 回退到 6.12.94 及旧提交 `d3e9c963…` 的匹配 generic/armsr 基线后，run `49369233325` 的真机 SATA 挂载、SMART/CRC 和 DVFS 均通过。新版通用或看门狗补丁不能直接套到旧 tar；看门狗文件直接保留旧 ARS2 合格提交版本。
- 当前还在最终集成收尾：Docker 27 需显式启用 containerd snapshotter 才能读取旧数据；xfrpc 已升至有 frps 0.72 兼容测试的 5.11.1004，修复新旧 UCI 段重复，并以 Lua CBI 替代无法加载的旧 JS 页面。这些后续修改已进入 run `49401280435` 并完成最终升级和功能回归；24 小时采样完成前仍不视为新的 stable。
- 6.12.112 根因研究目前为 **INCONCLUSIVE**。首次约 11 秒的双口 link down 在 6.12.94 同样出现，6.12.94 随后在约 35 秒恢复并挂载，而 6.12.112 未恢复。`196bfdf…` 的 workqueue 调整只是经过恢复路径的弱候选，不能在无真机对照时宣称修复。6.12.111 已在 Kiri 完成完整构建、测试签名、payload、rootfs、布局和恢复包校验；实际 vermagic 为 `c579bd7571f73bbc42c72c888616094a`，本地测试镜像 SHA-256 为 `0a676cfa0b0a2e52815386b7c58ca4a5d42324dabc76e8e3f28dd2783375a910`。该镜像不是正式 CI 资产，未执行真机升级；真机验证前保持当前回退，不改变冻结设备。
- 本工作树加入最小 MDIO 错误传播候选。原 `phy_rtk_sata_init()` 忽略 `write_mdio_reg()` 的超时错误，仍打印 `init phy OK` 并返回成功，形成根因诊断缺口。候选逐次传播初始化写入错误，失败日志包含 PHY 索引和错误码。该缺口不是已确认的 SATA 回归根因。行为测试、源码检查和独立 ARM64 对象编译已通过，尚未执行真机验证。
- 侧分支恢复审计另外确认，OpenClash 包脚本失败后可重试且保留配置，APK overlay 提交中断后不覆盖首个备份，xfrpc 配置校验失败不替换上一份可用 ini。这些修复尚未进入真机或 stable，不能把本地/Kiri 行为测试当作设备验收。

### KI-08：CPU 调频、调压和厂商电源管理未完整适配

- 官方 21.02.3 提供 `cpufreq-dt`、300–1400 MHz OPP 和 G2227 `cpudvs` 调压路径；当前 25.12 已用只读寄存器探针实测为 **800 MHz**（SCPU PLL 1.6 GHz、分频 2），空闲和约 936 Mbit/s 吞吐负载下均为 800 MHz。
- 当前缺少覆盖官方全部档位的 RTD129x DVFS，但 800/900 MHz 已完成真实调频调压验收。G2227 VERSION=0xdb，首次启动读回 1000000 µV；专用候选在 900 MHz 时为 900000 µV，回到 800 MHz 时为 875000 µV。20 次往返、25/25 并发网关 ping、SATA CRC=0、Jellyfin healthy 均通过。主线合并候选已补齐通用 CPUFreq、OPP、userspace 和 olddefconfig；默认 DTS 仍不挂 cpu-supply，不得据此直接开放其他频率。
- 2026-12-15 底层审计确认旧候选的 SCPU 读回误用 CCF 缓存，且 Linux 6.12 CCF 会把 `.set_rate()` 错误隐藏为成功。本研究分支已修复直接寄存器读回和 CCF 错误传播，并通过 KUnit 故障注入及对象编译；这些修改尚未进行真机切换、超时或故障注入验收，状态为 **not_tested**，不改变既有 stable 或当前设备的验收结论。
- 官方采集证明最高档为 1400 MHz、1.1 V，但官方空闲时的实际 governor 和降频分布尚未采集，因此不能直接宣称当前性能或功耗一定更差。
- G2227 SOFTOFF 未实现。官方路径要求关机后重新拔插电源，不适合作为默认关机行为。
- 真实温度和 85°C/82°C 风扇控制路径已完成验证；当前设备没有主动散热风扇，不能将 GPIO 控制状态当作实际风扇转动证据，散热优化以 DVFS 实测为准。

### KI-09：部分指示灯和按键行为未完整复刻

- 红/绿系统灯、LAN RTL8211F 和 WAN 右侧绿灯均已验收。WAN 实物在空闲时常亮、活动时连续闪烁、拔线熄灭、插回恢复，且与 netdev `brightness` 和链路状态一致。ISO 27/28 `etn_led` 与 ISO 29 的历史信号研究保留为证据，不再需要为当前灯效猜写寄存器。
- 早期标准 ISO 29 `gpio-leds/netdev` 实验没有实物效果，但当前 CI 的既有 netdev/PHY 路径已实物通过，不重复历史无效试验。不得为试灯猜写 ASIC 或 pinmux 位域。
- reset/power 当前只记录 `KEY_RESTART` 和 `KEY_POWER`，不执行重启、关机或恢复出厂。这是安全默认，但确实不同于官方行为。
- 官方 `led-io` 没有软件消费者，MISC 11/12 实际是 I2C4；不能把 SATA 活动灯列为“官方已有、当前缺失”的确定功能。

### KI-10：USB 与存储兼容性覆盖有限

已验证当前 RTL8153B 和当前 SATA 磁盘。新增 RTL8153 在另一 USB 口完成 SuperSpeed、千兆 Full、DHCP 和 TCP 吞吐，Fanxiang FF958 U盘完成 USB 2.0 枚举及原始读取。当前 stable `v25.12.5-ars2.8` 没有 exFAT 内核驱动；维护候选 run `47875528868` 已完成真机只读挂载、受控写入/读回/卸载及 SFTP 上传下载，原始证据为 `backup/followup-20261207/usb/` 和 `storage-device-validation.json`。以下组合尚未逐一证明：

- 双 USB 口的 SuperSpeed 和不同供电负载；
- 不同 USB/UAS 桥接芯片；
- 第二 SATA 口；
- 不同文件系统及长时间挂载、卸载和异常断电。

USB VBUS 映射沿用当前可用的 rescue 配置，与官方主系统描述不同。新增设备测试失败时应先确认供电和枚举，再判断驱动问题。

## 网络与性能边界

### KI-14：长期稳定性和完整性能矩阵尚未完成

- WAN 旧记录为 100 Mb/s Full；当前为 1000 Mb/s Full，并已通过真实 ARS2 eth0→Windows Wi-Fi 吞吐验收。单流上传/下载中位数 701.117/673.617 Mbit/s，四流为 828.984/767.474 Mbit/s，接口 error 和 SATA CRC 增量为 0，R0.3 的旧百兆外部因素排查已关闭。无线 TCP retransmits 和吞吐波动如实保留，不能据此宣称有线千兆上限或 NAT/PPPoE 矩阵通过。
- 已有真实 IPv4/IPv6 HTTPS、真实 NAT TCP 和 64 B UDP、短时吞吐、15 分钟 LAN + SATA + Docker 测试，以及最终 CI rescue 后通过的正式 24 小时采样。PPPoE、完整双向 TCP/UDP 矩阵、更完整的小包与大量连接矩阵、复杂 VLAN 和 EEE 仍未完成。5 轮双向测试的低速轮已定位到 RPS 流哈希碰撞和对应 softnet drop，不是物理接口 errors。另一次性能测试累计的 eth1 813 个 dropped 与 softnet CPU2 精确对应；随后对 e/f/c 三种 RPS mask 各做一轮四流下载，均约 941 Mbit/s 且 drop 增量全为 0，未复现碰撞，已恢复 e，不据此修改默认配置。2026-12-14 又在当前合并候选的固定 e/e、800 MHz/875 mV 下完成五轮 20 秒双向四流 WAN 对照，softnet drop、time_squeeze 和接口 error 增量均为 0；上传/下载中位数为 437.271/409.434 Mbit/s，存在波动但没有证据把它归因于 RPS。原始记录和统计为 `backup/overnight-20261214/rps-current-baseline/`、`rps-current-baseline-report.json`。本地受控复现工具已落在 `scripts-windows/ars2_network_reliability.py`，只读采集 RPS/XPS、softnet 和接口计数；Kiri 中的真实 iperf3 3.16 loopback 上传、下载和双向调用已通过，但这不验证路由器行为；真机执行仍为 not_tested，不新增已复现结论。
- 只读 SCPU 基线的空闲采样发现 eth0 `rx_dropped` 随上游二层背景流量周期性增加；一对照窗口中组播增加 49、dropped 增加 41，而 softnet drop、rx_errors、rx_missed_errors 均为 0。tcpdump 报告 0 kernel dropped，抓到上联 ARP 扫描突发、IEEE1905.1、SSDP 和未知 Ethertype 0xfffa，网关 8/8 ping 成功且平均 0.568 ms；随后单独抓取 60 个 ARP 时 dropped 增量为 0，排除了 ARP 批次直接导致计数增长。当前只能归类为 HWNAT 驱动的二层过滤/计数语义待确认，不能据此认定数据面故障，也不能用增大 backlog 掩盖；最终 CI 的 24 小时采样继续记录该计数，eth0 `rx_dropped` 增加 61041、eth1 增加 91，但对应 rx/tx errors 均为 0，服务、吞吐和 OTA 正常。温度范围为 84.9–91.417°C，85°C 风扇启动和 82°C 回差路径正常；温度基线偏高，后续散热/DVFS 收益应独立测量，不以稳定性 PASS 代替散热评价。
- Rust `trends` 已对两份完整 24 小时日志做实际分析。eth0 RX dropped 在全部 287 个相邻间隔均增长，属于可重复的计数趋势，但原因仍由 C3 验证，不把计数直接当成数据面故障。内存首末变化和拟合斜率在两份日志中方向不一致，现有证据不能判定泄漏。接口 errors、SATA CRC、boot、频率和电压均无异常，Jellyfin 全部 healthy。
- **C3 源码审计**。当前 `rtd1296-ars2.dts` 将 eth0 接到 HWNAT MAC4，`offload_enable=0`。`port/hwnat/rtl865x_proc_debug.c` 的 `/proc/rtl865x/asicCounter` 独立打印 ASIC Port 4 计数，不能覆盖 Linux 通用 `rx_dropped`。Linux 6.12.94 的 `__netif_receive_skb_core()` 在没有协议处理者时增加通用 `rx_dropped`，再以 `SKB_DROP_REASON_UNHANDLED_PROTO` 释放 skb。`include/trace/events/skb.h` 的 `kfree_skb` 提供十进制 `protocol`、`reason` 和符号化 `location`，但没有接口字段。未知 `0xfffa` 和 IEEE1905.1（`0x893a`）都是候选。tcpdump 注册 `ptype_all` 消费者后会改变这条路径，旧抓包不能作为未启用 tcpdump 时的逐帧对照。现有记录没有逐帧原因，C3 结论仍为 **INCONCLUSIVE**。
- **C3 诊断边界**。`scripts-windows/ars2_rx_drop_diag.py` 通过 SSH 在有界窗口采集 eth0 `rx_dropped`、逐核 softnet、ASIC Port 4 前后值，以及 `trace_pipe` 中新增的 `skb:kfree_skb` 事件。工具只读计数和跟踪格式，只在原 enable 为 0 时启用该 tracepoint，并在正常退出、失败或超时后恢复原值和读回确认。它不清空旧 trace，不写 `current_tracer` 或 buffer，不启动 tcpdump，不生成流量，也不修改 RPS/XPS/backlog。JSON 保存排序后的事件分类、增量和 `UNHANDLED_PROTO` 与 `rx_dropped` 增量的数量匹配；tracepoint 或 asicCounter 不可读、字段缺失、恢复失败都会生成失败 JSON。由于事件是系统范围且没有接口字段，即使正增量数量相等也只支持候选，不能单独证明 eth0 归因。本地行为测试不是真机证据；真机 trace 为 **not_tested**，未生成流量，未执行网络配置变更。
- I2C/G2227 已验收版本在电脑离线前后保持同一 boot ID，设备未重启。恢复直连后发现 eth1 累计 rx_errors=1612、rx_crc_errors=806；日志包含 eth1 link down/up，链路恢复为 1000 Mb/s Full，恢复后 60 秒两项增量均为 0。该现象暂按拔插或物理接触事件记录，不归因于本次固件；后续采样若再次增长才展开驱动调查。
- 软件 NAT 四流历史结果约 778 Mbit/s，低于 LAN 约 941 Mbit/s。没有官方同环境数据，不能据此声称官方 NAT 更快。最终 CI 的 netns NAT 单流上传/下载为 621.428/476.735 Mbit/s、四流为 770.933/753.157 Mbit/s，包含同 SoC 客户端开销，只作为保守下限。
- PPPoE 当前标记为 **WIP**：需要真实宽带账号，近期无法测试；这不是已确认故障，也不据此阻塞其他网络验收。
- flowtable 在隔离环境有收益，但真实 WAN 兼容性和长期稳定性未证明，因此未默认启用。

## 升级与恢复边界

### KI-12：升级不是原子 A/B，恢复覆盖有限

系统只有一套主 kernel 和 p1。升级只写主 fw table、kernel、DTB 和 p1，不写 bootloader、rescue、gold、MBR、p2、p3 或 SATA。

- 已验证 p1 写入阶段断电后可通过 rescue 恢复，但这不证明所有写入时点都能无人值守恢复。
- 普通文件故障注入已覆盖 kernel、DTB、最终 table 和 p1 的部分写入及重复执行。四种状态重跑均输出 `WRITE_OK`，四段最终哈希一致，合法旧表与未知 p1 的组合仍在写入前拒绝。真机尚未在 kernel、DTB 和 table 写入阶段逐一执行断电恢复。
- Release 和当前合并候选的 `ars2-rescue-flash.sh` 均已完成真实救援系统执行与恢复后验收；这仍不证明所有写入时点都能无人值守恢复。
- 恢复守卫只接受绑定基线和已知失效表；未知主表会拒绝写入。跨版本、跨布局和长期恢复材料兼容性需单独验证。
- 离线设备时间早于任一证书链元素的 `validfrom` 时，升级预检会提示同步时间并拒绝镜像。时间预检后仍执行完整验签，禁止使用 `sysupgrade -F` 绕过。

### KI-15：当前 stable 的扩展验收边界

`v25.12.5-ars2.8` 已完成正式 CI run `47636718874`、签名/payload、真机 `sysupgrade -T`、保留配置升级、自动重启、四段精确回读、rescue、24 小时采样、真实 WAN 和 WAN 灯验收，并已晋升 stable/latest。固件提交为 `9830eace667999a73da5f9e55385fc6cf54a6430`，镜像 SHA-256 为 `2e3099d94969de7b40994fd4a8c4473129c5258dd012f54cd5c4adb58777b3fe`。该 stable 不包含 DVFS。

旧 DVFS 候选的 I2C/G2227 和 800/900 MHz 调频调压已验收，保留为独立回退基线；正式 stable 不因此获得这些能力。QuickStart 新 ROM 受管文件同步已进入当前 CI 候选，启动后静态资源请求正常。

当前 stable 的对应 rescue、24 小时采样、WAN 链路和 WAN 灯均已通过；完整 NAT/PPPoE 等网络矩阵仍未完成，USB 外设覆盖仍属于 KI-10。

## 运维与安全边界

### KI-17：stable 的 Dropbear 2025.89-r3 受 CVE-2026-146431 影响

- 当前 stable `v25.12.5-ars2.8` 锁定的 `d3e9c963…` 和当前真机均为 Dropbear `2025.89-r3`，受 ECDSA 签名计时差异影响。真机只有 ED25519 和 RSA host key 文件、没有 ECDSA host key 文件，不能据此视为不受影响。
- 本分支候选通过严格补丁推进到官方修复版本 `2026.95-r1`，tarball SHA-256 固定为 `931b8ed5e8f5493951af656bf0e52164e7cc49a073f8942fabb580472680ad36`，并强制使用包含修复的 bundled libtomcrypt。非 bundled 构建还必须单独修复系统 libtomcrypt，本候选不采用该路径。
- Kiri `machine-ars2-verify` 的独立 `/root/ars2-dropbear-cve-2026-146431-r2` 已通过 `make verify`、真实 strict-patch preflight 和 `package/network/services/dropbear/compile`；同一 ARM64 二进制经 QEMU 使用临时 ED25519 host key、临时用户和 loopback 高端口完成公钥 SSH 命令执行。日志见 `.audit/kiri-dropbear-*-r2*`。
- 上述只是候选构建和本地 SSH 回归，尚未生成或验收正式 CI 镜像，也未做真机升级、现有密钥保留、WAN 管理入口或真机 SSH 验收。stable 和 Release 未因此改变。

### KI-13：root 空密码是显式但高风险的选择

LAN 默认可管理，当前真机 WAN zone `input=ACCEPT` 是用户明确保留的配置，不得当作待修复项自动改回。root 空密码也是用户明确选择的当前状态，不作为后台自动修改项；设备不应暴露到不受信网络，正式使用建议设置密码并优先使用密钥登录。

Docker registry mirror、应用商店在线内容、上游镜像和第三方容器都是外部依赖，本项目不保证其公共可用性。

### KI-18：taskd 长任务日志没有大小上限

锁定的 taskd 将每个任务写入 `/var/log/tasks/<task_id>.log`。新任务会截断同名日志，运行中的任务持续追加日志；`time_wait=-1` 会禁止到期清理。当前没有日志大小上限或轮转，长时间大量输出会占用 `/var/log` 所在存储。本轮只修复启动失败的状态返回，不改变日志保留和删除语义；未在真机执行写满测试。

## 明确不属于待攻克缺陷的项目

- **L3/L4 硬件 NAT**：官方 ARS2 同样只启用 L2，真机显示 `Routing disabled`。现有源码缺少完整协议栈 hook，保持 L2 + 软件 NAT。
- **SATA 软件活动灯**：官方没有可移植的软件消费者，不猜 GPIO。
- **LinkEase/DDNSTO 等外联服务**：不因官方预装就默认复刻。
- **默认 PMIC 断电**：需要重新拔插电源，不作为默认体验目标。
- **为缩小固定镜像而改变 eMMC 布局**：风险大于收益，见 `OPTIMIZATION.md`。
