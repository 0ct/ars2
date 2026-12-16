# 服务生命周期审计

目标：审计 ARS2 的 Docker、Jellyfin、LinkEase、taskd 和相关 init 服务，只修复有本地失败证据的缺陷。

## 范围与输入

- 基线：`1d7154e0ff080e152bdd1a2b6eef3c8843cf8133`。
- 工作树：`ars2-services`。没有提交、推送、真机操作、CI 操作或 Release 操作。
- 实际输入来自 `upstream.lock` 锁定的 packages `f1c73e13`、store `a97ace34`、nas `a3f9f105` 和 nas_luci `4b5cec73`。临时上游副本位于被 Git 忽略的 `.cache/service-lifecycle/`。
- 主机测试使用 Windows Python 3.13.5 和 Git Bash 普通进程。procd、LuCI、Lua 和 util-linux `script` 不在本机运行环境中。

## 启动顺序与资源所有权

| 服务 | 顺序 | 当前行为 |
| --- | --- | --- |
| taskd / `tasks` | `START=49` | 每个任务使用独立 procd 实例，任务不自动 respawn |
| QuickStart | `START=92` | procd 管理，启用默认 respawn |
| startdhns | `START=93` | ARS2 默认禁用 |
| Docker | `START=99` | ARS2 默认禁用；启用后先检查 `/mnt` 存储，再注册 dockerd |
| LinkEase | `START=99` | procd 管理，启用默认 respawn；与 linkeasefull 冲突时拒绝手动启动 |
| LinkEase app entry | `START=99` | 统一管理 19290 端口和主进程，配置 respawn 3600/5/0 |
| linkeasefull | `START=100`、`STOP=10` | 控制 shim 转发到 app entry，不直接启动第二个主进程 |

`12-ars2-services` 只执行一次服务默认值迁移。它启用 QuickStart 和 tasks，禁用 startdhns 和 Docker。当前配置没有选择 LinkEase 或 Jellyfin 软件包。

当前锁定 nas_luci 不含 `luci-app-jellyfin`，所以 `apply_ars2.sh` 中的条件 Jellyfin 补丁没有输入文件。`verify_i2c_g2227.sh` 通过 `docker inspect` 每 5 秒读取一次 Jellyfin 健康状态，最多等待 120 秒。本轮没有 Jellyfin 容器或真机健康检查。

## 已确认缺陷与修复

### Docker 异常退出后不恢复

基线补丁生成的 init 没有 `procd_set_param respawn`。普通 shell 子进程模拟 dockerd，测试向它发送 SIGKILL，并统计启动次数。

基线输出：

```text
dockerd attempts after SIGKILL=1 expected=2
```

修复只在现有 dockerd procd 实例中增加默认 `respawn`。procd 使用系统配置的退避参数，未设置自定义重试次数。使用锁定上游完整 init 的修复后输出：

```text
dockerd attempts after SIGKILL=2 expected=2
```

存储保护没有改变。未挂载 `/mnt/sda1` 时仍记录拒绝错误且不注册实例，挂载就绪后正常注册。证据为 `docker-respawn-baseline-failure.txt`、`docker-respawn-process-baseline-failure.txt`、`docker-regression-before.txt`、`docker-regression-after.txt` 和 `docker-respawn-process-after.txt`。

### taskd 把注册失败报告为成功

上游 `task_add` 在 `rc_procd` 后无条件执行 `return 0`。模拟 procd 注册返回 42 时，基线输出为：

```text
mock procd registration failed
task_add observed_rc=0 expected_rc=42
```

修复删除固定的成功返回，让 `task_add` 返回 `rc_procd` 的状态。使用锁定上游完整 init 的修复后输出：

```text
mock procd registration failed
task_add observed_rc=42 expected_rc=42
```

新增测试还证明重复启动只注册一次，拒绝重复启动，停止后可再次注册，补丁重复执行字节一致。证据为 `taskd-add-baseline-failure.txt`、`taskd-regression-before.txt`、`taskd-regression-after.txt` 和 `taskd-add-after.txt`。

## 其他生命周期检查

- Docker 的容器 JSON 日志设置为 `max-size=50m`、`max-file=2`。dockerd 的 `nofile` 来自 `/proc/sys/fs/nr_open`。
- LinkEase 默认关闭详细 logger，进程 `nofile` 为 65535。其锁定的三项上游生命周期测试全部通过，覆盖安装冲突、手动启动冲突和 postinst 合约。结果见 `linkease-upstream-lifecycle.txt`。
- taskd 运行日志持续追加，且 `time_wait=-1` 禁止到期清理。当前没有大小上限或轮转，已登记为 KI-18。本轮未改变日志保留和删除行为。
- taskd 的 LuCI `tasks_log` 在日志长度小于客户端 offset 时提前返回，源码没有在该分支显式关闭文件。本机不能运行 Lua/LuCI，没有取得 FD 数量增长证据，因此未修改该路径。
- Docker、LinkEase 和 QuickStart 由 procd 管理主进程。taskd 通过 procd 管理任务，并由 util-linux `script` 包装子进程。本机没有实际 procd 和 `script`，没有宣称验证真实停止信号、孙进程清理或 PID 回收。
- 所有审查的锁定上游 init 脚本通过 `sh -n`。LinkEase、Jellyfin 和 QuickStart 没有取得新的缺陷证据，未修改其生产代码。

## 最终验证

- 基线完整 unittest：134 项通过，2 项跳过。见 `service-lifecycle-baseline-unittest.txt`。
- 修复后完整 unittest：141 项通过，2 项跳过。见 `service-lifecycle-final-unittest.txt`。
- 跳过项为 Windows 目录符号链接权限和可执行位支持，均来自既有 `test_sync_preflight.py`。
- `sh -n` 和可执行位检查通过。见 `service-lifecycle-final-shell.txt`。
- 全部仓库 Python 文件通过 `py_compile`。
- ShellCheck 未安装，没有 ShellCheck 结果。

未执行完整固件构建、真实 procd 停止和重启、真实 Docker 守护进程、Jellyfin 容器、LinkEase 二进制、taskd PTY 子进程、长任务日志写满或真机验证。这些路径需要 Linux/OpenWrt 运行环境或后续真机验收。
