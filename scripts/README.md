# 构建与维护工具

统一入口位于仓库根目录：

```sh
make prepare   # 先检查三条插件安装验收记录，再按 upstream.lock 准备源码
make build     # 安装闭环通过后准备并构建 armsr/armv8 的 ARS2 固件
make verify    # Python 单元测试、Shell、ShellCheck 和 diff 静态检查
```

默认 `ARS2_BUILD_PROFILE=pure`，固件不预装 OpenClash/Mihomo/xfrpc，也不带 xfrpc 专用 LuCI 页面，只使用基础 `dnsmasq`。相关代码、锁定资产、安装器、xfrpc 补丁和功能测试仍保留在源码仓库。OpenClash 安装器仅安装已通过候选 APK 信任 key 的锁定插件包；来源 APK 若签名不受信会由普通 `apk add` 拒绝，不允许使用 `--allow-untrusted` 绕过。仅在明确需要构建代理集成**测试镜像**时才显式使用 `ARS2_BUILD_PROFILE=proxy-bundles make build`；该 profile 会选择 `dnsmasq-full/nftset`、所需 kmod/Ruby/YAML、xfrpc 和 LuCI，并加入锁定的 OpenClash 安装器/运行时锁。它只生成含代理组件的整机测试配置，不生成可供纯净版用户直接安装的插件 APK/feed，也不是可发布候选；签名受信的按需安装路径仍未闭环，详见 `KNOWN-ISSUES.md`。固件 fingerprint 将 profile 纳入散列，pure 与 proxy-bundles 不会共享 artifact cache。

缺陷现状见 `KNOWN-ISSUES.md`，修复任务见 `ROADMAP.md`，构建与资源优化见 `OPTIMIZATION.md`。

默认构建树为 `.build/istoreos/`；可通过 `ISTOREOS` 指定已有目录。macOS 由 `scripts-mac/mac_setup.sh` 处理 Homebrew 工具，Linux 使用 `scripts/apply_ars2.sh`。

## 当前工具

| 文件 | 用途 |
| --- | --- |
| `scripts/prepare_upstream.py` | 按 lock 获取固定上游，不允许意外前进到分支头 |
| `scripts/check_upstream.py` | 生成供人工审核的上游 lock 更新 |
| `scripts/sync_components.py` | 按 `components.json` 核对自研组件、上游路径和集成后的必需/禁止文件 |
| `scripts/prepare_go.py` | 下载并校验固定 Go 工具链 |
| `scripts/ci_firmware_fingerprint.py` | 对固件输入、runner ABI 和签名模式计算内容寻址 SHA-256 |
| `scripts/ci_normalize_source_times.py` | 将 CI 源文件时间归一到锁定提交，避免全新克隆使 OpenWrt host stamp 失效 |
| `scripts/ci_validate_image.py` | 打包受校验的验证上下文，并对新构建或缓存镜像执行完整 CI 验证 |
| `scripts/apply_ars2.sh` | 注入 DTS、驱动、配置、页面和系统修复 |
| `scripts/package_kmod_repo.py` | 生成精确 ABI 的签名 kmod 仓库并拒绝元数据污染 |
| `scripts-mac/mac_integrate.sh` | 在无 KDIR 的全新树或已有构建树中统一集成 eMMC、GMAC、SATA 和 HWNAT |
| `scripts-mac/make_rescue_pack.py` | 从 sysupgrade 提取并校验恢复材料 |
| `scripts-mac/gen_flash_combined.py` | 生成绑定固件哈希和布局的 rescue 脚本 |
| `scripts-windows/ars2_stability.py` | Windows/macOS/Linux 通用的只读 SSH 稳定性采样器 |
| `scripts-mac/flash_release.sh` | 当前 release 基线恢复 |
| `scripts-mac/flash_integrated.sh` | 旧 integrated 基线恢复 |
| `scripts-mac/flash_rollback-quad-final.sh` | 早期 quad-final 回滚 |

只有显式设置 `ARS2_AUTHORIZED_KEYS` 才注入 SSH 公钥。CI 不读取本机 `.local` 文件。

## 修改约定

- DTS 只修改根目录 `rtd1296-ars2.dts`，覆盖层不保留第二份；驱动修改 `port/` 中对应主副本。
- armsr 的 image Makefile、DTS Makefile 和其他构建覆盖文件只维护 `istoreos-tree/` 中的副本，不在 `ref/` 保留第二份构建源。
- 页面修改通过 `patch_ars2_sysupgrade_ui.py` 或 `patch_quickstart_home.py` 注入。
- Docker 启动修改通过 `patch_ars2_docker.py` 注入；containerd 只排除生产镜像不需要的 `containerd-stress`。
- xfrpc 通过 `patch_xfrpc.py` 兼容旧式 typed sections 与当前 LuCI 通用代理配置，并将页面启动开关写入 `common.enabled`。
- `patch_cmake4.py` 仅为严格匹配的 lzo 2.10、tini 0.19.0、libwebsockets 4.3.3、ttyd 1.7.3 和 lucihttp 2023-03-15 增加 CMake 3.5 最低策略兼容参数，适配 CMake 4.x；按包名、版本、release 和原始选项校验，不改变其他包的 CMake 策略。
- `patch_tar_apk.py` 仅移除当前 APK 不接受的无版本 `EXTRA_DEPENDS=xz`，保留原 `select PACKAGE_xz-utils`/`select PACKAGE_xz`，避免在旧 Kconfig 中引入递归；不伪造版本号或删除压缩支持。
- `patch_gnutls_c23.py` 为严格匹配的 gnutls 3.8.5 显式选择 gnu23，解决其 gnulib 在旧默认语言级别下缺少 bool/static_assert 定义的问题；不关闭警告或测试。
- 构建产物、备份、私钥和本地配置不进入 Git。

## 恢复边界

旧实验脚本已删除。当前恢复只使用由最新固件哈希生成并带守卫的 `scripts-mac/flash_*.sh`；不要把上游 `scripts/feeds` 或旧安装器当作本仓库写盘工具。
