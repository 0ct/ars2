# ARS2 Rust 验收工具：跨平台使用手册

`ars2` 是 ARS2 主线的只读验收与发布资产核验工具，支持 Windows、Linux 和 macOS。任何新会话都可以只依据本文件调用，不需要查阅此前的聊天记录。

设备命令通过系统 OpenSSH 读取 `/proc`、`sysfs`、SMART、Docker 状态和内核日志。工具不执行 sysupgrade、重启、rescue、写盘、调频调压或设备配置修改。

## 1. 新会话入口

开始主线验收前：

1. 阅读仓库根目录 `README.md` 和本文件。
2. 确认当前分支、候选 CI run、发布资产目录和证据目录。
3. Windows 优先使用已有 release 包；Linux/macOS 使用主机原生 Rust 构建。
4. `verify-release`、`doctor`、`monitor`、`report`、`trends` 可以按本文件直接调用。
5. 真机升级、重启、rescue 和其他写操作仍走仓库既有授权流程，不由本工具触发。

可以直接给新 AI 会话下达以下指令：

```text
阅读仓库根 README.md 和 tools/ars2-cli/README.md，使用其中的 Rust ARS2 CLI 验收当前候选。先核验发布资产，再执行真机只读 doctor；按当前主线需要启动 monitor 并用 report 判定，证据保存到 backup 下独立候选目录。设备写操作仍按仓库授权契约执行。
```

只需要长期稳定性采样时：

```text
按照 tools/ars2-cli/README.md，在当前平台使用 Rust ARS2 CLI 对 192.168.100.1 启动 24 小时、5 分钟间隔的只读监测，输出到 backup 下新的候选目录；结束后生成 JSON 报告并报告退出码、样本数和所有 issue。
```

## 2. 五个命令

| 命令 | 用途 | 主线使用位置 |
| --- | --- | --- |
| `doctor` | 一次性设备健康检查 | 升级前后、rescue 后、网络/存储测试前后 |
| `monitor` | 单次或长期 JSONL 采样 | 24 小时稳定性、负载和网络矩阵监测 |
| `report` | 判定日志为 PASS/FAIL/INCOMPLETE | 稳定性门槛和证据汇总 |
| `trends` | 汇总一份或多份完整日志的长期趋势 | 离线趋势复核，不接触设备 |
| `verify-release` | 核验 Release 文件、大小和 SHA-256 | CI 产物下载后、真机升级前、发布前 |

通用连接参数：

- `--host`：设备地址，默认 `192.168.100.1`。
- `--key`：SSH 私钥路径，必须是已有文件；私钥不进入仓库。
- `--connect-timeout`：SSH 建连超时，默认 5 秒。
- `--command-timeout`：单次 SSH 命令总超时，默认 25 秒。
- SSH 用户固定为 `root`，使用系统 `ssh`，每次运行采用独立临时 `known_hosts`。

`doctor`、`report`、`trends`、`verify-release` 支持 `--format human|json`，默认 `human`。`report`、`trends` 和 `verify-release` 的 `--output` 始终写结构化 JSON。`trends` 的 JSON 顶层是按输入顺序排列的报告数组。

## 3. Windows

### 3.1 直接使用已构建版本

在仓库根目录启动 PowerShell：

```powershell
Set-Location "$env:USERPROFILE\Documents\ARS2\ars2"

$ARS2 = ".\tools\ars2-cli\dist\ars2-windows-x86_64\ars2.exe"
$KEY = "$env:USERPROFILE\.ssh\ars2_mac"
$HOST_IP = "192.168.100.1"
$RUN = "backup\current-candidate"

New-Item -ItemType Directory -Force $RUN | Out-Null
```

`$KEY` 应替换为当前 Windows 用户实际可用的专用私钥路径。发布 ZIP 位于：

```text
tools\ars2-cli\dist\ars2-windows-x86_64.zip
```

### 3.2 从源码构建和打包

需要 Rust stable。打包脚本显式使用 `x86_64-pc-windows-gnullvm` 和 Rust 自带链接器，不需要 Visual Studio C++ Build Tools。

```powershell
rustup toolchain install stable-x86_64-pc-windows-gnullvm --profile minimal --component clippy,rustfmt
Set-Location "$env:USERPROFILE\Documents\ARS2\ars2\tools\ars2-cli"
.\package-windows.ps1
```

脚本运行格式检查、Clippy、测试和 release 构建，然后生成：

```text
dist\ars2-windows-x86_64\ars2.exe
dist\ars2-windows-x86_64\README.md
dist\ars2-windows-x86_64\SHA256SUMS
dist\ars2-windows-x86_64.zip
dist\ars2-windows-x86_64.zip.sha256
```

手工构建时：

```powershell
$env:RUSTUP_TOOLCHAIN = "stable-x86_64-pc-windows-gnullvm"
cargo build --release
```

可执行文件为 `tools\ars2-cli\target\release\ars2.exe`。

### 3.3 Windows 主线验收命令

核验当前候选发布资产：

```powershell
& $ARS2 verify-release "$RUN\dist" `
  --output "$RUN\release-report.json"
```

升级或 rescue 前后执行健康检查：

```powershell
& $ARS2 doctor --host $HOST_IP --key $KEY --format json |
  Out-File "$RUN\doctor.json" -Encoding utf8
```

单次采样并生成报告：

```powershell
& $ARS2 monitor --host $HOST_IP --key $KEY --once `
  --output "$RUN\once.jsonl"

& $ARS2 report "$RUN\once.jsonl" `
  --output "$RUN\once-report.json"
```

正式 24 小时采样：

```powershell
& $ARS2 monitor --host $HOST_IP --key $KEY `
  --duration 24h --interval 5m `
  --output "$RUN\ars2-final-24h.jsonl"

& $ARS2 report "$RUN\ars2-final-24h.jsonl" `
  --output "$RUN\stability-report.json"
```

## 4. Linux

### 4.1 构建

需要 Rust stable、系统 C 链接环境和 OpenSSH 客户端。在仓库根目录执行：

```bash
cd /path/to/ars2
cargo build --release --manifest-path tools/ars2-cli/Cargo.toml

ARS2="$PWD/tools/ars2-cli/target/release/ars2"
KEY="${ARS2_SSH_KEY:-$HOME/.ssh/ars2_mac}"
HOST_IP="192.168.100.1"
RUN="backup/current-candidate"
mkdir -p "$RUN"
```

将 `KEY` 替换为实际私钥路径，或先设置：

```bash
export ARS2_SSH_KEY=/path/to/ars2-private-key
```

### 4.2 Linux 主线验收命令

```bash
"$ARS2" verify-release "$RUN/dist" \
  --output "$RUN/release-report.json"

"$ARS2" doctor --host "$HOST_IP" --key "$KEY" \
  --format json > "$RUN/doctor.json"

"$ARS2" monitor --host "$HOST_IP" --key "$KEY" --once \
  --output "$RUN/once.jsonl"

"$ARS2" report "$RUN/once.jsonl" \
  --output "$RUN/once-report.json"
```

正式 24 小时采样：

```bash
"$ARS2" monitor --host "$HOST_IP" --key "$KEY" \
  --duration 24h --interval 5m \
  --output "$RUN/ars2-final-24h.jsonl"

"$ARS2" report "$RUN/ars2-final-24h.jsonl" \
  --output "$RUN/stability-report.json"
```

长期运行时确保主机不会睡眠或断开采样网络，可以使用既有终端会话管理工具保持进程运行，并保留终端日志。

## 5. macOS

### 5.1 构建

安装 Rust stable、Apple Command Line Tools，并使用 macOS 自带或已有的 OpenSSH 客户端。Apple Command Line Tools 可通过 `xcode-select --install` 安装。

在仓库根目录执行：

```bash
cd /path/to/ars2
cargo build --release --manifest-path tools/ars2-cli/Cargo.toml

ARS2="$PWD/tools/ars2-cli/target/release/ars2"
KEY="${ARS2_SSH_KEY:-$HOME/.ssh/ars2_mac}"
HOST_IP="192.168.100.1"
RUN="backup/current-candidate"
mkdir -p "$RUN"
```

私钥路径按本机实际情况设置，并确保私钥权限允许当前用户读取。需要收紧权限时：

```bash
chmod 600 "$KEY"
```

### 5.2 macOS 主线验收命令

参数与 Linux 完全一致：

```bash
"$ARS2" verify-release "$RUN/dist" \
  --output "$RUN/release-report.json"

"$ARS2" doctor --host "$HOST_IP" --key "$KEY" \
  --format json > "$RUN/doctor.json"

"$ARS2" monitor --host "$HOST_IP" --key "$KEY" --once \
  --output "$RUN/once.jsonl"

"$ARS2" report "$RUN/once.jsonl" \
  --output "$RUN/once-report.json"
```

24 小时采样：

```bash
"$ARS2" monitor --host "$HOST_IP" --key "$KEY" \
  --duration 24h --interval 5m \
  --output "$RUN/ars2-final-24h.jsonl"

"$ARS2" report "$RUN/ars2-final-24h.jsonl" \
  --output "$RUN/stability-report.json"
```

macOS 长期采样期间应接通电源，并防止系统睡眠和采样网络断开。

## 6. 发布资产目录要求

`verify-release <目录>` 需要以下五个文件：

```text
ars2-sysupgrade.img
manifest.json
SHA256SUMS
ars2-sysupgrade-signing-public-key.pub
ars2-rescue-flash.sh
```

检查内容包括 manifest schema、固件文件名和大小、必需资产、空文件、重复或非法 checksum 行、路径穿越、逐文件 SHA-256，以及 manifest 与实际固件哈希的一致性。`SHA256SUMS` 中列出的额外文件也会被核验。

该命令接受已组装的完整 Release/候选资产目录；只含镜像、拆分 payload 和公钥的原始 CI artifact 需要先按现有流程组装，不能被当作完整 Release 判定。命令负责发布资产完整性；固件 usign/ucert 签名继续由设备端 `sysupgrade -T` 验收。

## 7. 监测、续采和报告规则

时长参数接受 `300s`、`5m`、`24h`，也接受以秒为单位的正数。

`monitor`：

- `--once` 只采集一次。
- `--max-failures` 默认 3，连续三次 SSH 失败后停止。
- 远端脚本语法预检每次运行只执行一次。
- 每条样本立即写入并刷新 JSONL，成功和失败记录都保留原始错误。
- 发现重启、频率/电压/governor 漂移、非零 SATA CRC、严重内核日志或 Jellyfin 异常时停止。
- 同一输出文件续采时保留首条可达样本的基线并继续编号。
- 续采必须保持相同模式、时长和间隔；改变这些参数时使用新文件。
- 不完整 JSONL 尾部先保存为 `<输出文件>.interrupted`，再恢复写入；已有该备份时停止，避免覆盖证据。

`report`：

- `PASS`：达到时长、样本数和连续性要求，且没有验收异常。
- `FAIL`：出现不可达记录、异常重启、基线漂移、接口 error 增长、非零 SATA CRC、严重内核日志、Jellyfin 异常、必需字段缺失或数值无效。
- `INCOMPLETE`：没有致命异常，但日志为空、样本数不足、覆盖时长不足或采样空洞过大。
- 新 JSONL 自带模式、目标时长和间隔。
- 旧 Python JSONL 默认按 24 小时、300 秒间隔判定，可用 `--duration`、`--interval` 覆盖。

24 小时、5 分钟间隔的正式验收通常需要至少 288 条样本。每次 rescue、异常重启或基线变化后使用新的最终日志，旧日志保留为阶段证据。

`trends`：

```bash
"$ARS2" trends first-final-24h.jsonl second-final-24h.jsonl \
  --format json --output trends.json
```

- 只分析已经完成的日志。正在写入的 `monitor` 输出继续由 `report` 在到期后验收。
- 每份报告包含样本数、可达数、实际首末时间和跨度、最大采样间隔，以及 boot ID、频率、电压和 governor 的取值与变化次数。
- `mem_available_kb`、`temperature_mc` 和 `load1` 包含有效、缺失和无效样本数，以及最小值、最大值、首末净变化和每小时线性斜率。内存与温度另外提供 `r2` 和残差范围。
- `counters` 汇总双网口 errors、dropped 和 SATA CRC 的首末值、净变化、上升次数与下降次数。下降可来自重启或计数器复位，不能算作负增长。
- `services` 统计 Jellyfin 健康状态分布。
- `r2` 只表示线性拟合解释样本波动的比例。斜率、首末差或高 `r2` 都不能单独证明内存泄漏。结合重复日志、残差范围、负载、缓存和进程证据判断。
- `trends` 不改变 `report` 的验收结论。丢包增长等未纳入验收门槛的现象应记录为趋势观察。

## 8. 退出码

| 退出码 | 含义 | 主线处理 |
| ---: | --- | --- |
| 0 | `PASS` | 将输出纳入当前候选证据 |
| 1 | 验收、监测或发布核验 `FAIL` | 查看具体文件、样本和 issue，暂停晋升 |
| 2 | 参数、输入、JSONL、I/O 或 SSH 启动错误 | 修正调用或输入后重试 |
| 3 | `INCOMPLETE` | 继续采样或重新完成完整时段 |

## 9. 证据组织

所有现场证据放在 Git 忽略的 `backup/` 下，每个候选使用独立目录：

```text
backup/<候选或CI-run>/
├── dist/                     # 同一候选的五个发布资产
├── release-report.json
├── doctor-before.json
├── doctor-after.json
├── ars2-final-24h.jsonl
└── stability-report.json
```

主线推荐顺序：

```text
同一 artifact 的 verify-release
→ 升级前 doctor
→ 既有授权升级/rescue 流程
→ 升级或恢复后 doctor
→ 新日志 24 小时 monitor
→ report PASS
→ 纳入 stable 发布证据
```

## 10. 开发和跨平台验证

Windows 使用 `package-windows.ps1`。Linux/macOS 在 `tools/ars2-cli` 下执行：

```bash
cargo fmt --check
cargo clippy --all-targets -- -D warnings
cargo test
cargo build --release
```

仓库原有验收在根目录执行：

```bash
make verify
```

有 Docker 的主机也可以在仓库根目录运行 Linux 测试：

```bash
docker run --rm \
  -v "$PWD:/work" \
  -w /work/tools/ars2-cli \
  rust:1.100.1-slim-bookworm \
  sh -c 'cargo fmt --check && cargo clippy --all-targets -- -D warnings && cargo test && cargo build --release'
```

测试覆盖健康样本、稳定计数、线性内存变化、重启后的计数器复位、缺失字段、非法 JSONL、采样不足、断线、异常重启、基线漂移、接口 error 增长、错误哈希、缺失发布资产、JSONL 中断恢复、单次远端预检和 CLI 退出码。
