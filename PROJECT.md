# ARS2 技术规格与验证状态

本文是项目当前技术事实源。只描述可复现配置、真机验证和明确限制，不记录调试流水账。

## 固件产品配置

默认 `ARS2_BUILD_PROFILE=pure` 构建纯净版：保留基础 dnsmasq、LuCI、QuickStart、Docker、存储和板级支持；不预装 OpenClash/Mihomo 或 xfrpc，也不带 xfrpc 专用 LuCI 页面。上游包、安装器、版本/散列锁、xfrpc 兼容补丁和功能测试仍保留在仓库，但不会进入默认镜像。产品目标是允许用户按需安装；**当前尚未交付安全可用的按需安装路径**。OpenClash 安装器会校验锁定 APK/Core 的尺寸和 SHA-256、核心 ELF 与执行版本，并用系统默认 `apk add`，不绕过签名。归档的 OpenClash 0.48.002 与 xfrpc 5.11.1004 APK 在候选完整 APK keyring 下均验为 `UNTRUSTED signature`，故当前都会被安全拒绝；签名可信、ABI 匹配的插件 APK/feed 及依赖闭包尚未提供，手动安装/升级未闭环。GitHub 已配置 `ARS2_APK_SIGNING_KEY` secret 名称，历史 CI 曾用它生成与固定 ARS2 APK 公钥匹配的 key；但当前 workflow 自提交 `6582ac3` 起不再引用，也未发布候选 APK feed/artifact。显式 `ARS2_BUILD_PROFILE=proxy-bundles` 仅用于构建/验证包含代理 bundle 的测试镜像，届时才包含 xfrpc 及其 LuCI 页面；纯净与 proxy profile 使用不同 firmware fingerprint/cache key。

Kiri 的隔离构建环境仍运行 `ars2-build`、`ars2-verify` 两个 Ubuntu 24.04 容器。`ars2-build:/root/ars2-pure-candidate` 保留旧快照提交 `6a6e19b…`、本地未提交的代码/文档改动、纯净 `.config` 和部分常规 base APK 输出；`.config` 选择标准 `dnsmasq`、`SIGNED_PACKAGES=y`，但没有目标 armsr/armv8 packages index、xfrpc 5.11.1004、OpenClash 或可分发 feed。该目录是用户/前序工作的构建证据，不覆盖、不清理，也不与当前 Windows 工作树同提交。另一个 `/root/ars2` checkout/build tree 同样有既存本地补丁，其 packages feed 锁定 xfrpc 5.06.909；均不能作为当前提交的候选 feed。此前已通过的 95 项测试及 locked upstream/feed 的 `make prepare` 记录仍有效，但并不等于当前完整构建产物。当前另有 `install-acceptance.json` fail-closed gate，要求 iStore、run 脚本、APK 首装/升级三条路径各自记录 PASS、仓库内非空证据和匹配 SHA-256；当前均为 WIP。真实执行 `make prepare` 已在该门禁处停止，未运行上游同步或 feeds 更新；GitHub Actions 以独立 `install-acceptance` job 先验检查，并作为 `static`、CLI、固件构建各 job 的 `needs` 依赖，release 依赖上述 job；因此未验收时不会运行其他 CI job。该门禁校验状态、证据路径、非空及文件 SHA-256 一致性，不验证证据内容或真实性。按用户要求，完整 pure firmware `make build`/CI 仍须等待真实安装路径闭环。纯净版没有当前正式 CI、匹配签名 feed、签名 artifact 或真机升级验收，不能称为可部署候选。稳定版和现有最小回退包未改动。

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

`make prepare` 现在在 upstream `make defconfig` 后调用 `scripts/validate_build_profile.py`，校验最终 resolved `.config` 的 pure/proxy-bundles 必需和禁止 package 符号；它只防止 profile 选包偏差，不证明插件包已构建、签名或可以安装。纯净 profile 的 Kiri 隔离准备曾通过 95 项测试、`make verify` 及锁定 upstream/feeds 的 `make prepare`。按用户要求，安装路径闭环完成前未启动/继续完整 pure firmware `make build`。Kiri 中仍有历史或隔离构建树，但它们与当前 Windows 工作区 HEAD/未提交源码状态不完全对应，不能作为当前候选 artifact；当前没有与本工作区状态一一对应、完整构建并通过正式校验的 pure 镜像。不得将历史准备树结果作为可部署 artifact；完成安装路径验证后仍须从当前冻结源码重新准备、完整构建、镜像签名/布局/rootfs 检查、正式 CI 和真机验收。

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

v2 长稳窗口的严格工具报告为 `INCOMPLETE`：287 条、跨度 86184.353 秒、最大间隔 307.550 秒，0 条不可达，仅少 1 条且真实跨度少 215.647 秒；独立阶段报告为 `stability-stage-report-20261217-v2.json`，明确 `STAGE_PASS`/官方 `INCOMPLETE` 双层状态；该日志不伪称工具 `PASS`，也不补点、不拼接。按用户调整后的交付策略，它作为接近 24 小时的连续有效阶段稳定性证据通过：样本健康基线一致，未见设备重启、关键内核/SATA/网卡错误或 Jellyfin 异常；287 条温度读数范围 68.713–74.995°C，中位数 73.326°C，平均 72.815°C。这仅为该窗口观测范围，不是受控同室温同负载温控对照。v3 修正尝试仅产生 43 条、跨度 12654.772 秒，后续进程检查未发现其仍在运行；保留为未达标阶段证据，不用于验收。当前真机已从上一阶段 `49401280435` 的 25.12.6/6.12.94 执行一次合并候选保留配置升级，release 字符串仍显示 25.12.6 / Linux 6.12.94，最新 boot ID 为 `8e98ec6d-bc1f-42d0-8101-1da8be9ebeb2`。设备 APK DB 已为 Dropbear `2026.95-r1`、dnsmasq-full `2.93-r1`、xfrpc `5.11.1004-r1`，并含 OpenClash `0.48.002`；kernel、DTB、p1、fw table 只读回读 SHA 与 artifact 匹配。升级后 doctor PASS，critical dmesg/接口 error/SATA CRC 均为 0，Jellyfin healthy；OpenClash 无效配置拒绝、loopback-only DIRECT 启停恢复通过，日志有一条 LAN TCP 命中 DIRECT；xfrpc 使用路由器本机 frps `0.72.0`（控制口仅回环）和设备回环 iperf3 服务，由 Windows 有线 LAN 客户端 `192.168.100.112` 经设备 LAN `192.168.100.1:15201` 顺序完成 3 秒 TCP 与 UDP 数据面测试。TCP 收到 185,335,808 B、492.667 Mbit/s；UDP 收到 256/256 包、0% 丢包、约 0.996 Mbit/s。原始 JSON 和运行日志位于 `baseline/xfrpc-router-frps-{tcp,udp}-final.json` 与 `xfrpc-router-frps-run-log.txt`。这是单次功能冒烟证据，不代表重复性能、长稳或外网拓扑验收。测试后 xfrpc 配置 SHA 恢复为 `8cb698f460c5df3e1d0c91764793d2c38d039717a35a4f52de46a29e42756143`、enabled=0、无 runtime INI 或临时进程。2026-12-16 登录态 LuCI 页面实测：xfrpc 菜单路由、配置表单与 `NOT RUNNING` 状态渲染通过；OpenClash 页面框架与 Mihomo 菜单渲染通过，但动态核心状态仍显示“正在收集”，不计核心状态页面验收。未改 root 空密码，未保存或启用服务。重复/长稳和跨 WAN xfrpc 仍 WIP。DNS、fw4、uhttpd 首页、WAN input=ACCEPT、SATA SMART 和挂载、overlay 与 Jellyfin 复核结果见 `backup/overnight-20261214/integrated-49704701478-recovery/baseline/final-function-check.txt`；OpenClash 启停日志见 `.../openclash-test-logs.tar.gz`。升级前状态来自旧 boot，doctor 的 `875000 µV` 样本 boot ID 为 `c15530b2-f3b3-494e-99be-aeeaddb59220`；当前候选 boot ID 为 `8e98ec6d-bc1f-42d0-8101-1da8be9ebeb2`。当前 boot 的 G2227 启动日志、regulator sysfs 与 regulator_summary 均读回 `1000000 µV`；当前 DT 含 CPU-supply/800-900 MHz OPP，实际频率仍 800 MHz/userspace。现有证据确认读数差异和候选 DT 配置，但没有证据定位谁、何时改变 selector；不得据旧 boot doctor 值覆盖当前值，亦不得称 DVFS 稳定性通过。按用户要求本轮不写电压、不切 OPP，保持为独立专项。候选独立长稳采样于 2026-12-16 首次启动，因上游网络中断后采样日志有长间隔而作废验收，不拼接、不覆盖：旧阶段 JSONL `backup/overnight-20261214/final-candidate-24h-20261216/ars2-final-24h.jsonl` 保留 36 条历史样本。2026-12-17 通过有线源 IP、稳定 ED25519 host-key、远端 boot/version 和 br-lan MAC 交叉确认设备身份后，因随后发现 APK 隔离更新探测曾在 `/tmp` 下载索引、与初轮长稳时间重叠，初轮 7 条样本保留作阶段证据并停止、不拼接。此前 clean JSONL `backup/overnight-20261214/final-candidate-24h-20261216/ars2-final-24h-20261217-clean.jsonl` 共 33 条阶段样本，旧采样器使用的 Rust CLI 在 `tools/ars2-cli/src/ssh.rs` 中设置 `StrictHostKeyChecking=no`，不符合本轮严格 host-key 验收要求；旧日志及 stdout/stderr 均保留，不与新窗口拼接。旧监控 PID `10188` 已停止。严格 SSH 采样器原先没有阻止 Windows 自动休眠，因此 PID `6152` 的两条样本和 PID `9720` 的首样均保留为阶段证据，不拼接。最终 v2 采样脚本同时设置及释放 UInt32 `ES_CONTINUOUS`/`ES_SYSTEM_REQUIRED` 状态；PID `7236` 于 04:09:43 启动，输出独立 JSONL `backup/overnight-20261214/final-candidate-24h-20261216/ars2-final-24h-20261217-strict-awake-v2.jsonl`。它使用有线源 `192.168.100.112`、pinned `ssh_known_hosts-wired-20261217`、`StrictHostKeyChecking=yes` 和 ED25519 host-key。04:09:45 首样有效且健康：目标 boot、800 MHz/1000000 µV、SATA CRC/critical dmesg/interface errors=0、Jellyfin healthy；04:14:46 第二样正常写入，间隔 301.364 秒；04:19:47 第三样间隔 301.304 秒，04:24:49 第四样间隔 301.325 秒，04:29:50 第五样间隔 301.364 秒，04:34:51 第六样间隔 301.310 秒，04:39:53 第七样间隔 301.371 秒，04:44:54 第八样间隔 301.331 秒，04:49:55 第九样间隔 301.315 秒，04:54:57 第十样间隔 301.382 秒，04:59:58 第十一样间隔 301.309 秒，05:04:59 第十二样间隔 301.369 秒，05:10:01 第十三样间隔 301.317 秒，05:15:02 第十四样间隔 301.314 秒，05:20:03 第十五样间隔 301.340 秒，05:25:05 第十六样间隔 301.316 秒，05:30:06 第十七样间隔 301.387 秒，05:35:07 第十八样间隔 301.303 秒，05:40:09 第十九样间隔 301.310 秒，05:45:10 第二十样间隔 301.385 秒，05:50:11 第二十一样间隔 301.375 秒，05:55:13 第二十二样间隔 301.314 秒，06:00:14 第二十三样间隔 301.307 秒，06:05:15 第二十四样间隔 301.279 秒，06:10:17 第二十五样间隔 301.298 秒，06:15:18 第二十六样间隔 301.265 秒，06:20:19 第二十七样间隔 301.287 秒，06:25:21 第二十八样间隔 301.388 秒，06:30:22 第二十九样间隔 301.346 秒，06:35:23 第三十样间隔 301.320 秒，06:40:25 第三十一样间隔 301.320 秒，06:45:26 第三十二样间隔 301.300 秒，06:50:27 第三十三样间隔 301.290 秒，06:55:29 第三十四样间隔 301.322 秒，07:00:30 第三十五样间隔 301.348 秒，07:05:31 第三十六样间隔 301.323 秒，07:10:32 第三十七样间隔 301.325 秒，07:15:34 第三十八样间隔 301.316 秒，07:20:35 第三十九样间隔 301.330 秒，07:25:36 第四十样间隔 301.331 秒，07:30:38 第四十一样间隔 301.248 秒，07:35:39 第四十二样间隔 301.288 秒，07:40:40 第四十三样间隔 301.348 秒，07:45:42 第四十四样间隔 301.310 秒，07:50:43 第四十五样间隔 301.321 秒，07:55:44 第四十六样间隔 301.314 秒，08:00:46 第四十七样间隔 301.340 秒，08:05:47 第四十八样间隔 301.357 秒，08:10:48 第四十九样间隔 301.290 秒，08:15:50 第五十样间隔 301.285 秒，08:20:51 第五十一样间隔 301.251 秒，08:25:52 第五十二样间隔 301.268 秒，08:30:54 第五十三样间隔 301.383 秒，08:35:55 第五十四样间隔 301.375 秒，08:40:56 第五十五样间隔 301.336 秒，08:45:58 第五十六样间隔 301.262 秒，08:50:59 第五十七样间隔 301.376 秒，08:56:00 第五十八样间隔 301.310 秒；当前 58 条、跨度 17175.481 秒、最大间隔 301.388 秒。全部可达且健康基线一致；PID `7236` 仍运行。官方 report 返回预期 `INCOMPLETE`（58 条/17175.481 秒）。核查确认 PID `6152`、`9720` 已停止，只有 v2 PID `7236` 运行，stderr 空。正式窗口从该 v2 首样重新计时；须达到 288 条/86400 秒并且报告 PASS，之前各文件不拼接。旧 `/tmp` APK 临时索引仍待长稳结束后核验清理。`integrated-final-24h-49401280435.jsonl` 与 Rust report 属于旧 boot `c15530b2-f3b3-494e-99be-aeeaddb59220`，结果 INCOMPLETE（285 条、跨度 86400.0006 秒、最大间隔 1174.453 秒），只保留阶段证据，不拼接成 PASS；当前候选 boot `8e98ec6d-bc1f-42d0-8101-1da8be9ebeb2` 只有 `post-upgrade-once.jsonl` 一条样本，记录 1000000 µV，不能代表长稳。

PR #2–#12 已合入集成分支，合并 head 为 `f4feda438b42f9f93dddeb85bafb1a5358f987b2`。正式 run `49704701478` 对应 head 精确匹配且全绿（static、CLI、完整 Build ARS2、`ci_validate_image.py --pack` 和 artifact 上传均成功；release 因非 tag 分支按策略 skipped）。Artifact `ars2-ci-49704701478` 已下载到 `backup/overnight-20261214/integrated-49704701478-artifact/`，镜像 SHA-256 为 `e605463a5136d78da94bb51343644e11d2e98fe81ca9efb6b9651a43ac4f780d`，kernel vermagic `a1be8a7110fa34dcd870ef75b34eca9c`；CI image validation 与独立 tar manifest/payload 哈希、格式检查通过。当前合并候选已真机写入一次，但功能矩阵/运行稳定性仍未全部验收，不能视为最终可发布版本。历史目标 run `49126327757` 在当前认证仓库查询返回 404，且最近 100 条 runs 列表无匹配，因此状态无法确认、不可接管；这不影响本候选正式 run `49704701478` 的成功结论。Stable tag 与最小回退包保持不变。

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
- **CPU 频率与电压**：SCPU clock 提供动态只读 `recalc_rate`；stable 默认 DTS 不挂 CPU supply，两个 DVFS 构建开关默认关闭。专用 DVFS 候选另以 cpufreq-dt + userspace governor 支持已验收的 800/900 MHz。当前集成候选 run `49704701478` 构建时两个 DVFS 开关均启用，image Makefile 因而选择 `rtd1296-ars2-dvfs.dts`；当前真机运行 DT 四个 CPU 节点均存在 `cpu-supply` 与共享 OPP 引用，cpufreq 当前值 800 MHz、userspace，允许列表为 800/900 MHz。此事实不表示 stable 有该能力，也不表示本轮写过 OPP。只读审计 Linux 上游 v6.12 OF regulator parser/core 和 `cpufreq-dt` 后，确认 min/max 会自动置 `apply_uV`；Linux stable `v6.12.94` 上游源码已核实 OF parser 会由 min/max 自动置 `apply_uV`；同标签 regulator core 中，当前电压在范围内时保持当前目标，只有目标不同于当前值才调用 setter。按这份精确版本上游源码，1.0 V 在 DT 800–1187.5 mV 范围内，不会由范围校正变为 875 mV。此为 stable kernel tag 源码；iStoreOS vendor kernel 若含未归档下游差异仍未直接检出核对。对 stable `gregkh/linux:v6.12.94` 精确取回的 `drivers/cpufreq/cpufreq-dt.c` 与 `drivers/cpufreq/cpufreq_userspace.c` 审计显示：initial-frequency check 仅在当前频率不匹配 OPP 表时调用 target，userspace governor start 仅将 policy 当前频率复制为内部请求值；本设备 800 MHz 在表内，且启动快照 `scaling_setspeed=800000`。`regulator/of_regulator.c`、`regulator/core.c`、`cpufreq-dt.c`、`cpufreq_userspace.c` 这些部分均精确到 stable 上游 tag，但仍不是 iStoreOS vendor 构建工作树，不能排除 vendor 下游差异。当前 kernel build log 未显示 regulator core 改动，但有限搜索也不能证明未被其它构建来源覆盖。上游 regulator 的范围约束代码表明，对合法 1000 mV 范围不应做 min/max 校正；当前运行 dmesg/sysfs 与用户态脚本搜查未见 OPP transition 或调压调用记录，但没有完整启动 trace。因此 selector 在驱动首次读数前已是 1.0 V 的 bootloader/更早固件来源成为最强假设，但不是已证根因；缺少早期 PMIC 快照/I²C 写 trace，不能排除未观测的早期 kernel call。旧专用 DVFS 镜像上的往返读回不能代替当前候选验证。
- **首页稳定性**：Unix socket 有界等待，i18n 请求有界取消，普通 GET 仅一次退避重试，POST 不重放。
- **页面升级**：独立 `flash_ars2.js` 避免旧缓存；页面 RPC 超时为 120 秒，只执行一次完整 `sysupgrade --test`。
- **DNS**：WAN/WAN6 配置国内公共 DNS 并保留运营商 DNS，`filter_aaaa=0`。
- **Docker 存储**：data root 位于 `/mnt/*` 时最多等待存储 45 秒；不可用则失败，不回退到 tmpfs。
- **APK overlay**：以新 ROM 为基线合并真实 upper 应用，旧 kmod 不继承；索引原子替换并保留回滚副本。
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
