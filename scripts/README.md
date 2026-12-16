# 构建与维护工具

统一入口位于仓库根目录：

```sh
make prepare   # 按 upstream.lock 获取主树和 feeds，并应用 ARS2 修改
make build     # 准备源码并构建 armsr/armv8 的 ARS2 固件
make verify    # Python 单元测试、Shell、ShellCheck 和 diff 静态检查
```

缺陷现状见 `KNOWN-ISSUES.md`，修复任务见 `ROADMAP.md`，构建与资源优化见 `OPTIMIZATION.md`。

默认构建树为 `.build/istoreos/`；可通过 `ISTOREOS` 指定已有目录。`sync_components.py` 的非预检校验优先使用显式 `--tree`，未指定时使用 `ISTOREOS`，两者均未提供时回退到 `<root>/.build/istoreos/`。macOS 由 `scripts-mac/mac_setup.sh` 处理 Homebrew 工具，Linux 使用 `scripts/apply_ars2.sh`。

## 上游同步预检

用两个显式指定的上游树运行只读 dry-run 预检：

```sh
python3 scripts/sync_components.py --preflight --base-tree /path/to/base --candidate-tree /path/to/candidate --output /path/to/preflight.json
```

预检只比较 `components.json` 声明的上游路径。它在独立临时副本中执行 strict-patch，不修改本地 ARS2 根目录或两个输入树，也不运行集成后的 `--final` 检查。`--output` 必须位于这些只读输入之外，其文件字节与标准输出相同。`PASS` 返回 0，检查失败返回 1，输入、提交来源或输出写入错误返回 2。

报告中的 `base_commit` 和 `candidate_commit` 分别记录主树 `source` 与各 feed 的实际 Git `HEAD`。顶层 `ars2` 记录本地仓库 `commit`、包含未提交修改的 `dirty` 状态和 `manifest_sha256`；非 Git 本地根目录的 `commit` 与 `dirty` 为 `null`。`changed_files` 记录新增、删除、修改、可执行位变化和类型变化。`component_results` 记录包含可执行位的非 feed 本地组件哈希及所有组件的上游哈希，`checks` 和 `failures` 记录 strict-patch 退出结果及结构化错误。overlay、exclusion 和 feed 的变化供复核，不单独导致失败；feed 条目不执行 strict-patch。

每个 strict-patch 必须在 `components.json` 的 `lifecycle` 中记录 `reason`、仓库内现有的 `tests/test_*.py` 验证入口 `verify`、`remove_when` 和 `upstream_pr`；没有实际上游 PR 时后者为 `null`。同步时，若 `upstream_pr` 是已合入链接且对应补丁已满足 `remove_when`，应删除本地补丁及其清单条目。

## 当前工具

| 文件 | 用途 |
| --- | --- |
| `scripts/prepare_upstream.py` | 按 lock 获取固定上游，并通过通用 `src-git ars2` 行接入固定提交的远程 `ars2` feed；不允许意外前进到分支头 |
| `scripts/install_feeds.py` | 按 `feed-install.json` 安装源包链接，并在集成后精确核对最终配置中的真实 Package 选择 |
| `scripts/check_upstream.py` | 生成供人工审核的上游 lock 更新 |
| `scripts/sync_components.py` | 按 `components.json` 核对自研组件、上游路径和集成后的必需/禁止文件 |
| `scripts/check_dropbear_security.py` | 拒绝 2025.89、错误 2026.95 hash、非 bundled libtom 和缺失/过期的登录安全补丁 |
| `scripts/prepare_go.py` | 下载并校验固定 Go 工具链 |
| `scripts/ci_firmware_fingerprint.py` | 对固件输入、runner ABI 和签名模式计算内容寻址 SHA-256 |
| `scripts/ci_normalize_source_times.py` | 将 CI 源文件时间归一到锁定提交，避免全新克隆使 OpenWrt host stamp 失效 |
| `scripts/ci_validate_image.py` | 打包受校验的验证上下文，并对新构建或缓存镜像执行完整 CI 验证 |
| `scripts/build_provenance.py` | 在完整镜像验收通过后生成确定性的构建来源 JSON |
| `scripts/apply_ars2.sh` | 注入 DTS、驱动、配置、页面和系统修复 |
| `scripts/package_kmod_repo.py` | 生成精确 ABI 的签名 kmod 仓库并拒绝元数据污染 |
| `scripts-mac/mac_integrate.sh` | 在无 KDIR 的全新树或已有构建树中统一集成 eMMC、GMAC、SATA 和 HWNAT |
| `scripts-mac/make_rescue_pack.py` | 从 sysupgrade 提取并校验恢复材料 |
| `scripts-mac/gen_flash_combined.py` | 生成绑定固件哈希和布局的 rescue 脚本 |
| `scripts-windows/ars2_stability.py` | Windows/macOS/Linux 通用的只读 SSH 稳定性采样器 |
| `scripts-mac/flash_release.sh` | 当前 release 基线恢复 |
| `scripts-mac/flash_integrated.sh` | 旧 integrated 基线恢复 |
| `scripts-mac/flash_rollback-quad-final.sh` | 早期 quad-final 回滚 |

镜像验收末尾生成 `output/ars2-build-provenance.json`，记录实际 ARS2 Git 状态、构建声明文件哈希、内核 release/vermagic、固件与 rootfs 清单信息及公钥哈希。`build_provenance.py` 默认使用仓库根目录和该输出路径，也可用 `--root`、`--output` 显式指定；缺失或无效输入会返回非零，重复生成不包含时间戳。`tests/test_build_provenance.py` 还覆盖镜像单字节变化后来源散列更新的行为。

在装有 Kiri 的 Windows 工作机上，可用以下命令对 `ars2-build` 中已有的 `/root/ars2-sata-111` 候选重跑 B4 真实负例：

```sh
kiri machine shell ars2-build -- python3 - < .audit/b4-real-negative.py
```

检查器只在 `/tmp` 制作副本，验证原副本正例、篡改后的来源散列、现有签名阶段拒绝、原文件不变和两轮输出一致。它不读取或复制私钥，也不访问真机。该检查不是真机验收。

只有显式设置 `ARS2_AUTHORIZED_KEYS` 才注入 SSH 公钥。CI 不读取本机 `.local` 文件。

## 修改约定

- DTS 只修改根目录 `rtd1296-ars2.dts`，覆盖层不保留第二份；驱动修改 `port/` 中对应主副本。
- armsr 的 image Makefile、DTS Makefile 和其他构建覆盖文件只维护 `istoreos-tree/` 中的副本，不在 `ref/` 保留第二份构建源。
- 页面修改通过 `patch_ars2_sysupgrade_ui.py` 或 `patch_quickstart_home.py` 注入。
- Docker 启动修改通过 `patch_ars2_docker.py` 注入；保留 `/mnt` 数据目录未挂载时拒绝启动的保护，启用 containerd snapshotter，并让 procd 在 dockerd 异常退出后按默认退避策略重启；containerd 只排除生产镜像不需要的 `containerd-stress`。
- taskd 修改通过 `patch_ars2_taskd.py` 注入；`task_add` 直接返回 `rc_procd` 的结果，LuCI 可以识别 procd 注册失败。重复启动仍被拒绝，停止后可重新注册。
- xfrpc 页面由 `upstream.lock` 固定提交的远程 `ars2` feed 中的 `luci-app-ars2-xfrpc` 显式安装原有两份 Lua 文件；`patch_xfrpc.py` 仍只修改上游 `xfrpc` 的 init 和版本，兼容旧式 typed sections 与当前 LuCI 通用代理配置，并将页面启动开关写入 `common.enabled`。新包的 `DEPENDS` 仅保留 `+xfrpc +luci-base`，`CONFLICTS:=luci-app-xfrpc` 同时覆盖 ipkg 互斥和经 `patch_apk_conflicts.py` 转换的 APK 负依赖；APK 3.0.5 已实测会在旧包已安装时以 breaks 拒绝新包，删除旧包后可成功安装。集成流程不再删除后者文件。
- `patch_apk_conflicts.py` 是通用且可上游提交的修复：仅严格匹配 `include/package-pack.mk` 中唯一的 APK `depends` 表达式，在行尾引号前追加由 `CONFLICTS` 生成的负依赖；不向 `DEPENDS` 添加负依赖，避免生成非法 Kconfig 符号。
- `patch_dropbear_cve_2026_146431.py` 只接受 pristine 2025.89-r3 或完整已修补树，使用带 SHA-256 自校验的 `dropbear-2025.89-r3-to-2026.95.patch` 同步 OpenWrt `93ddf3c` 的完整包；删除已被 2026.95 吸收的 0001–0008/910，保留并刷新授权密钥、root 空密码和其余 OpenWrt 补丁。`apply_ars2.sh` 随后再次调用 `check_dropbear_security.py`，防止错误版本、hash、系统 libtom 或旧补丁进入构建输入。
- `patch_cmake4.py` 仅为严格匹配的 lzo 2.10、tini 0.19.0、libwebsockets 4.3.3、ttyd 1.7.3 和 lucihttp 2023-03-15 增加 CMake 3.5 最低策略兼容参数，适配 CMake 4.x；按包名、版本、release 和原始选项校验，不改变其他包的 CMake 策略。
- `patch_tar_apk.py` 仅移除当前 APK 不接受的无版本 `EXTRA_DEPENDS=xz`，保留原 `select PACKAGE_xz-utils`/`select PACKAGE_xz`，避免在旧 Kconfig 中引入递归；不伪造版本号或删除压缩支持。
- `patch_gnutls_c23.py` 为严格匹配的 gnutls 3.8.5 显式选择 gnu23，解决其 gnulib 在旧默认语言级别下缺少 bool/static_assert 定义的问题；不关闭警告或测试。
- 构建产物、备份、私钥和本地配置不进入 Git。

## 恢复边界

旧实验脚本已删除。当前恢复只使用由最新固件哈希生成并带守卫的 `scripts-mac/flash_*.sh`；不要把上游 `scripts/feeds` 或旧安装器当作本仓库写盘工具。
