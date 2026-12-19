# ARS2 升级、校验与恢复

## 适用范围

本格式只适用于已经运行 ARS2 专用 25.12 移植的设备。不能从官方 21.02 页面首刷，也不能用于其他 `armsr` 设备。

正常使用 LuCI **系统 → 备份与更新**，默认保留设置。平台不支持 `-n`：p3 overlay 本来就会被保留，不能把“不清空 p3”误当成标准的不保留配置模式。

除常规配置外，ARS2 明确保留 `/etc/passwd`、`/etc/shadow` 和 `/etc/dropbear/authorized_keys`，避免升级改变既有登录方式。升级切换前会移除明确列出的受管 upper 文件，启动时再同步 OTA 和升级脚本，避免旧 overlay 覆盖新 ROM；已有 `/etc/config/ars2_ota` 不被覆盖，只在缺失时创建。

## 镜像格式

sysupgrade 是带 fwtool metadata 的未压缩 tar：

```text
sysupgrade-ars2/
├── CONTROL
├── kernel
├── dtb
├── root
└── manifest.json
[fwtool metadata/usign-ucert signature/trailer]
```

- `CONTROL` 必须为 `BOARD=ars2`。
- kernel 是修复头部并按要求对齐的 ARM64 Image。
- DTB 保存原始内容，写入时补零到 512 字节边界。
- root 是恰好 134,209,536 字节的 SquashFS 镜像。
- manifest 记录布局、绝对偏移、长度和 payload SHA-256。
- metadata 包含 supported devices、target、兼容版本和 `ars2_layout=1`。

打包由 `$ISTOREOS/scripts/ars2-sysupgrade-tar.py` 和设备定义 `$ISTOREOS/target/linux/armsr/image/Makefile` 完成。构建期拒绝错误容量、越界和布局重叠。

## 固定 eMMC 布局

以下是长期不可变边界，不因容量、挂载点或性能优化而改变：**不写 bootloader，不改 rescue/gold rescue，始终保留救援入口，sysupgrade 不得破坏 rescue。** 正常升级和定向恢复只允许操作本节明确列出的主 fw table、主 kernel、主 DTB 和 p1；不得借合并分区、清理空间或简化挂载为由改写 MBR、bootloader、rescue/gold、p2、p3 或其他区域。

| 对象 | 目标 | 长度与计算规则 |
| --- | --- | ---: |
| 主 fw table | sector 12544，字节 `0x620000` | 512 B |
| 主 kernel | sector 69632，字节 `0x2200000` | 21,672,448 B，42329 扇区 |
| 主 DTB | sector 13185，字节 `0x670200` | 按实际 DTB 长度补零到 512 B 边界；I2C 轮询 + G2227 只读版本为 22 扇区，800/900 MHz DVFS 候选为 24 扇区；必须以 fw table 的 `dtb_size` 动态计算，禁止沿用旧版本固定值 |
| p1 | `/dev/mmcblk0p1`，start sector 262144 | 134,209,536 B，262128 扇区 |

32 MiB kernel 和 16 KiB DTB 是软件保守上限，不代表已测得硬件分区容量。打包器另要求 kernel 不越过 `0x6000000`，且 DTB 与 kernel 不重叠。

ARS2 kernel 和 p1 rootfs 均先执行 `check-size`，再执行 `pad-to`。超限时守卫删除输入，后续 `dd` 立即失败，不再把超限文件膨胀成双倍尺寸后才由后续 `cp` 报错。两条路径均已通过临时降低上限的故障注入验证；恢复正常规则后，候选 sysupgrade 和 kernel 的 SHA-256 与修改前完全一致。

fw table 校验和是 `bytes[12:496]` 的逐字节累加和，存放于 offset 8 的 little-endian u32。表结构变化时必须同步校验逻辑；当前守卫遇到未知结构会失败。

## 校验内容

页面检查和写盘前都会重新预检，不信任早先的 `/tmp` 状态：

1. fwtool usign/ucert 签名、证书有效期和受信公钥；
2. board、target、metadata、布局、CONTROL 和精确 tar 成员；
3. MBR、p1 容量、启动盘和 overlay 关系；
4. payload 大小、SHA-256、SquashFS/DTB magic 和 ARM64 kernel 头；
5. 当前 fw table 的签名、版本、结构、checksum、条目和固定偏移；
6. 新 kernel/DTB/root 边界和 `/tmp` 可用空间。

硬校验失败返回 74，不能依赖页面 Force 绕过。tar 只按精确成员名提取，不执行镜像内脚本。

## 写入与故障语义

```text
全部预检完成
→ 旧主表失效并回读
→ p1 → sync/回读
→ DTB → sync/回读
→ kernel → sync/回读
→ 新主表 → sync/回读
→ 最终 sync
```

致命错误不会继续进入自动重启。系统只有一套主 kernel 和 p1，没有原子 A/B；先失效旧表可避免启动半新 rootfs，但中途断电可能需要人工 rescue。

## 页面实现

ARS2 使用独立 `flash_ars2.js`，避免浏览器继续读取旧缓存。完整签名和布局校验可能需要约 30–45 秒，因此页面 RPC 超时单独设为 120 秒，并且只运行一次完整 `sysupgrade --test`，不再串行执行两遍。

正常镜像会进入包含大小、SHA-256 和“保留设置”的确认页。无效文件会显示错误并禁用“继续”。取消会删除上传文件。

## 断电恢复验证

已在 p1 写入阶段实际断电：

- 串口确认旧主表已失效，p1 尚未完成回读。
- rescue 中主表与合法表只差主动递增的校验和字节。
- kernel、DTB 和 p1 内容均匹配 integrated，因此只恢复 512 字节合法主表。
- 上电后四核、双网口、overlay、SATA、341 个包和 Jellyfin 全部恢复。

这证明该场景的恢复路径有效，不证明所有断电时点都无需人工处理。

## rescue 守卫

当前 stable 使用 Release 中的 `ars2-rescue-flash.sh`；旧 integrated 和 quad-final 分别使用对应的旧基线脚本，回滚使用 `flash_rollback-quad-final.sh`。脚本由 `gen_flash_combined.py` 从同一 sysupgrade 提取 payload 并绑定固件、布局和哈希生成，不能手改旧哈希绕过检查。

- 合法旧表：要求 p1 为脚本已知状态。
- 已知的本基线失效表：允许完整重建 p1，包括部分写入状态。
- 未知主表：拒绝写入。
- 不写 bootloader、rescue、gold、MBR、p2、p3 或 SATA。

当前生成器输出的完整恢复脚本先写 kernel、DTB 和 p1，逐段回读成功后才写入新 fw table，并再次 sync/回读。这样新表提交之前，所有持久 payload 均已验证。已发布 Release 的恢复资产不会因源码修复而改变，仍需使用与其镜像匹配的原资产。

本地 I2C/G2227 候选的双向 rescue 资产为 `scripts-mac/flash_i2c-g2227-readonly-local.sh` 和 `scripts-mac/flash_scpu-readonly-local.sh`：前者从只读 SCPU 基线刷入候选，后者恢复该基线。两者都包含 p1，接受源版本及目标版本的合法/校验和失效表状态，并绑定四段 payload 的精确 SHA-256；只能与同名本地 output payload 配套使用，不能套用到其他候选或 Release。该候选已完成一次保留配置的真机 sysupgrade 和四段回读，但这对 rescue 脚本尚未实际执行，不能据此宣称 rescue 恢复路径已再次验收。

800/900 MHz DVFS 候选使用独立的 `scripts-mac/flash_dvfs-800-900-local.sh`，当前 I2C/G2227 已验收版本的定向恢复脚本为 `scripts-mac/flash_i2c-g2227-tested.sh`。二者接受当前版本和 DVFS 版本的合法/失效表，并绑定各自 kernel、DTB、p1 和表哈希；24 扇区 DTB 按实际长度处理。实际刷入使用本地签名镜像 `ars2-25.12-dvfs-800-900-local-signed-sysupgrade.img`，SHA-256 为 `bdce2580f7e4a3c018caec5d2deaf75ef3ef65891b08c23573565d25fd2329e3`。签名只用于本地测试信任链，不替换正式 Release 公钥。该镜像已完成真机 sysupgrade、启动和 DVFS 验收；定向 rescue 恢复脚本仍未实际执行。

最终 CI 候选 run `47636718874` 使用独立部署包 `ars2-sysupgrade.img`，SHA-256 为 `2e3099d94969de7b40994fd4a8c4473129c5258dd012f54cd5c4adb58777b3fe`。真机已完成一次保留配置 sysupgrade 和自动重启，四段回读为：kernel `76a4dde59b48c178391052a51b27952ae38c50c2a74223d8710bce34ac486c42`、22 扇区 DTB `b4382068cb57e45d27b90884a580a5e43b49fd325f9c2641dfd6a3df65c4ad4a`、p1 `7a6e319527062181f127c7a09d858f014db2c602494d3e73e81e2e88e6841cbf`、主表 `0a1b326ddc71329d9b2e675291c1303a7746443ab147f7e2dec8b13acbf8d4bc`。对应定向 rescue 已完成真实错误 kernel 写前拒绝、正常 `WRITE_OK` 和一次重启；恢复后四段哈希、网络、配置、LuCI/QuickStart、SATA 和 Jellyfin 均正常，原始证据保存在 `backup/ci-47636718874/rescue-*.log` 与 `post-rescue-system-verification.txt`。未知表和未知 p1 的拒绝由隔离演练覆盖，未故意破坏真实布局。

旧 `flash_stable.sh` 和早期 WSL 写盘脚本不属于当前恢复路径。

## OTA 下载设置

Release 固件统一命名为 `ars2-sysupgrade.img`。OTA 页面提供可选“下载加速地址”，保存后按 `加速前缀 + 完整 GitHub Release URL` 请求文件，例如 `https://gh-proxy.com/https://github.com/0ct/ars2/releases/download/...`。留空表示直连，末尾 `/` 可省略。

加速地址只影响 Release 文件下载，不改变 GitHub API 查询、manifest 校验、SHA-256 或 `sysupgrade -T`。OTA 还要求 `SHA256SUMS` 中 `manifest.json` 和 `ars2-sysupgrade.img` 各有且仅有一个合法条目，并分别与下载内容及 manifest 中的镜像哈希一致；损坏或重复条目会在生成 `verified` 标记前拒绝。自定义 `base_url` 覆盖地址保持原样，不再叠加代理。应使用可信代理，不能关闭 TLS 校验。

## 信任边界

当前镜像启用 `REQUIRE_IMAGE_SIGNATURE=1`，包含 `ucert`，并在 fwtool trailer 中携带 OpenWrt usign/ucert 签名。页面检查、命令行 `sysupgrade -T` 和 stage2 写盘前都使用 `/etc/opkg/keys` 中的公钥验签；manifest 和 SHA-256 继续负责布局与逐段完整性检查。

正式 CI 公钥固定于 `ref/ars2-sysupgrade-signing-public-key.pub`，指纹为 `bbd9fa16c5b13031`。本地验收使用独立测试公钥，不属于正式 Release 信任链。APK 的 EC 签名与固件 usign/ucert 签名是两套机制，不能混用。

证书包含有效期，设备时间必须已通过 NTP 或人工校准。时间早于证书生效时间时验签会拒绝镜像；不要使用 `-F` 绕过。

`v25.12.5-ars2.8` 已完成 CI 签名、全部资产 SHA-256、真机升级、rescue、24 小时稳定性、stable/latest 发布和公网直连下载校验。设备端 `ars2-ota list` 可见新 stable；由于设备已运行同一镜像，没有自动再次执行 OTA 下载或升级。


## 当前集成候选的升级证据

上一阶段 run `49401280435`、提交 `882bda8ecf31794dd60e65776810ab3eade27187` 的镜像 SHA-256 为 `661139a0ff3af199632dc7b4b7e24227c7c2e5536f23217f5695818c77668543`，已通过正式 CI、独立 payload/rootfs/ABI/布局校验、远端散列和 `sysupgrade -T`，并完成一次默认保留配置升级；boot ID `c15530b2-f3b3-494e-99be-aeeaddb59220`，四段回读与目标一致。该候选未创建 tag 或 Release。其首轮 24 小时日志 Rust 报告为 INCOMPLETE（285 条、最大空洞 1174.453 秒），仅作为阶段证据。

合并头 `f4feda438b42f9f93dddeb85bafb1a5358f987b2` 的正式 run `49704701478` 全绿，artifact `ars2-ci-49704701478` 位于 `backup/overnight-20261214/integrated-49704701478-artifact/`，sysupgrade SHA-256 为 `e605463a5136d78da94bb51343644e11d2e98fe81ca9efb6b9651a43ac4f780d`。CI 的 image signing/payload/rootfs/layout 校验通过；独立解析 tar 确认 BOARD、manifest、kernel/DTB/root 哈希、尺寸和格式一致。主机侧 usign/ucert 工具不可用，未伪造 manifest 或 Release；最终签名授权依据是设备端 `sysupgrade -T` 对同一镜像成功返回四次 `OK`。

本机运行旧候选时通过 SSH 只读备份当前配置、完整 p1 和 512-byte fw table，哈希分别为 config `eb8fa084af346268344fa4dbb1b9b4c2730d0153ecbef17319032ede0d11ef08`、p1 `8e689d618ea1aecbcb6468ae3654d28a4a0e69b1ebf85ae6570a3f5135a1e193`、table `dbabc49fa2b4d90152236778440256f0d3d2456c18b2ef9a064371ad39035f3d`。使用该同一 artifact 完成远端 SHA 比对、`sysupgrade -T`、一次默认保留配置升级。升级会话在 `Commencing upgrade` 后断开属于切换期间预期现象；设备随后重新上线，未重复写入。新 boot ID `8e98ec6d-bc1f-42d0-8101-1da8be9ebeb2`，kernel/DTB/p1/table 回读均匹配候选。设备 release 字符串与 `uname -r` 仍报告 25.12.6 / 6.12.94，但 Dropbear 已更新到 2026.95-r1。

匹配当前升级前 table/p1 与该候选的恢复材料位于 `backup/overnight-20261214/integrated-49704701478-recovery/`，含原始基线、配置备份、派生 kernel/DTB/table/p1、`ars2-rescue-flash.sh` 和 SHA256SUMS；全部校验 OK。脚本的写入范围仅 kernel、DTB、p1 和 fw table，旧 table/p1 及目标守卫已绑定；不写 bootloader、rescue/gold、MBR、p2、p3 或 SATA。上一阶段 `49401280435` 恢复包保持原样，不混用。

本次写入后仍有未完成项：电压读数由旧 doctor 875000 µV 变为 1000000 µV，按用户决定本阶段不调整，作为后续课题；OpenClash 有效 DIRECT 配置语法、无效配置拒绝、loopback-only 受控启动、LAN TCP 命中 DIRECT、stop 恢复已验证，但认证后的 LuCI 浏览器页面仍未测。xfrpc 已通过一轮设备本机 frps + Windows 有线 LAN 客户端 3 秒 TCP/UDP 数据面冒烟（TCP 收到 185,335,808 B，UDP 256/256 包、0% 丢包）；完整原始 JSON、运行日志及配置恢复证据见 `baseline/xfrpc-router-frps-{tcp,udp}-final.json`、`baseline/xfrpc-router-frps-run-log.txt` 和 `decision-log.md`。xfrpc 当前已恢复 disabled；单轮结果不构成重复性能、WAN/公网验收。当前候选另有 v2 连续有效阶段窗口 287 条、86184.353 秒，独立阶段报告为 `STAGE_PASS`，官方严格报告仍为 `INCOMPLETE`，不伪称工具 PASS。该候选完成 CI、设备端镜像验证、一次保留配置 sysupgrade 和阶段稳定性评估；认证页面、真实 PPPoE/公网、严格温控对照和电压专项仍为 WIP。stable 与最小回退包未改动。
