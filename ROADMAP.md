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

**下一步**：当前 head 已按用户认可的阶段性连续窗口策略完成长稳证据整理；除非出现新的设备异常或候选固件变化，不再为了满足严格采样器 288 条/86400 秒门槛而循环重采。后续如候选改动可能影响稳定性，再按风险决定是否采样，并预先检查停止条件覆盖采集耗时。

**当前进展**：rescue 后的正式采样已通过：288 次、86400 秒、0 次不可达，最大间隔 309.6 秒；boot ID、800 MHz 和 1100000 µV 基线不变，接口 error 和 SATA CRC 增量为 0，Jellyfin healthy，严重内核日志为 0。结束时配置、双千兆、LuCI/QuickStart 和 OTA 正常。原始日志与报告为 `backup/ci-47636718874/ars2-ci-final-24h-20261206.jsonl`、`ci-final-stability-result.json` 和 `final-device-health.txt`。

当前合并候选的独立重采也已通过：288 条、86400 秒、0 次不可达、最大间隔 307.2 秒；boot、800 MHz/875000 µV 和 userspace 基线不变，接口 error 与 SATA CRC 增量为 0，Jellyfin healthy，温度 71.321–75.419°C。证据为 `backup/followup-20261207/combined-final-24h-restart-20261214.jsonl` 和 `combined-restart-stability-result.json`。该记录属于较早候选，不替代当前 head `f4feda438b42f9f93dddeb85bafb1a5358f987b2` 的验收；当前 head 的 v2 严格报告为 `INCOMPLETE`，独立阶段报告 `backup/overnight-20261214/final-candidate-24h-20261216/stability-stage-report-20261217-v2.json` 为 `STAGE_PASS`，不伪称为工具 `PASS`。当前 head 的 v2 窗口官方报告 `INCOMPLETE`：287 条、跨度 86184.353 秒、最大间隔 307.550 秒、0 次不可达，仅少 1 条且实际跨度少 215.647 秒。按用户调整后的策略，不再让严格 288 条/86400 秒工具门槛阻塞交付；v2 作为接近 24 小时的连续有效阶段稳定性证据通过，但不标记为工具 `PASS`。v3 修正尝试仅有 43 条、跨度 12654.772 秒；最近进程检查未发现其仍在运行，仅作未达标阶段证据，不用于验收。

**当前候选证据与边界**：严格工具报告为 `INCOMPLETE`（287 条/86184.353 秒），独立阶段报告为 `STAGE_PASS`，0 次不可达/健康异常，基线不变；按用户确认该阶段性窗口足以支持本轮稳定性评估，但不能写成工具严格 `PASS`。正式 stable 另有已通过的 288 条/86400 秒证据。

### R0.5 上游、OpenClash/Mihomo 与 xfrpc 集成候选

**范围**：候选分支曾验证 OpenClash/Mihomo、xfrpc/LuCI 与部分依赖闭包；按用户后续产品策略，交付目标改为默认 pure profile，不预装 OpenClash/Mihomo/xfrpc。相关 upstream 锁、源码、安装器/适配补丁、配置和测试仍保留，作为未来按需安装工作的基础；但当前候选尚无可信签名的 ABI 匹配包仓库与依赖闭包，pure 用户还不能安全完成手动/APK/iStore 安装。显式 `proxy-bundles` profile 仅用于集成测试打包。stable 保持不变；纯净 profile 需先闭合安装路径，再完成固件构建、正式 CI、签名和验证后才能成为候选。

**21.02.3 对照边界**：`TECHNICAL-REFERENCE.md` 已按官方固件及源码 commit `17b7b13984454be9ccae46d7862af37504a3a98a` 对照内核、DTS/内存、温控、DVFS、HWNAT、升级布局、包管理和存储，并说明 Linux 4.9 `install_a`/旧电源管理代码不可直接移植。该证据是官方实现/固件的针对性静态对照，不是用 21.02.3 SDK 编译当前 25.12 组件的兼容性测试；目标 SDK 构建与旧内核模块/二进制移植均不在本候选验证范围内。

**当前进展**：旧 run `49295328623` 已因 rpcd-mod-rrdns 的 CMake 旧策略失败，未生成 artifact。lucihttp、rpcd-mod-luci 和 rpcd-mod-rrdns 已纳入严格适配器，后两者的生产 APK 均在 Kiri 真实生成。官方 OpenClash `v0.48.002`、Mihomo `v1.19.35` 的尺寸和散列已锁定，核心 ARM64 可执行性及有效/无效 YAML 预检通过；20 个依赖的真实 defconfig 闭包通过。xfrpc 的真实 UCI TCP/UDP 配置生成和本地 frps 工具预检通过。2026-12-19 当前源码隔离快照还完成了 `xfrpc-5.11.1004-r1` 单包构建（aarch64_generic，SHA-256 `595168d0a3c0f143781b018361009d74342ded6c25cc76819997b744c742f181`，与归档孤立 xfrpc 5.11.1004 APK 字节哈希完全相同），临时 test key signed index 下的 9 包依赖 resolver 与空 root 首装通过。候选 keyring 对此包仍验签 UNTRUSTED，临时密钥不用于发布；实际升级、候选 trust feed 和 OpenClash package recipe/完整依赖均未验证。另对当前快照实测配置：proxy-bundles `.config` 选择 OpenClash recipe 声明的 bash、ca-bundle、curl、dnsmasq-full、ip-full、kmod-tun、luci-compat、ruby/yaml、unzip，以及 kmod-inet-diag、kmod-nft-tproxy、kmod-nf-conntrack-netlink；但 `luci-app-openclash` 符号未被选择，且 locked feeds 没有其 recipe。因此这只是依赖配置可用性，不是 OpenClash 包构建/安装证据；recipe 源码生命周期（尤其 postrm 删除配置和 firewall/dnsmasq 状态）仍需补丁审查与升级/卸载行为测试。上述均不等于真机部署或服务验收。

Kiri Ubuntu 24.04 的 `ars2-build` 已完成完整固件构建，最后一次恢复构建 5:15.51、退出 0；本地独立测试密钥签名后，验签、payload、布局、rootfs 和既有镜像检查通过，OpenClash/xfrpc 所需文件和 kmod 均存在。`make verify` 的 74 项测试及 ShellCheck 通过。临时测试签名镜像不用于真机，正式 artifact 仍须来自绑定新提交的 CI。第二台独立 `ars2-verify` 用于后续定向验证，不与全量构建共享可写树。

研究分支的 9 项本地改进已合入集成主线，合并提交为 `2209c2afa21865acc5dae81705fa8b6c79b600bf`。其中关闭 YJIT 消除了完整 Rust host 构建，两条 rpcd 的组件登记与实际 apply 调用链均已验证；并行签名准备、失败保存 ccache 和 Go 内容寻址 key 进入正式 CI 对照。

run `49347334721`、提交 `2209c2a…` 的正式 CI、artifact、定向恢复材料、设备验签、保留配置升级和四段回读均已通过。真机发现 Linux 6.12.112 下 SATA 双口持续 link down，Docker 遵守保护未写 tmpfs；该候选因此失败，不启动其最终 24 小时采样。当前内核 A/B 锁回旧候选已验收的 6.12.94，并匹配旧提交 `d3e9c963…` 的 generic/armsr 内核基线，保留上游用户态 `d981564d…`、OpenClash/xfrpc 和全部检查；80 项测试通过，Kiri 完整构建已在 7:27.12 内成功，独立测试签名、payload、布局、rootfs 和所需 kmod 检查均通过。

run `49369233325` 已升级真机并恢复 SATA。随后实测修复 Docker 27 的 containerd snapshotter 兼容、OpenClash 安装器可执行位、xfrpc 5.11.1004 协议数据及 Lua CBI 页面；OpenClash 的 DIRECT 功能、故障停止和共存回归通过。CI run `49392072351` 另暴露 host 缓存逐文件 touch 破坏 Autotools 依赖，现改为 host/dl 同 epoch，并已在 Kiri 真实通过签名前置。

既有 run `49401280435`、提交 `882bda8…` 已通过正式 CI、独立镜像校验、保留配置升级、四段回读、DVFS、服务回归及 OpenClash/xfrpc 功能复核。首轮 24 小时样本 Rust report 为 INCOMPLETE（285 条、最大空洞 1174.453 秒），按用户决定作为阶段证据保留，不拼接成 PASS。

PR #2–#12 已合入。合并 head `f4feda438b42f9f93dddeb85bafb1a5358f987b2` 的正式 run `49704701478` 已全绿，包含完整构建、`ci_validate_image.py --pack` 和 artifact 上传；release job 按非 tag 分支策略 skipped。Artifact `ars2-ci-49704701478` 位于 `backup/overnight-20261214/integrated-49704701478-artifact/`，固件 SHA-256 为 `e605463a5136d78da94bb51343644e11d2e98fe81ca9efb6b9651a43ac4f780d`。workflow rootfs list 含 OpenClash 安装器/锁、nftables kmod、xfrpc/LuCI；独立解析 APK DB 确认 Dropbear `2026.95-r1`、dnsmasq-full `2.93-r1`、xfrpc `5.11.1004-r1`。tar CONTROL、manifest、kernel/DTB/root hashes、尺寸与格式通过独立检查，artifact 内 kernel vermagic `a1be8a7110fa34dcd870ef75b34eca9c`。CI 官方 image validation 通过；主机 WSL 没有 usign/ucert/fwtool 包，额外主机签名复验仍 WIP，但设备端 `sysupgrade -T` 已成功使用设备信任密钥验证相同镜像。

同一 artifact 已在设备执行一次默认保留配置 sysupgrade，未使用 `-F`/`-n`、未手动重启。上传本地/远端 SHA 完全一致；设备端 `sysupgrade -T` 返回四次 `OK` 后才写入。升级会话收到 `Commencing upgrade` 后断开，随后设备重新上线，新 boot ID `8e98ec6d-bc1f-42d0-8101-1da8be9ebeb2`。读回 kernel、DTB、p1、table SHA 与 artifact 对应 payload 完全匹配；版本 release 字符串仍显示 25.12.6/kernel 6.12.94，但实际包已是 Dropbear 2026.95-r1。OpenClash/Mihomo 有效 DIRECT config 校验及无效配置拒绝通过；loopback-only 受控启动时 procd/core/fw4 启动成功，设备日志记录 LAN 客户端 TCP 请求命中 TEST-DIRECT，随后 stop 恢复原配置，原 OpenClash UCI SHA 与备份一致，核心停止、DNS 正常、enable=0。测试阶段无效 YAML 的拒绝记录可复核；此前摘要提及的 `sh: out of range` 不在所归档原始启动/Core 日志中，触发命令也未留存，因此标为未证实观察，不作为已复现缺陷。测试临时配置已清理。

升级后 doctor PASS，但电压读数从升级前 875000 µV 变为 1000000 µV（频率仍 800 MHz/userspace）。按用户指示本轮不调整，作为后续单独课题；不能声称 DVFS 基线稳定。候选于 2026-12-16 开始的 24h/5m 只读采样因上游网络中断造成长空档，不计为验收且旧样本不拼接；2026-12-17 已通过有线 ARS2 MAC、系统 boot/version 和独立 SSH host-key 检查确认设备身份后重新采样；由于同一时段曾运行隔离 APK 索引更新并在 `/tmp` 写入缓存，该 7 条记录仅保留为阶段证据。此前 clean JSONL `ars2-final-24h-20261217-clean.jsonl` 留存 33 条阶段样本，因 Rust CLI 使用 `StrictHostKeyChecking=no` 不作为最终严格 host-key 验收；不拼接。PID `6152` 和 `9720` 的严格窗口样本均留作阶段证据，不拼接。历史窗口曾由 PID `7236` 运行防休眠严格 OpenSSH 采样器，绑定有线源 `192.168.100.112`、pinned ED25519 known_hosts、`StrictHostKeyChecking=yes`，输出 `backup/overnight-20261214/final-candidate-24h-20261216/ars2-final-24h-20261217-strict-awake-v2.jsonl`；04:09:45 首样健康，04:14:46 第二样在 301.364 秒后正常追加；04:19:47 第三样再隔 301.304 秒，04:24:49 第四样再隔 301.325 秒，04:29:50 第五样再隔 301.364 秒，04:34:51 第六样再隔 301.310 秒，04:39:53 第七样再隔 301.371 秒，04:44:54 第八样再隔 301.331 秒，04:49:55 第九样再隔 301.315 秒，04:54:57 第十样再隔 301.382 秒，04:59:58 第十一样再隔 301.309 秒，05:04:59 第十二样再隔 301.369 秒，05:10:01 第十三样再隔 301.317 秒，05:15:02 第十四样再隔 301.314 秒，05:20:03 第十五样再隔 301.340 秒，05:25:05 第十六样再隔 301.316 秒，05:30:06 第十七样再隔 301.387 秒，05:35:07 第十八样再隔 301.303 秒，05:40:09 第十九样再隔 301.310 秒，05:45:10 第二十样再隔 301.385 秒，05:50:11 第二十一样再隔 301.375 秒，05:55:13 第二十二样再隔 301.314 秒，06:00:14 第二十三样再隔 301.307 秒，06:05:15 第二十四样再隔 301.279 秒，06:10:17 第二十五样再隔 301.298 秒，06:15:18 第二十六样再隔 301.265 秒，06:20:19 第二十七样再隔 301.287 秒，06:25:21 第二十八样再隔 301.388 秒，06:30:22 第二十九样再隔 301.346 秒，06:35:23 第三十样再隔 301.320 秒，06:40:25 第三十一样再隔 301.320 秒，06:45:26 第三十二样再隔 301.300 秒，06:50:27 第三十三样再隔 301.290 秒，06:55:29 第三十四样再隔 301.322 秒，07:00:30 第三十五样再隔 301.348 秒，07:05:31 第三十六样再隔 301.323 秒，07:10:32 第三十七样再隔 301.325 秒，07:15:34 第三十八样再隔 301.316 秒，07:20:35 第三十九样再隔 301.330 秒，07:25:36 第四十样再隔 301.331 秒，07:30:38 第四十一样再隔 301.248 秒，07:35:39 第四十二样再隔 301.288 秒，07:40:40 第四十三样再隔 301.348 秒，07:45:42 第四十四样再隔 301.310 秒，07:50:43 第四十五样再隔 301.321 秒，07:55:44 第四十六样再隔 301.314 秒，08:00:46 第四十七样再隔 301.340 秒，08:05:47 第四十八样再隔 301.357 秒，08:10:48 第四十九样再隔 301.290 秒，08:15:50 第五十样再隔 301.285 秒，08:20:51 第五十一样再隔 301.251 秒，08:25:52 第五十二样再隔 301.268 秒，08:30:54 第五十三样再隔 301.383 秒，08:35:55 第五十四样再隔 301.375 秒，08:40:56 第五十五样再隔 301.336 秒，08:45:58 第五十六样再隔 301.262 秒，08:50:59 第五十七样再隔 301.376 秒，08:56:00 第五十八样再隔 301.310 秒，五十八条基线一致，总跨度 17175.481 秒、最大间隔 301.388 秒，PID `7236` 已停止；官方中途 report 为预期 INCOMPLETE（58 条/17175.481 秒）。按用户调整后的策略，不再启动新的严格窗口；v2 最终 287 条、86184.353 秒窗口作为阶段稳定性证据。APK 临时缓存已清理。升级后只读检查：四核在线、关键 dmesg/errors/SATA CRC=0，SATA SMART PASSED，eMMC overlay 与 SATA mount 正常，Jellyfin healthy，WAN input=ACCEPT，DNS、uhttpd 首页、fw4 正常。xfrpc 包/CBI 存在且默认 disabled。Windows WLAN-hosted frps 旧拓扑仍不可达：设备到 `192.168.1.3:17000` 报 `Host is unreachable`，未更改防火墙或路由。随后使用设备本机 ARM64 frps `0.72.0`（控制口仅绑定 `127.0.0.1:17000`，映射口绑定设备 LAN `192.168.100.1:15201`）和设备回环 iperf3，由 Windows 有线 LAN 客户端 `192.168.100.112` 顺序完成一轮 3 秒测试：TCP 收到 185,335,808 B，492.667 Mbit/s；UDP 收到 256/256 包，0% 丢包，约 0.996 Mbit/s。frps 映射 listener 与 xfrpc 实例运行状态均已观察到，原始 JSON 和 xfrpc 日志见 `backup/overnight-20261214/integrated-49704701478-recovery/baseline/xfrpc-router-frps-{tcp,udp}-final.json`、`xfrpc-router-frps-run-log.txt`。这是单轮功能冒烟，不代表重复性能、长稳或跨 WAN/公网可达性；历史失败 JSON 不覆盖。测试后 xfrpc UCI SHA 恢复为 `8cb698f460c5df3e1d0c91764793d2c38d039717a35a4f52de46a29e42756143`、enabled=0、runtime INI/进程/listener 均不存在，临时 token 与服务配置清理。认证后的 LuCI 页面仍未浏览器验收；跨 WAN、真实订阅/节点和 PPPoE 继续 WIP/未测。隔离 UCI handler harness 因未模拟完整 OpenWrt shell helper 在断言前退出，不代表生产 handler 失败。

开机 `ars2-apk-overlay` 调用 `ars2-apk-overlay-reconcile` 时，脚本在 upper APK DB 与 ROM kernel 版本不一致或升级 marker 存在时，按 ROM/upper 包记录和 `.list` 文件重建 active installed DB/world；仅把旧 kernel ABI 的 `kmod-*` 从 active DB/world 排除，完整原始 active DB、world、选中包列表及剔除模块清单写入 `/overlay/ars2-apk-overlay-backup/`。脚本不递归删除 overlay 普通文件或旧模块 payload，因此不能把它称为清理空间/overlay 垃圾回收；旧 kmod 文件是否被后续 APK 管理器真正卸载、以及空间释放大小，当前没有真机耗时/块数对照。当前临时目录行为测试覆盖 ROM kernel DB/用户态包保留、旧 ABI kmod metadata 排除、必需 active DB 缺失时 fail-closed、upper DB 缺失时 no-op、ROM DB/world 缺失和 ROM/upper kernel 版本缺失时不写入，以及 boot helper 失败码/日志传播（reconcile exit 7 与 repositories exit 9）；最近完整 `make verify` 为 124 项通过。boot helper 已分别捕获 reconcile 与 repositories 命令状态，记录输出后始终运行 repositories helper，并在两者失败时返回 reconcile 优先、否则 repositories 的非零状态；此前“logger 管道掩盖错误”的描述由当前代码与临时行为测试纠正。相关未覆盖边界仍包括备份失败/空间耗尽、atomic replacement 中断、rerun 幂等和真实 OpenWrt rc.common/overlay 挂载故障恢复；这些临时目录测试不替代真机启动/升级验证。设备 SSH host-key 尚未重新通过独立可信渠道确认，故本轮没有执行真机 overlay 盘点或清理。

本候选升级前的 table、完整 p1 和配置备份，以及匹配 run 的定向恢复包位于 `backup/overnight-20261214/integrated-49704701478-recovery/`，SHA256SUMS 全部通过。恢复脚本守卫升级前 table/p1 与目标，写入限制在 kernel、DTB、p1、fw table，不写 bootloader/rescue/gold/MBR/p2/p3/SATA。stable `v25.12.5-ars2.8` 和最小回退包未更改，未创建新 tag/Release。电压课题按用户决定延期；当前候选的长稳结论采用已记录的阶段性连续有效窗口，不再以严格采样器门槛阻塞交付。

2026-12-16 按用户指示电压先延期，本轮只验其他功能；升级后健康状态和 OpenClash 子集测试见 `backup/overnight-20261214/integrated-49704701478-recovery/baseline/final-function-check.txt` 与 `openclash-test-logs.tar.gz`。xfrpc 随后使用设备本机 frps 和 Windows 有线 LAN 客户端完成一轮 TCP/UDP 数据面冒烟，详情见本节前文与 `decision-log.md` 最新记录；这不是重复性能、WAN/公网或长稳验收。P4 LuCI/QuickStart 历史刷新采样为 180 次、约三分钟，quickstart 平均约 0.039%、峰值 3%，uhttpd 平均约 0.017%、峰值 2%；它早于当前候选升级。overlay 历史只读清点为 348 文件/163 MiB；当前候选为 `/overlay/upper` 580 个普通文件、约 180 MiB blocks，完整 `/overlay` 5.7 GiB、已用约 181.5 MiB。当前增量含锁定的 Mihomo core (57,344,126 B)、OpenClash 数据/UI 和候选新增包；精确 12 条 sysupgrade stale-path allowlist 均不在 upper 中。另见一个约 31 MiB 的 `/usr/sbin/.apk.<hash>` ELF 文件，apk owner 查询无法关联且来源未查明；可能是包管理机制保留对象，但没有足够证据判为临时垃圾，因此本轮只记作未归属候选，明确不删除。目录内其他包数据库元数据/白化标记及用户配置不按“旧”推断可清理；当前无明确收益支持扩大清理范围。当前版本的软件源刷新 CPU 测量未完成：首次 `apk update` 临时隔离根目录因缺 APK installed 数据库而在网络访问前失败；后续复制数据库/仓库配置的隔离探测因审计输出的 BusyBox `find` 与 PowerShell 转义兼容问题未完整回传；之后只读确认它实际完成一次隔离 `apk update --force-refresh`，exit 0，wall 6.84 秒、user 1.82 秒、sys 0.40 秒、peak RSS 14264 KiB，并在 `/tmp/ars2-apk-update-cpu-20261217/cache` 生成 7 个 APKINDEX 文件。当前正式 `/lib/apk/db/installed` SHA `022acceb925415ba845a157e477d82049bc96fb0eacbb9bb06d525b88a410697` 与历史基线一致，正式 `distfeeds.list` SHA `cfdaef8fdd9f792e241ffe4c34f8dcf11843017501ebeb2da7000e11d7e11848` 也一致；该对照降低了正式包数据库被修改的可能性，但不能替代探测前即时哈希快照或多轮测试。此单次隔离计时与旧阶段采样时段重叠，不计入 v2 阶段窗口，也不足以作为最终软件源 CPU 指标。之后 v2 从独立日志采集 287 条、86184.353 秒；按用户调整后的策略作为接近 24 小时的阶段稳定性证据，不再声称 clean 长稳工具 PASS。临时 APKINDEX 缓存目录 `/tmp/ars2-apk-update-cpu-20261217` 已删除；正式 installed DB 哈希删除前后均为 `022ac...697`。证据见 `apk-update-cpu-sample.log` 与 `decision-log.md` 最新记录；单轮隔离计时不足以验收软件源 CPU 成本，P4 指标仍为 WIP。登录态 LuCI 页面在 2026-12-16 通过 HTTP 使用设备现有 root 空密码登录后实测：OpenClash 菜单与页面可渲染，页面显示 Mihomo 控制/运行数据仍为“正在收集”，所以只确认页面框架，不确认核心状态数据已完成加载；xfrpc 由真实 LuCI 菜单打开，页面字段（enabled、server、port、token、log level）显示，服务状态为 `NOT RUNNING`，与验收后 disabled 状态一致。没有改密码、没有保存表单、没有启用服务。此前直接猜测的 `/admin/services/xfrpc` 返回 404，实际菜单地址为 `/cgi-bin/luci/admin/services/xfrpc`，不作为固件故障。HTTPS 访问仍因自签证书 `ERR_CERT_AUTHORITY_INVALID` 被拦截，未绕过信任错误。页面证据只覆盖当前登录与渲染，不代表 OpenClash 核心 telemetry、认证 API 延迟、服务启动页面状态或 VPN 场景全部正常。历史摘要所记 `sh: out of range` 无法在归档的 OpenClash/Mihomo 原始日志中复核，且缺少触发命令/trace，当前仅列为未证实观察，不认定为已复现固件缺陷。

**边界**：纯净 profile 默认移除 OpenClash installer/runtime lock；`proxy-bundles` 才暂存 installer 与 lock。当前手动安装器负例在容器确认 runtime lock 不存在时返回 exit 1 `OpenClash is not bundled; manually install dependencies and provide the locked runtime file first`，且未创建 bundle 目录；这是安全拒绝证据，不代表安装路径成功。其依赖要求预先存在的 dnsmasq-full/nftset、运行库、完整目标 kmods 和 LuCI；现无候选固定 APK key 信任下的 OpenClash 包/完整依赖 signed feed，因此不能安全安装或验升级。图形 iStore app-meta 路径同样未闭环。proxy-bundles 的 staging 单测只证明文件落位，不代表包可安装。未满足所有路径验收前，不运行固件构建/CI。

纯净版没有独立 xfrpc 手动安装器；`apply_build_profile.py` 仅在 `proxy-bundles` 中 stage xfrpc/LuCI，默认 `pure` 中不含包与专用页面。源码有 Makefile、补丁和设备数据面测试，但不构成手动安装入口。临时 test-key feed 的 APK resolver 首装/升级成功不满足候选信任要求；目标 5.11.1004 包与完整依赖集尚未由候选固定 ARS2 key 签名/发布成索引。当前公共 feed 提供的 xfrpc 5.06.909 与目标版本不一致，不能拿来替代。故纯净版 xfrpc 的手动、APK/OPKG/iStore 安装升级仍属 WIP；在候选受信包 feed 与图形目录路径完成前，不称可安装闭环。

没有真实订阅，使用 DIRECT 配置验证本地闭环；真实节点、订阅更新和 chnroute 标为未测/WIP。PPPoE 按用户要求长期 WIP，直至用户另行允许测试。用户确认本阶段无法提供同室温/同负载受控条件，严格温控对照不执行；仅保留长稳窗口温度传感器观测值，不归因于散热/电压收益。没有功率计时不推导功耗，未经多轮复现不修改 RPS/XPS。

## 当前代码验证与交付状态

当前集成工作树的完整标准 `make verify` 最近在 Kiri WSL 当前工作树中通过 131 项测试、Python 编译、shell 语法/执行位、ShellCheck 和 diff 检查。`make prepare` 首先运行 `scripts/validate_install_acceptance.py`，当前三条安装路径 WIP 时会在上游同步前停止；真实入口已验证该阻断顺序。通过该门禁后仍会在 `make defconfig` 后检查 resolved `.config` 的 profile package 符号，配置不符会阻止 `make build` 进入编译。该配置门禁不验证 APK 签名、依赖闭包、插件安装，也不等于完整固件构建、正式 GitHub Actions、镜像签名/布局、真机升级或可部署候选通过。Actions 冷/热数据对比中，优化 run 两次 attempt 为同一提交；未优化 baseline 是另一 commit，但 firmware source/package/lock/config 输入相同。热 run 是通过全部验证后的 artifact cache-hit 路径，不是纯编译加速；缓存损坏注入验证了拒绝与 full-build 决策，但没有实际跑完注入后的 GitHub full rebuild。详见 `OPTIMIZATION.md` 和 `backup/overnight-20261214/decision-log.md` 中标题为“2026-12-18 P1 Actions 对照提交身份更正”的条目。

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
5. 核对 `pll_scpu` 的 lock、分频、旁路和调压时序；同代源码的只读寄存器映射已与 ARS2 实测完全对齐，动态只读 recalc 已验收。写路径存在 ready 错误被吞掉、外层忽略错误和可写 debugfs，不能原样移植。`CLK_ARS2_SCPU_DVFS` 默认关闭；专用候选只允许 800/900 MHz，保持二分频不变，SSC 按 update→频率→enable→ready 顺序执行，超时返回 `-ETIME`，成功后用 recalc 读回。真实 800→900→800 MHz 切换及 20 次往返均已通过。后续加固候选在写 SSC 前强制确认当前为二分频，否则返回 `-EOPNOTSUPP`，并用同一 spinlock 保护 recalc 的 PLL/分频读回，避免切换中的混合状态；该候选已完成默认完整构建、显式 DVFS 对象编译和默认对象逐字节恢复验证，恢复包已生成，但尚未刷入；跨分频 glitch workaround 和其他档位仍未开放；
6. 接入 cpufreq-dt，逐档验证频率与电压；6.12 的 `dev_pm_opp_set_rate()` 已保证升频先调压、降频先调频。G2227 只修改 DC2_NRMVOLT 低 5 位、保留高位、传播 I2C 错误并读回 selector；DT 保留官方 800000–1187500 µV 约束和 boot-on/always-on。专用 DTS 只含官方 800/900 MHz、875/900 mV，四核共享 OPP 和 cpudvs；默认 DTS 不变。候选使用 userspace governor，启动保持 800 MHz，只有显式写 scaling_setspeed 才切换。真机已完成 900 MHz/900 mV、800 MHz/875 mV 及 20 次往返；并发网关 ping 25/25、0% 丢包，SATA CRC=0、Jellyfin healthy、无严重内核日志。完整证据在本地 `backup/dvfs-800-900-tested-20261206/`；其他档位仍需逐个验收；
7. 测试空闲/负载功耗、温度、网络吞吐和长时间稳定性。已完成 800/900 MHz 三轮四流 LAN 对比：上传中位数 941.156/941.201 Mbit/s，下载 941.277/941.254 Mbit/s，均达到千兆上限，900 MHz 没有吞吐收益。stable 800 MHz/1100 mV 与 DVFS 800 MHz/875 mV 的温度样本来自不同 boot，室温/热平衡和精确同负载未记录；观测温差不能归因于电压或固件，也不是当前合并候选的温控收益验收。旧 DVFS 基线采样未完成 24 小时，且尚无功耗测量，不据此推断更高频率的收益；

I2C/G2227 候选的真机验收门槛：启动无总线超时或 panic；`0-0012` 绑定只读驱动；启动日志报告 VERSION 和 DC2 原始读数；`regulator_summary` 的 `cpudvs` 与 32 档表一致；SCPU 仍为 800 MHz，且网络、SATA、Docker 不回归。验收只执行读取，不能用 `i2cset`、regulator 写 sysfs 或 OPP 调频代替证据；失败时回退到只读 SCPU clock 基线。远程只读检查统一使用 `ARS2_SSH_KEY=/path/to/key scripts-mac/verify_i2c_g2227.sh`；脚本会等待 Jellyfin 健康检查最多 120 秒，避免启动暂态误报。该组合候选已完成真机 sysupgrade、完整脚本验收、100 次电压读取和四段 eMMC 哈希回读，证据保存在本地 `backup/i2c-g2227-tested-20261206/`。

完整 DVFS 候选的受控测试命令为 `ARS2_SSH_KEY=/path/to/key scripts-mac/test_dvfs_800_900.sh`。脚本只在 cpufreq-dt、userspace governor、精确的两个 OPP 和首次启动的 800 MHz/1000 mV 全部匹配时，才通过 scaling_setspeed 依次验证 900 MHz/900 mV 和 800 MHz/875 mV；不包含直接 PMIC/MMIO 写、刷机或重启命令。该测试已完成一次真实往返，并通过额外 20 次往返和并发 ping 验收；脚本中的 OPP 列表匹配已验证可处理尾部空格。

**完成标准**：每档频率和电压有读回证据；调频无 panic、数据损坏或网络回归；确实获得可测的功耗或温度收益。缺少时序资料时停止，不猜寄存器。

### R2.2 软件转发优化

**下一步**：先 profiling IRQ、RPS、checksum、skb 拷贝和锁竞争，再选择 flowtable 或驱动热路径优化。千兆链路决定了端到端不可能提升 100 倍。历史 5 轮 8 秒双向测试曾确认低速与 RPS 流哈希碰撞对应：高速轮多核共同工作且无 drop，低速轮单核约 98% 并出现 softnet drop。之后在当前合并候选固定 RPS `e/e`、800 MHz/875 mV 下完成 5 轮、每轮约 22.5 秒的双向四流 TCP 对照；归档结果 `backup/overnight-20261214/rps-current-baseline-report.json` 显示 upload/download 中位数 437.271/409.434 Mbit/s，累计 softnet dropped/time_squeeze/接口 errors 均为 0，未复现旧碰撞现象。采集脚本 `rps-current-baseline.sh` 曾使用 `StrictHostKeyChecking=no`，因此该结果只按当时拓扑的阶段性性能观察引用，不作为严格设备身份认证证据，也不证明长期问题消失；未改默认 RPS/XPS。默认不增大 backlog 或做包级轮询；后续先确认硬件是否提供 RSS/多队列，测试报告也必须记录流数和 CPU 分布。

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
