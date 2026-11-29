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
| WAN | 板载 `eth0`，DHCP | 千兆全双工，公网 IPv4/IPv6 和默认路由正常 |
| LAN | 板载 `eth1` 加入 `br-lan` | 千兆全双工，客户端 DHCP、TCP、HTTP 正常 |
| NAT | 软件 NAT + RPS | LAN→WAN 转发、DNS 和 HTTPS 正常 |
| LuCI | 完整 LuCI、iStore、QuickStart、ttyd | 首页请求、链路显示和页面升级校验通过 |
| DNS | 公共 DNS + 运营商 DNS | IPv4/IPv6、AAAA 和多路径解析正常 |
| Docker | Docker、Compose、containerd、runc | 容器跨升级和重启运行，存储位于 SATA |
| SATA | Realtek AHCI/PHY | ata1 6.0 Gbps，原 ext4 分区挂载，不格式化 |
| eMMC | HS200，p3 overlay | 配置和软件包记录持久化 |
| USB 维护网络 | RTL8153B 驱动及固件 | 可用于板载网口不可用时的维护 |
| LED | GPIO 红/绿灯 | 已验证 |
| 风扇 | `gpio-fan` | 有 cooling device；无真实温度传感器和自动温控 |
| 按键 | 轮询 GPIO + evdev | reset/power 仅记录事件，不自动重启、关机或恢复出厂 |
| 看门狗 | RTD119X restart | 正常重启多次验证 |
| 升级 | ARS2 专用 sysupgrade | 页面校验、命令行升级、配置保留和断电恢复通过 |

QuickStart 首页“固件更新”指向 `/admin/system/flash`。WAN zone 管理输入为 `REJECT`，LAN 管理可用。

## 固件基线

### 当前真机基线

| 对象 | 文件 | SHA-256 | 大小 |
| --- | --- | --- | ---: |
| sysupgrade | `output/ars2-25.12-integrated-sysupgrade.bin` | `470f640d3eb96b740bab2b1c48235cdfecf7200526b59553ac4759f10b77b8c8` | 155,904,262 B |
| kernel | `output/ars2-25.12-kernel-integrated-hdrfix.bin` | `1851f95153bca86a55b78d29a32e13e0b3c89420a4045c15d6a3529223f51932` | 21,672,448 B |
| DTB（对齐） | `output/ars2-dtb-integrated.pad.bin` | `620c1e306d5d179458059e976c3aa30b341ccb162e87bb872eb5e5c30a325f22` | 10,240 B |
| 主 fw table | `output/ars2-fwtable-integrated.bin` | `408b95169a562b41bae850650287f5844580f5ad9b4b5dcfd0f9cd7c06d07481` | 512 B |
| p1 | `output/ars2-p1-integrated.pad.img` | `cadf795e2e5b05e17daae05756b572a8ff32f0d27349c3f07b858097d3840bd7` | 134,209,536 B |
| rescue 脚本 | `scripts-mac/flash_integrated.sh` | `8c75adfa5711c54ad0c020c6e32d4691afc74644484067cb94bc40ba600cdf0d` | 文本 |

integrated 已实际安装并完成断电恢复验证。早期 quad-final 只作为回滚材料，使用 `scripts-mac/flash_rollback-quad-final.sh`。

### Linux 构建候选

最新候选关闭未使用的 initramfs，并包含 APK、RPS、按键、OTA 和页面修复：

| 对象 | 文件 | SHA-256 |
| --- | --- | --- |
| sysupgrade | `output/ars2-25.12-noinitramfs-sysupgrade.bin` | `c338d9292804ee9b63a81f02e20f535e0a40445d439c2f67c4b8c973834c0de5` |
| kernel | `output/ars2-25.12-kernel-noinitramfs-hdrfix.bin` | `d12dcf2e0bf1afc5d7944dded21e3fe1380cbc4ceb43172e89b9e6cac8c036ae` |
| DTB | `output/ars2-dtb-noinitramfs.pad.bin` | `620c1e306d5d179458059e976c3aa30b341ccb162e87bb872eb5e5c30a325f22` |
| 主 fw table | `output/ars2-fwtable-noinitramfs.bin` | `6b98fd493683c0da0f36b33a40daf36ba7b83b33965d4401db7099c0dbbd32df` |
| p1 | `output/ars2-p1-noinitramfs.pad.img` | `f002bb0213604bee04253b52cee6a519275531c145cec423d755de002b19d556` |

该候选通过真机 `sysupgrade -T`，但未作为当前运行基线。Release 以 CI 实际产物为准，不能把本地候选哈希写成线上哈希。

## 关键实现

- **四核启动**：私有 `rtk-spin-table` ops 使用 `ioremap()`、32 位 `writel_relaxed()` 和 `sev` 启动次级 CPU。
- **链路状态**：`get_link_ksettings` 报告端口速率和双工，`ndo_open` 触发 `linkwatch_fire_event()`。
- **首页稳定性**：Unix socket 有界等待，i18n 请求有界取消，普通 GET 仅一次退避重试，POST 不重放。
- **页面升级**：独立 `flash_ars2.js` 避免旧缓存；页面 RPC 超时为 120 秒，只执行一次完整 `sysupgrade --test`。
- **DNS**：WAN/WAN6 配置国内公共 DNS 并保留运营商 DNS，`filter_aaaa=0`。
- **Docker 存储**：data root 位于 `/mnt/*` 时最多等待存储 45 秒；不可用则失败，不回退到 tmpfs。
- **APK overlay**：以新 ROM 为基线合并真实 upper 应用，旧 kmod 不继承；索引原子替换并保留回滚副本。
- **升级写入**：旧表失效后依次写 p1、DTB、kernel 和新表，每步 sync 和 SHA-256 回读。

## 性能

| 场景 | 结果 |
| --- | ---: |
| LAN iperf3 单流 / 四流（RPS 后） | 约 938 / 941 Mbit/s |
| LAN→WAN NAT 单流 / 四流（RPS 后） | 约 688 / 778 Mbit/s |
| 5 分钟 NAT + Jellyfin + SATA 并发 | 约 784 Mbit/s，无新增内核异常 |
| SATA 1 GiB 直读 | 约 365.5 MB/s |

这些是短时测试，不构成长期稳定性承诺。四核和 RPS 不代表硬件 NAT。

## 明确限制

完整缺陷和适配边界集中维护于 [KNOWN-ISSUES.md](KNOWN-ISSUES.md)。

- L3/L4 硬件 NAT 未启用。
- 当前只暴露低 2 GiB 内存；官方 4 GiB 依赖尚未掌握的厂商内存重映射机制，不能只修改 DTS 长度。
- 没有可用 CPU thermal zone，QuickStart 显示“—”。
- CPU 热插拔、厂商 TEE 电源管理和电压调节不在支持范围。
- 没有强制 sysupgrade 签名信任链；manifest 和 SHA-256 不是数字签名。
- Docker registry mirror 可配置，公共镜像的可用性不作保证。

## 构建与发布

```sh
make prepare
make build
make verify
```

CI 使用独立下载、完整编译、产物校验和必要文件上传。tag 构建需要 `ARS2_APK_SIGNING_KEY`，并验证其公钥与 `ref/ars2-apk-signing-public-key.pub` 一致。

公开仓库不包含私钥、现场地址或临时密码。设备恢复材料、构建产物和本地 authorized keys 不进入 Git。
