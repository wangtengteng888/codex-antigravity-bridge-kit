# Windows 双端预检和验收

请使用 v8.0.0-rc.5 的 Windows ZIP 附件并先核验压缩包和 SHA256SUMS。RC5 沿用 RC4 的默认核心与 3.2.5 依赖锁，更新备份提示和测试环境。使用本版解压目录中的工具执行下列检查。项目改名、切换 API 或 Relay 失效时参见[恢复指南](docs/recovery.md)。参见[次机修复记录](docs/windows-second-pc-fixes.md)。

## 安装前先核对桌面项目

1. 登录两个桌面客户端。在 Codex 添加本地目录。在反重力首页选择 New Project → Add Folder → Create，选择同一目录。只登录、打开聊天或建立同名目录都不能替代登记。两个应用应指向同一个主文件夹，避免重复登记和链接。
2. 检查反重力项目的有效权限预设。需要减少逐次询问时，由机主决定是否在受信任项目使用极速（Turbo）。该预设影响面大，工具自己的 Ask、Deny 与系统审批仍然有效。安装器只报告预设和规则数量，不会代设极速或写入 Allow。普通模式同样可以通信，可能需要逐次确认。
3. 将本目录放在用户安装目录外。在 PowerShell 中设置实际路径并执行预检。

```powershell
$Project = Read-Host '共同项目的绝对路径'
$Install = Join-Path $env:LOCALAPPDATA 'codex-mcp-bridge'
python -B ./setup.py plan --project "$Project"
```

预检检查两端已登记的本地目录、显式拒绝、原生 CLI 登录、权限字段和已有桥接策略。私有配置只在本机读取。Codex 新版从 `.codex-global-state.sqlite` 只读查询全局 `local-projects`。仅当该库不存在时才读旧版 `.codex-global-state.json`。库忙、损坏或记录不唯一时先核实客户端登记，禁止删除数据库或改写历史快照。预检显示的是所有授权规则的计数，具体 MCP 工具审批还需分别核对。静态检查不能证明客户端已加载或实时发送方已验证。若显示 CLI_VERSION_DIFFERENCE，以安装器实际选用的原生版本为准，不要为旧版命令行修改个人配置。

## 处理 BROWSER_POLICY_MISSING

3.2.5 在普通权限分支要求可识别的 browserJsExecutionPolicy。即使状态工具已批准，缺少该字段仍会导致 ANTIGRAVITY_SENDER_UNVERIFIED。迁移默认分支有单独条件。只有两级均未设置且机主明确同意时，才在单文件夹项目运行以下命令。它禁止该项目执行浏览器脚本，不会开启任何浏览器权限。

```powershell
python -B ./project_browser.py --project "$Project" --disable
python -B ./setup.py plan --project "$Project"
```

工具先备份并打印本机私有目录，再更新项目。已禁用时再次执行不写入。已有其他策略、共享多目录项目、目录未匹配或显式不信任时拒绝修改。需要撤销时运行以下命令。若期间项目发生其他改动，工具会停止，以免覆盖新配置。

```powershell
$Backup = Read-Host '上述项目策略备份的绝对路径'
python -B ./project_browser.py --project "$Project" --restore "$Backup"
```

## 注册与重载

按 [安装说明](README.md#自己运行安装器) 选择与现状匹配的 apply 命令。在已注册且 changed=[] 时跳过写入。实际注册前仍须确认无活动请求、无待批任务。运行以下检查。

```powershell
python -B ./install.py check --install "$Install"
node ./runtime.mjs "$Install" "$Project" --wait-sec=30
```

无配置或零字节文件报告 NO_AGENT_BRIDGE，损坏的非空文件报告 MCP_CONFIG_INVALID_JSON。新服务未启动或未确认宿主时会在时限内复查。若首次注册后仍只有 Sidecar，等客户端空闲，正常重新打开缺少服务的客户端，再核验原生状态和三个 PID 配对。不要强退、重复安装或用 CLI 代发。

## 只读核验真实短码

将四项测试的完整编号和短码放在安装目录与本工具包之外的私有 JSON 文件中。字段为 requests 和 codes，各为四个不同字符串组成的数组，依次对应正向新建、正向续发、反向新建、反向续发。不要包含控制消息。若另有两次追加续发，请保留原四项，按正向追加、反向追加的顺序各加一项，使两个数组各含六个元素，再加 `--followup`。只给两条续发缺少原目标依据，检查会拒绝。

```powershell
$Test = Read-Host '本机私有测试 JSON 文件路径'
python -B ./check_receipts.py --project "$Project" --test "$Test"
```

默认检查四项，追加模式检查六项。以程序退出码 0 且全部通过为准。核对唯一请求、方向、项目、同 ID、独立目标、来源、短码、摘要、反向持久化标志和同方向的原生完成顺序。正向读取最近 50 条原生消息，反向检查对应 Codex rollout。超出窗口、记录已轮换或存储格式不支持时无法核验，不应重投。输出仅含短码、编号前缀和原生完成时间。finishedAt 可能只对应首次接收，不能当作最终完成时间。

## 回归测试

运行 `python -B ./tests/run.py`。使用锁文件和临时目录，真实注册写入以模拟调用覆盖。自动化测试不发桌面消息，不替代两端实收。
