# ARS2 Rust 验收工具

`ars2.exe` 是 Windows 主机端的只读验收与发布资产核验工具。设备命令只通过 SSH 读取 `/proc`、`sysfs`、SMART、Docker 状态和内核日志，不执行升级、重启、恢复写盘、调频调压或配置修改。

## 构建

需要 Rust stable。Windows 打包脚本显式使用 `x86_64-pc-windows-gnullvm` 和 Rust 自带的 `rust-lld`，不需要 Visual Studio C++ Build Tools；Linux 使用主机原生 stable 工具链。

```powershell
rustup toolchain install stable-x86_64-pc-windows-gnullvm --profile minimal --component clippy,rustfmt
cd tools\ars2-cli
$env:RUSTUP_TOOLCHAIN = "stable-x86_64-pc-windows-gnullvm"
cargo fmt --check
cargo clippy --all-targets -- -D warnings
cargo test
cargo build --release
```

可执行文件位于：

```text
target\release\ars2.exe
```

也可以在 PowerShell 中运行 `.\package-windows.ps1`。脚本会执行上述检查，并在 `dist\` 生成：

- `ars2-windows-x86_64\ars2.exe`；
- `ars2-windows-x86_64\README.md`；
- `ars2-windows-x86_64\SHA256SUMS`；
- `ars2-windows-x86_64.zip` 和对应 `.sha256` 文件。

## 通用参数

`doctor` 和 `monitor` 使用相同的连接参数：

```powershell
$key = "<SSH 私钥路径>"
.\ars2.exe doctor --host 192.168.100.1 --key $key
```

- `--host`：默认 `192.168.100.1`。
- `--key`：必填，必须是已有文件；工具不会读取或输出私钥内容。
- `--connect-timeout`：SSH 建连超时，默认 5 秒。
- `--command-timeout`：单次 SSH 命令总超时，默认 25 秒。
- `--format human|json`：`doctor`、`report` 和 `verify-release` 的输出格式，默认 `human`。

SSH 使用系统 `OpenSSH`，关闭交互式认证提示，并为每次运行使用独立的临时 `known_hosts`。设备固定使用 `root` 用户。

## doctor

```powershell
.\ars2.exe doctor --key $key
.\ars2.exe doctor --key $key --format json
```

检查设备可达性、boot ID、运行时间、四核在线状态、内存、温度、频率、电压、governor、双网口错误、SATA CRC、严重内核日志和 Jellyfin。缺失、空值、非数值或不健康状态均会产生具体 issue，并返回非零退出码。

## monitor

单次采样：

```powershell
.\ars2.exe monitor --key $key --once --output ars2-once.jsonl
```

24 小时采样，每 5 分钟一次：

```powershell
.\ars2.exe monitor --key $key --duration 24h --interval 5m --output ars2-24h.jsonl
```

时长参数接受 `300s`、`5m`、`24h`，也接受以秒为单位的正数。`--max-failures` 默认 3，连续三次 SSH 失败后停止。远端脚本语法预检每次运行只执行一次，每条样本立即写入并刷新 JSONL；成功和失败记录都保留原始错误信息。

使用同一个输出文件再次运行会保留首条可达样本的基线并继续编号。续采时必须保持相同的模式、时长和间隔；需要变更这些参数时使用新文件。正常 JSON 行缺少末尾换行会自动补齐。若进程中断留下不完整的最后一行，工具先把原始尾部保存为 `<输出文件>.interrupted`，再截去该尾部继续写入；已有 `.interrupted` 文件时停止，避免覆盖证据。

`monitor` 会立即拒绝频率、电压、boot ID 或 governor 漂移、非零 SATA CRC、严重内核日志及非 healthy 的 Jellyfin。完整日志的最终判定由 `report` 完成。

## report

```powershell
.\ars2.exe report ars2-once.jsonl
.\ars2.exe report ars2-24h.jsonl --output stability-report.json
.\ars2.exe report ars2-24h.jsonl --format json
```

判定规则：

- `PASS`：达到所需时长、样本数和连续性，且没有验收异常。
- `FAIL`：出现不可达记录、异常重启、频率/电压/governor 漂移、接口错误增长、非零 SATA CRC、严重内核日志、Jellyfin 异常、必需字段缺失或数值无效。
- `INCOMPLETE`：没有致命异常，但日志为空、样本数不足、覆盖时长不足或采样间隔出现过大空洞。

新工具写出的 JSONL 自带模式、目标时长和间隔。读取旧 Python 工具的 JSONL 时默认按 24 小时、300 秒间隔验收，可以显式覆盖：

```powershell
.\ars2.exe report old-log.jsonl --duration 24h --interval 5m
```

`--output` 始终写结构化 JSON 报告，与屏幕选择人类可读或 JSON 格式无关。

## verify-release

```powershell
.\ars2.exe verify-release <发布目录>
.\ars2.exe verify-release <发布目录> --format json --output release-report.json
```

核验 `manifest.json`、`SHA256SUMS`、固件、`ars2-sysupgrade-signing-public-key.pub` 和 `ars2-rescue-flash.sh`。检查 manifest schema、固件文件名与大小、必需文件、重复或非法 checksum 行、路径穿越、空文件、逐文件 SHA-256，以及 manifest 与固件实际哈希的一致性。所有列在 `SHA256SUMS` 中的额外文件也会被核验。

该命令核验发布资产完整性；固件的 usign/ucert 签名仍由设备端 `sysupgrade -T` 验证，本工具不会调用升级命令。

## 退出码

| 退出码 | 含义 |
| ---: | --- |
| 0 | `PASS`，命令成功 |
| 1 | 验收或发布资产核验为 `FAIL`，或监测发现设备异常 |
| 2 | 参数、输入文件、JSONL、I/O 或 SSH 启动错误 |
| 3 | 报告为 `INCOMPLETE` |

## 开发与验证

```powershell
cargo test
cargo clippy --all-targets -- -D warnings
cargo fmt --check
cargo build --release
```

测试覆盖健康样本、缺失字段、非法 JSONL、采样不足、断线、异常重启、基线漂移、错误增长、错误哈希、缺失发布资产、JSONL 中断恢复和 CLI 退出码。真实设备验收应显式运行 release 版 `doctor` 与 `monitor --once`，再对生成的日志运行 `report`。
