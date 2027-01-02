# Codex ↔ Antigravity Bridge Kit

> **RC5** 包含[双端预检和回执核验](LOCAL.md)及[注册与运行时恢复](docs/recovery.md)。

[中文图解与快速安装](README.md) · [English](README.en.md) · [下载 Windows 候选版](https://github.com/wangtengteng888/codex-antigravity-bridge-kit/releases/tag/v8.0.0-rc.5) · [上游项目](https://github.com/buidangminh23/codex-mcp-bridge/tree/908740a05ba5bd68eb60591811836989a3cfbd95)

**v8.0.0-rc.5 · Windows · MIT**

本工具包维护 Codex Desktop 与 Antigravity Desktop 之间的双向 MCP 桥接。适用于已经安装并注册 `@minhspark/codex-mcp-bridge@3.2.5` 的 Windows 用户。首次安装或希望自动识别增量时，请按[首页](README.md)使用 setup.py。下文的 install.py 只管理核心模块。工具包独立维护，与 OpenAI、Google 和上游项目没有官方隶属关系。

## 解决哪些问题

- 项目改名或移动后，已明确归属的旧对话若与当前登记目录不符，桥接返回 `PROJECT_PATH_CHANGED`。请从正确目录继续，保留旧对话记录。
- 切换 API 后丢失注册、桌面升级后 Relay 无法启动时，按[故障诊断](docs/recovery.md)核对同账号基线和签名运行时。
- 删除旧项目后，历史回执可能阻塞热重载。仅在原目录确实消失、请求和身份信息匹配、原生回复已完成且落盘时，跳过对应内存观察记录。保留磁盘回执和已有权限。
- 新建的 Codex 任务暂时未在列表中出现时，继续按原请求查询，防止重复创建。
- 正向在线查询以接收端已记录的回复为准，避免提前报告成功。
- 运行检查区分桌面进程和独立命令行会话，检查父进程链、启动时序、Node 参数、模块文件及指定的原生 PID 配对。

## 校验、安装与回退

准备 Windows、Python 3.12、Node.js 24，以及 Git 项目需要的 Git。在发布页下载附带的 ZIP，核对压缩包 SHA-256，再解压到安装目录以外的独立目录。在解压根目录打开 PowerShell，运行以下命令。若安装位置不同，请把 `$Install` 设为直接包含 `node_modules` 的绝对目录。

```powershell
$ErrorActionPreference = 'Stop'
foreach ($line in Get-Content -LiteralPath ./SHA256SUMS) {
    if ($line -notmatch '^([0-9a-f]{64})  (.+)$') { throw 'Invalid manifest' }
    $expected = $Matches[1]
    $file = $Matches[2]
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $expected) {
        throw "Checksum mismatch in $file"
    }
}
```

使用 setup.py 时，校验完成后返回[安装命令](README.md#自己运行安装器)。仅维护已有核心时再执行下列操作。

```powershell
$Install = Join-Path $env:LOCALAPPDATA 'codex-mcp-bridge'
python -B ./install.py plan --install $Install
if ($LASTEXITCODE) { throw 'Check the installation and file hashes' }
```

RC5 与 RC4 的默认核心相同。已安装 RC4 时请用本次解压目录中的新版工具进行检查和恢复。安装器支持已知的上游 3.2.5、V7 和 V8 核心文件组合。遇到未知修改或混装请保留原件，查清差异。若计划中没有变更，跳过 apply，保留上次的备份。

确认没有在途任务或待审批请求后，使用独立、私有且不参与网盘同步的新备份路径，记下输出的路径。

```powershell
$Backup = Join-Path $env:LOCALAPPDATA ('bridge-rollback-' + [guid]::NewGuid())
Write-Output $Backup
python -B ./install.py apply --install $Install --backup $Backup
if ($LASTEXITCODE) { throw 'Installation stopped' }
python -B ./install.py check --install $Install
if ($LASTEXITCODE) { throw 'Check failed' }
```

需要回退时先确认服务空闲，将 `$Backup` 指向本次安装的原备份，再运行以下命令。

```powershell
python -B ./install.py rollback --install $Install --backup $Backup
if ($LASTEXITCODE) { throw 'Inspect backup and installed files' }
python -B ./install.py plan --install $Install
```

可选的 `--diagnostics` 涉及守护进程，在同一操作的 plan、apply、check 和 rollback 中需一致使用。新增匿名计数、等待时长和重试退避要在服务下次安全启动后才会生效。此次真实桌面验收只覆盖默认核心，诊断组件只做了隔离测试。

## 注册备份与恢复

`setup.py apply` 有改动时会在本机应用数据目录输出独立备份路径。核心文件有变更时，用其 `modules` 子目录作为上文的 `$Backup`。首次注册另存本机配置快照，这些文件可能含敏感信息，切勿上传。若进程中断，请先查实际文件，避免重复登记。

首次注册涉及多个应用，模块回退只能恢复上游模块。恢复注册前，等两端空闲，核对 `before.json`、快照摘要和期间其他改动。仅撤销本轮新增的桥接条目或恢复对应原值，保留其他变更。`null` 表示原先没有该文件。不得因此删除整个配置、会话、既有授权或撤销记录。

| 快照键 | 相对用户主目录的原位置 |
|---|---|
| codex | `.codex/config.toml` |
| relay | `.codex/native-relay.json` |
| mcp | `.gemini/config/mcp_config.json` |
| settings | `.gemini/config/config.json` |
| sidecar | `.gemini/config/sidecars/codex-bridge/sidecar.json` |
| policy | `.config/GptClaudeBridge/projects.json` |

Windows 可能重定向备份和恢复记录目录。常规 Python 和 Microsoft Store 版 Python 都可能遇到这种情况。请用实际位置查找文件，在原启动环境中用原始路径撤销。详见[查找备份](docs/recovery.md#windows-备份路径重定向)。

## 如何判断更新已生效

默认安装可在 PowerShell 中设置 `$Install = Join-Path $env:LOCALAPPDATA 'codex-mcp-bridge'`，执行 `python -B ./install.py check --install $Install`。

基础 npm 版本仍显示 3.2.5。分别在 Codex 调用 `antigravity_bridge_status`、`native_relay_status`，在反重力调用 `agent_bridge_status(checkReadiness=true)`。确认重载状态为 current、发送方 verified、Codex 可用且可新建。

```powershell
$Project = Read-Host 'Absolute path of an authorized project'
node ./runtime.mjs $Install $Project --wait-sec=30
```

多实例时使用原生状态中的主管和工作进程号，替换下列示例数字。重载后要重新取值。

```powershell
node ./runtime.mjs $Install $Project `
  --pin=antigravity-bridge:101:102 `
  --pin=native-relay-companion:103:104 `
  --pin=antigravity-outbound-bridge:105:106
```

退出码 2 时先检查 issues。独立命令行会话的问题列在 warnings 中。主动等待范围为 0 至 120 秒，已开始的系统查询可能另需时间。Git 的 agentEstimate 只估计反重力环境。未知宿主、无法核实的历史回执或未决请求仍可能阻断切换。

使用 [check_receipts.py](LOCAL.md#只读核验真实短码) 复核真实回执。真实验收在同一授权项目完成。Codex 新建反重力对话并向同 ID 续发。反重力在该对话核对就绪状态后新建独立 Codex 任务，确认该任务空闲再向同 ID 续发。用四个独立随机短码核对原生回复和磁盘回执。只计 `reply_received`、`completed=true`、来源分别为 `native-transcript` 和 `codex_desktop_rollout`、内容相符的结果。若只收到 accepted 或出现延迟，按原 requestId 查询，不重发。

## 复现自动化测试

在仓库根目录运行 `python -B ./tests/run.py`。脚本在临时目录用 `npm ci --ignore-scripts` 安装锁定依赖，重建测试用的 V7 文件并核对摘要。无需私人配置、旧备份或桌面登录。

RC5 测试覆盖 77 项 Node 测试和 61 项 Python 测试，另有 7 组安装回退检查和隔离安装检查。真实桌面验证范围见[首页](README.md#验证范围)。

许可和修改范围见 [LICENSE](LICENSE) 与 [NOTICE](NOTICE)。提交问题时仅提供版本、系统、脱敏错误和最小复现步骤。请勿公开令牌、完整配置、私人目录、会话内容或完整请求编号。
