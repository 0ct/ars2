# ARS2 优化与资源预算

本文记录值得做的节省及其边界。优化目标是缩短构建、减少无用产物、降低运行资源和维护成本，不以删除功能、削弱恢复能力或改变硬件布局换取表面数字。

## 先理解固定成本

ARS2 sysupgrade 由固定区域组成：

| 内容 | 当前布局长度 | 优化含义 |
| --- | ---: | --- |
| kernel | 21,672,448 B | 删除内核代码通常只减少有效内容，不改变固定槽位 |
| p1 SquashFS | 134,209,536 B | rootfs 未用空间会补零，下载包不会因删几个包自动缩小 |
| DTB、tar/metadata | 较小，按实际内容 | 不构成主要体积来源 |
| 完整 `.img` | 约 149 MiB | 不调整布局时基本保持固定 |

当前有效 SquashFS 约 80 MiB。软件包审计仍有价值，可以减少构建依赖、攻击面和根文件系统占用，但不能承诺减少 OTA 下载量。**不建议为了缩小下载包改变 p1、kernel 或 fw table 布局。**

## 本轮实施的构建节省

旧本地构建除了 ARS2 固件，还生成 generic initramfs、EFI、rootfs、u-boot 等不需要的产物。以下修改不改变 ARS2 的启动布局和功能：

| 优化 | 方法 | 保留的能力 |
| --- | --- | --- |
| 只构建 ARS2 设备 | 从 `TARGET_DEVICES` 移除 generic | ARS2 sysupgrade、kernel 和 DTB |
| 关闭 GRUB/EFI 镜像 | `CONFIG_GRUB_EFI_IMAGES=n` | 原 ARS2 bootloader/rescue 不动 |
| 关闭 cpio/targz 根文件系统输出 | `CONFIG_TARGET_ROOTFS_CPIOGZ/TARGZ=n` | sysupgrade 内仍含完整 root payload |
| 关闭内核 DEBUG_INFO | `CONFIG_KERNEL_DEBUG_INFO=n` | 保留 KALLSYMS、debugfs 和串口诊断 |
| 不生成 ARS2 initramfs | `KERNEL_INITRAMFS :=` | 正常主内核与 rescue 恢复 |
| 排除 containerd 压力测试工具 | 不安装 `containerd-stress` | dockerd、containerd、ctr、runc 和 shim |
| Release 只上传必要资产 | 不上传 APK、通用镜像和构建树 | 固件、manifest、校验、公钥和恢复脚本 |

旧构建中仅 generic initramfs 就约 306 MiB，generic EFI squashfs 约 87 MiB，cpio 和 ARS2 targz 各约 99 MiB。`containerd-stress` 在 rootfs 中占约 17.7 MiB（未压缩），但它只是压力测试工具。

本地完整构建已确认：

- generic/EFI/cpio/targz 和旧 `.bin` 均未再生成，发布目录从约 2.6 GiB 的混合产物降到约 185 MiB；
- 有效 SquashFS 从约 80 MiB 降到约 71 MiB；
- 最终 payload 中没有 `containerd-stress`，dockerd、containerd、ctr、runc 和 shim 均存在；
- 完整 sysupgrade 仍约 149 MiB，符合固定布局预期，未将补零变化误报为下载体积收益；
- 镜像内部 kernel、DTB、root 和派生 fw table 哈希全部通过。

CI 还会对 SquashFS 文件清单执行同样的必需组件/测试工具检查，避免只验证打包源码而漏掉最终镜像。

## 构建与 CI

### 1. 优先复用正确的缓存

当前最大的收益来自 host 工具和 ccache，而不是 apt 或 artifact 上传。缓存必须绑定上游 lock、目标配置和相关构建输入；命中后仍执行全部签名和镜像校验。

本轮修改 `config.fragment` 和 `scripts/apply_ars2.sh` 后，第一轮新配置构建会按设计使 host 缓存失效并重新保存；随后相同输入的构建才用于验证精确命中，不能把预期的首次失效计入异常。

内容寻址固件缓存已完成实测。run `49146019916` 的 attempt 1 在优化提交 `02a1dfb` 上完成完整构建和全部校验，总耗时 4563 秒；同一优化提交的 attempt 2 精确命中后，仍完成签名、payload、rootfs、QuickStart、静态和 CLI 检查，总耗时 72 秒。未优化基线 run `49111905566` 是另一个完整提交 `d7cf939`，不是 same HEAD；逐路径核对表明两者固件 source/package/lock/config 输入一致，workflow、validator、测试、CLI 和文档等优化相关路径不同。因此 5875→4563 秒（约 22.34% 缩短、1.29x）是“相同固件输入、不同工作流版本”的比较，不是同一完整 commit。冷/热总耗时比 63.38 倍，baseline/hot 是 81.60 倍，但 hot 是已验证 artifact 的 cached-validation 路径，不应表述为纯编译加速。未达到但不虚构 100 倍。冷构建主编译从基线 4150.313 秒降至 3204.79 秒。基线未记录峰值内存，热运行也不推断未采集的内存或 CPU 总量。

缓存异常的回退决策通过本地生产验证器故障注入验收：损坏 validation context 返回非零（hash mismatch），与 workflow 同源的决策逻辑输出 `required=true` 并删除旧 `output`；该记录保存在 `backup/followup-20261207/ci-cache-fault-result.json`。故障注入用的是生产 `ci_validate_image.py` 与工作流决策 shell，但一次性驱动命令没有保存为独立脚本，因此这是可审计的历史负例结果，不是当前可直接重跑的测试命令；没有在该负例后实际等待并完成另一轮完整 GitHub Actions 构建，故只证明验证拒绝及回退决策，不将异常后的 full build 标记为实跑通过。2026-12-18 早期 Windows WSL 检查时曾缺 `git`、`make` 和 `shellcheck`，该次只能运行 84 项 Python 测试（80 项通过，4 项因 Git 工具缺失而不能运行）；这不是当前完整验证状态。随后在 Kiri 隔离当前工作区快照中确认 make/Git/ShellCheck 可用，最新完整 `make verify` 为 106 项通过，且 Python 编译、shell 语法/执行位、ShellCheck 与 `git diff --check` 全部通过，具体快照与修订测试见 `backup/overnight-20261214/decision-log.md` 的 2026-12-18 记录。此验证不包含固件 build、GitHub Actions、签名 artifact 或真机部署。冷/热 CI 日志、artifact 散列、资源数据和限制保存在 `backup/followup-20261207/ci-performance-comparison.json` 及同目录关联文件。

已完成的两次实测如下。第二次运行相对第一次只有文档提交差异，固件构建输入相同；两次构建和镜像校验均成功。

| CI run | host 工具缓存 | ccache 命中 | ccache 本地占用 | Build ARS2 耗时 |
| --- | --- | ---: | ---: | ---: |
| [48905728102](https://github.com/0ct/ars2/actions/runs/48905728102) | miss | 12333 / 34030（36.24%） | 2.0 / 2.0 GB（100.0%） | 78m47.644s |
| [49111905566](https://github.com/0ct/ars2/actions/runs/49111905566) | hit | 7079 / 28969（24.44%） | 2.0 / 2.0 GB（99.99%） | 69m10.313s |

精确 host 命中对应约 9 分 37 秒的构建耗时下降，但 ccache 命中率没有提高，不能把全部收益归因于编译缓存，也不能仅凭缓存已满推断扩容有效。目前不调整 `CCACHE_MAXSIZE=2G`。后续虽已完成一组独立的固件内容寻址 cache 冷/热及异常回退实测，但它不等同于 host/ccache 连续三轮稳定性验证，也不证明所有缓存子系统均已稳定。

深度性能实验已采用内容寻址的固件产物缓存：指纹覆盖固件源码、构建脚本、runner ABI 和签名模式，文档、主机监测及 Rust CLI 源码不错误地使固件缓存失效。命中后仍重新执行全部测试、签名和镜像验证；验证失败会删除缓存展开目录并完整重建。该路径让相同固件输入避免重复编译，而不是把缓存命中当作校验通过；真实冷/热和故障注入结果见本节上方的实测记录。

host 工具重复构建已定位到上游 `find_md5` 将 `%T@` 文件时间计入 `.prepared` 哈希；同一 `ucert` 在两轮 CI 中的哈希分别为 `fe09965…` 和 `31a13b…`，证明全新克隆会绕过已恢复构建结果。CI 在源码准备后把源文件时间归一为锁定上游提交时间，再处理 host 构建标记；不修改上游依赖规则，也不关闭重建检查。run `49392072351` 另证明逐文件 touch 会破坏 Autotools 依赖并触发版本不匹配；现把 host 与 dl 文件统一为同一上游 epoch，避免 stamp 比下载源码更旧。该修改先在 Kiri 真实通过签名前置，再由最终 run `49401280435` 正式通过。

后续按数据决定：

- 连续三轮记录 host 命中、ccache 命中率和阶段耗时；
- 若源码下载仍占明显时间，再评估 feeds checkout 缓存；
- 若热缓存仍超过目标，再评估并发或 larger runner；
- 不用 ImageBuilder 替代包含 DTS/HWNAT 修改的内核构建。

#### 后续 CI 缓存研究与本地对照（研究分支）

2026-12-15 的原始日志归因显示，最新完整 CI 的主构建为 2:20:08，其中 `rust/host` 为 6338.94 秒，处于关键路径；签名前置阶段另约 19 分钟。较早日录中的完整主构建为 1:05:27 和 1:18:47。三份对照均为 host cache miss，不能据此声称时间归一化已修复热缓存，也不能把全部差异归因于内容寻址固件缓存。

Ruby 的一手 Makefile 证明 `RUBY_ENABLE_YJIT` 在 aarch64 默认打开，并以条件 `PKG_BUILD_DEPENDS` 拉入 `rust/host`。OpenClash 只需要 Ruby/YAML 脚本能力，YJIT 不是当前 stable 的既有功能。研究分支显式关闭 YJIT，并先以第二 Kiri worker 做真实 defconfig 和完整固件验证；没有完整构建证据前不推送为正式优化。

签名前置原先串行执行两个 make，且没有 `-j`。研究分支将四个既有目标合并为一次 `make -j$(nproc)`，证书生成和所有校验保持原样。本地 Kiri 已验证合并目标成功，但热树扫描耗时不作为提速比例；正式收益仍由 CI 记录。

后续缓存工作按以下顺序，且均需独立负例：

1. 若未来重新启用 YJIT，为 Rust host 单独建立内容寻址缓存，覆盖 target-specific 构建目录、安装前缀和 stamps；恢复后检查 rustc、目标 libcore 和实际 Ruby/YJIT 集成。不能只恢复 `.rust_installed`。
2. 将工具链与基础 host 缓存分离，key 绑定目标架构、GCC/binutils/musl/kernel headers、基础 host key 和 runner ABI。语言 host 包按实际依赖闭包处理，不能任意切分共享前缀。
3. Go bootstrap key 应包含 `prepare_go.py` 与 lock 中实际 Go 版本/散列，避免版本变化后旧目录被误认为有效。
4. 下载缓存继续依赖上游 `PKG_HASH` 校验，可拆分不可变源码、Rust bootstrap 和 Cargo registry，减少缓存驱逐。
5. Rust 成功而无关包失败时，独立保存已冒烟验证的 Rust 结果；失败固件不得进入已验证固件缓存。

验收必须包含同输入热构建、固件变更但工具链不变的强制 full build、Rust 恢复后目标 staticlib 集成、无关失败后续跑，以及 recipe/ABI 变化和文件篡改后的 miss/完整重建。记录分支、key、cache-hit、文件散列、阶段耗时和镜像校验，不用条件文本替代真实复用证据。

### 2. 保留通用定义，但不构建通用目标

armsr image Makefile 中保留上游 generic/EFI 定义，只取消目标选择。这比整段删除上游代码节省的源码很有限，却能降低后续同步冲突。

### 3. 定期干净构建

缓存是加速手段，不是正确性来源。上游大版本、工具链 ABI 或缓存异常时必须进行无缓存构建，防止继承旧对象。

## 镜像与软件包

### 可以审计的项目

当前 rootfs 未压缩普通文件约 285 MiB，其中 dockerd、containerd、Compose、Docker CLI、ctr 和 runc 是主要组成。这些属于明确保留的容器功能，不能为了体积数字直接删除；`containerd-stress` 则是已确认可排除的测试工具。

- 实际安装而未被 LuCI、iStore、QuickStart、Docker 或硬件支持的依赖；
- 同一功能的重复实现；
- 仅 generic 设备需要、却已意外进入 ARS2 rootfs 的包；
- 大型语言运行时、调试工具和不使用的文件系统驱动。

每个候选删除项都要记录反向依赖和 rootfs 实测变化。不能仅因包名陌生就删除。

### 不应作为优先项的项目

- 改变固定分区大小以减少下载量；
- 删除签名、验签和恢复工具；
- 为减少少量体积关闭所有诊断能力；
- 删除仓库中未编译的 HWNAT L3/L4 参考源码并声称“固件变小”。这些文件本来就不进入镜像。

## 运行时资源

### LuCI 与软件源检查

当前合并候选升级前已完成 QuickStart 页面 180 次刷新、约三分钟 `top` 采样：`quickstart` 平均 CPU 约 0.039%、峰值 3%；`uhttpd` 平均约 0.017%、峰值 2%。该样本不包含当前候选升级后的复测。2026-12-17 曾在隔离 `/tmp/ars2-apk-update-cpu-20261217` 根目录实际运行一次 `apk update --force-refresh`：exit 0，wall 6.84 秒、user 1.82 秒、sys 0.40 秒、peak RSS 14264 KiB，下载 7 个 APKINDEX；正式 installed DB 与 `distfeeds.list` 的后续只读哈希与历史值相同。但探测前未保存即时哈希快照、只有单轮且与旧阶段采样时段重叠，不能作为当前候选的验收或最终 CPU 成本结论；探测创建的 `/tmp/ars2-apk-update-cpu-20261217` 已在长稳窗口结束后删除，正式 installed DB 哈希删除前后均为 `022ac...697`。软件源检查 CPU 成本仍为 WIP，不根据单轮或页面定时器推算。

### 网络

LAN 单流和四流已接近千兆实际上限，继续盲调 RPS 的收益有限。主要优化空间是软件 NAT、checksum、skb 拷贝、锁竞争和真实 WAN flowtable。任何修改先 profiling，再做同拓扑 A/B。

### Overlay 遗留与清理边界

升级前只读统计为 348 个文件/163 MiB；当前集成候选为 `/overlay/upper` 580 个普通文件、约 180 MiB blocks，`/overlay` 总使用约 181.5 MiB。差异包含候选新增 OpenClash/Mihomo core（57,344,126 B）、UI/数据及新增软件包文件；升级脚本 12 条精确 stale-path allowlist 当前仍全部不存在。upper 中另有 45 个 whiteout 和正常 APK 状态/用户配置，均不因数量或年龄而视为垃圾。`/usr/sbin/.apk.<hash>` 有约 31 MiB 的 ELF 记录且 APK owner 查询无法关联；成因未明，保留不删。当前没有证据支持全 overlay 清理或扩大 allowlist。当前与历史的只读核对结论见 `backup/overnight-20261214/decision-log.md` 最新 P4 overlay 条目。

### Docker 与存储

当前已有两项有效控制：

- json-file 日志限制为单文件 50 MiB、2 个文件，避免单容器日志无限增长；
- Docker 默认不启用，使用 `/mnt/*` 数据目录时等待真实存储，失败不回退 tmpfs。

后续优先检查容器实际磁盘增长、日志和 overlay 使用量，不通过禁用存储保护换取启动速度。

### 内存与 CPU

四核和约 4 GiB 已验证。优化应以实际 `ps`、cgroup、内存压力和 CPU 采样为依据；不盲目减少缓存或限制服务内存。DVFS 的功耗收益必须在驱动完整后测量，见 `ROADMAP.md`。

I2C 前置候选只启用 DesignWare core/platform，并关闭本机不用的 Altera、i.MX、RIIC、SynQuacer 和 ThunderX 控制器。6.12 没有独立的 `I2C_DESIGNWARE_MASTER` 配置，master 对象由 CORE 直接构建，不能用手写无效配置项充当证据。裁剪后 ARM64 Image 为 21,606,912 B，低于 21,672,448 B 的打包上限，余量 65,536 B；这解决的是固定尺寸镜像边界，不是运行时性能优化。I2C/G2227 与受限 DVFS 已完成真机验收，但当前 stable 仍以正式 Release 记录为准。

进一步关闭 ARS2 不可能使用的 Rockchip 时钟平台后，默认 Image 再减少 491,520 B 至 21,115,392 B。加入 cpufreq、800/900 MHz PLL 和 G2227 写候选后的完整 DVFS Image 为 21,250,560 B，仍有 421,888 B 余量。裁剪只针对其他 SoC 的静态表，不删除 ARS2 网络、存储或温控能力。

800/900 MHz 各完成三轮四流 LAN TCP 测试。800 MHz 上传/下载中位数为 941.156/941.277 Mbit/s，900 MHz 为 941.201/941.254 Mbit/s；两者都达到千兆链路上限，900 MHz 无可测吞吐收益。单轮 CPU 采样显示上传平均占用可能从 69.1% 降至 61.2%，但不足以形成普遍结论；没有功耗计数据，不能用温度顺序变化代替功耗。性能原始数据保存在本地 `backup/dvfs-800-900-tested-20261206/`。

既有历史样本中，stable boot `8f531e1f-74ff-42f8-bfc9-25ec74b3d42e`（800 MHz/1100 mV）的空闲最后 10 分钟平均/峰值温度为 93.736/95.199°C，15 分钟 WAN 四流为平均约 101.533、峰值 103.856°C；DVFS boot `ecae9145-a1e3-4898-800f-b298363f0499`（800 MHz/875 mV）分别为 73.503/75.017°C 和平均 75.972/峰值 77.360°C。两边都是不同 boot 的前后独立测试，逐时室温、初始热平衡、测试顺序与精确相同负载流量未记录；stable 温度也显著高于其早前 24 小时样本。因此这只是观测差异，不满足严格“同室温、同负载”对照，不能将温差归因于电压或固件，更不构成当前集成候选的温控收益证明。两组接口 error 和 SATA CRC 均无增长；无功率计，不推导功耗收益。原始数据和限制见 `backup/overnight-20261214/thermal-existing-evidence.json`。

## 源码与维护成本

受控源码约 8 MiB，Git 元数据约 6.4 MiB，源码本身不是主要体积问题。本地 `.build/` 和 `backup/` 是忽略的测试与恢复材料，不进入 Release；清理本地磁盘不能替代构建优化。

已经采用的维护性节省：

- DTS、驱动和构建覆盖文件保持主副本唯一；
- QuickStart 等补丁在上游不匹配时明确失败，避免静默丢失修复；
- 通用定义尽量保留，仅关闭不需要的目标，降低同步成本；
- 构建、恢复和 OTA 脚本使用事务性输出、哈希和边界检查，减少故障排查成本。

厂商驱动中未编译的目录可以继续作为反汇编和同步参考。删除它们不会减少固件，反而可能增加后续研究成本。

## 优化验收要求

任何优化至少回答以下问题：

1. 节省的是构建时间、下载体积、rootfs、内存、CPU、存储还是维护成本？
2. 修改前后是否有同环境测量？
3. ARS2 sysupgrade 的有效 payload、签名和布局是否仍正确？
4. 网络、SATA、USB、Docker、温控和恢复是否回归？
5. 如果收益只来自固定布局的补零变化，是否误报为实际下载节省？

没有测量和验收标准的“极限优化”不进入 stable。
