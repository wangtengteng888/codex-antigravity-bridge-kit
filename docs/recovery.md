# 恢复 Codex 的两项桌面桥接注册

本指南适用于含 `recovery.py` 和 `repair_codex.py` 的 Windows RC5 候选包。已发布的 RC3 不含这两个文件。请在校验过文件清单的解压目录中打开 PowerShell。命令可独立运行，即使 Codex 已经找不到互调 MCP，也能检查磁盘登记。工具不会监控后台或定时写配置。

## 在切换前登记一次

只在两个桌面客户端已正常互调、项目已有授权且确认使用当前账户时执行。保留这份工具包。

```powershell
$Project = Read-Host '当前已授权项目的绝对路径'
python -B ./setup.py diagnose --project "$Project"
if ($LASTEXITCODE) { throw 'Resolve the reported issue first' }
python -B ./setup.py remember --project "$Project"
```

`remember` 在当前 Windows 用户的 `%LOCALAPPDATA%\bridge-kit-recovery-v1` 建立本机记录。记录包含启动命令、路径、必要环境映射和校验值。程序通过上游身份模块核对登录状态。记录不含原始账号、令牌、API 配置、会话或工具免批规则。请勿同步该目录。

客户端升级导致路径或文件摘要变化时，先核对原账号、两个服务的命令和实际可用性。在两个入口仍健康时，显式执行 `python -B ./setup.py refresh --project "$Project"` 更新本机记录，保留上次记录。账号不匹配时拒绝刷新。

### Windows 备份路径重定向

在 Codex 桌面运行命令时，即使使用常规安装的 Python，Windows 也可能把本地应用数据放入 Codex 的应用缓存。Microsoft Store 版 Python 也可能遇到路径重定向。先看命令输出，再决定去哪里查找文件。

| RC5 输出 | 用途 |
|---|---|
| `Backup:` | 本次备份的原始路径。撤销注册或 Relay 修复时用 `--backup`，恢复[浏览器策略](../LOCAL.md#处理-browser_policy_missing)时用 `--restore`。回退 `setup.py` 更新的核心模块时，使用本次备份下的 `modules` 子目录。 |
| `Recovery directory:` | 保存当前用户恢复记录的目录。它与单次操作的备份分开存放。 |
| `Physical location (for inspection only):` | 解析出的实际位置与原路径不同时才显示。可在资源管理器中打开，核对文件是否存在。 |

撤销时使用原来的 Windows 用户、启动环境和 Python 安装，保留命令中的原始路径。若提示 `Physical location unavailable`，先在原环境中确认文件位置。不要移动备份或把私人目录贴到公开问题中。

在[电脑 A 的验收](../README.md#验证范围)中，两个历史备份目录、恢复记录目录和本轮私有测试目录都发生了重定向。每个目录各抽查一个文件，原路径和实际路径都指向同一文件。本次未在真实配置上执行撤销。

### 加密目录中的恢复记录

部分 Windows 加密目录拒绝同目录改名，可能报 `WinError 17`。在这些目录中，`refresh` 保留 `registration.json`，按顺序独占创建 `registration-00000001.json` 等新记录。内容未变时不增加文件。每次读取都会检查编号、前一份文件的摘要和本份记录的校验值。中间缺号、内容不完整或校验失败时停止恢复，请保留整个目录排查。旧版工具只能读取第一份记录，请使用更新后的完整包。

该机制只用于本机恢复记录。`config.toml` 仍要求原子替换，替换失败时保留原配置。

## 切换后先诊断

```powershell
python -B ./setup.py diagnose --project "$Project"
```

| 结果 | 处理 |
|---|---|
| `REGISTERED_ON_DISK` | 注册仍在。若会话缺少工具，先查运行状态和当前会话加载情况。 |
| `CODEX_PAIR_MISSING` | 已匹配切换前的登记。确认没有主动移除服务，再执行恢复计划。 |
| `RELAY_RUNTIME_MISSING` | 核对当前桌面提供的运行时，再按下文修复启动命令。 |
| `REGISTRATION_CHANGED` | 对照实际配置和备份。确认是预期变更且原生服务就绪后再刷新记录。 |
| `CODEX_PAIR_AND_RUNTIME_MISSING` | 两项注册和旧运行时同时缺失，停止自动恢复，先核对当前账号的配置。 |
| `PARTIAL_OR_DISABLED`、`REPAIR_BLOCKED` | 保留现状。检查主动禁用、卸载或局部自定义。 |
| `NO_VERIFIED_BASELINE`、`ACCOUNT_UNVERIFIED`、`IDENTITY_OR_INSTALLATION_CHANGED` | 无法证明仍是同一登录和安装环境。请核对原账号及其配置。禁止用另一账户的记录恢复。 |
| `CONFIG_CHANGED`、`DESKTOP_OR_POLICY_CHANGED`、`UNDO_CONFLICT` | 保留其他程序的更新。等切换工具停止写入后重新诊断。 |

默认单用户模式支持同一登录下切换模型供应商。仅 API 密钥登录可能无法提供上游所需的身份依据。改换 Windows 用户、Codex 账号、命名配置档、`[profiles.*]` 或自定义 `CODEX_HOME` 时应分别核对安装与授权。当前恢复工具不跨档导入。没有预登记时，单凭缺项无法判断用户是否主动删除。

## 显式恢复或回退

```powershell
python -B ./setup.py plan --repair-codex --project "$Project"
```

确认当前配置可以正常解析，且确实只缺 `antigravity-bridge` 和 `codex-native-relay`。先检查有无在途任务及待审批请求。双方空闲且同意恢复时再执行下列命令。

```powershell
python -B ./setup.py apply --repair-codex --project "$Project"
```

遇到 `VERIFY_IDLE`，先按原请求检查历史 `accepted` 回执，人工确认任务和审批都已结束后，才可在本次写命令追加 `--confirm-idle`。其他未决回执仍阻止写入。不要重发、删除回执或强退客户端。程序不能观察所有外部任务。

恢复先建立私有备份，再把两个基础入口追加到原文件。原有字节、供应商配置和其他 MCP 保持不变。已丢失的工具免批与自定义超时不会自动补回。写入前会复查文件身份、内容和外部条件。第三方程序不共享本工具的锁，请先等它完成切换。

需要撤销时，将路径设为本次操作打印的私有备份目录。该目录有敏感配置，切勿上传。

```powershell
$Backup = Read-Host '本次恢复的备份目录'
python -B ./setup.py undo-repair --backup "$Backup" --project "$Project"
```

撤销仅在当前文件与本次恢复结果完全相符时生效。已发生其他编辑时请审阅差异。主动卸载前可执行 `python -B ./setup.py block-repair --project "$Project"` 留下持久阻止标记。此命令本身不卸载服务，普通恢复和刷新都不会清除标记。

## 桌面升级后 Relay 无法启动

RC5 需要同时包含 `relay_runtime.py` 和新版核心。先在已授权的当前目录运行常规 `plan`、`apply` 更新核心，再执行 `diagnose`。出现 `RELAY_RUNTIME_MISSING` 时，在 Codex 桌面环境执行以下检查。

```powershell
python -B ./setup.py plan --repair-runtime --project "$Project"
if ($LASTEXITCODE) { throw 'Review the runtime or profile first' }
python -B ./setup.py apply --repair-runtime --project "$Project"
```

只在旧版运行时已消失、当前桌面提供的版本目录符合预期且 OpenAI 签名有效时改写 Relay 的 command。自定义启动方式、审批和其他配置保留。历史 accepted 按前文核查。若两项注册与旧运行时同时缺失，先用切换工具恢复当前账号原有的两项注册，再重新预检。不要复制其他账号的配置。

等待服务重载，核对原生 Relay 和反向就绪。成功后用 `refresh` 更新已有恢复记录，首次登记用 `remember`。刷新前要撤销时可执行 `python -B ./setup.py undo-runtime --backup "$Backup" --project "$Project"`，其中 `$Backup` 是这次运行时修复打印的目录。撤销会恢复失效旧路径，后续编辑、账号或环境变化会阻止撤销。

## 项目改名后旧对话无法发送

Windows 桌面有明确本地项目归属时，桥接核对当前回合目录与登记根目录，保留同仓库已登记的工作树。检测到不一致时返回 `PROJECT_PATH_CHANGED`，不发消息。请在两端核对新目录、信任和原有授权，从正确项目发起新回合。不要为旧路径补授权。无法读取项目登记时检查 `PROJECT_BINDING_UNAVAILABLE`。缺少归属记录时沿用原有发送方和项目范围校验，无法据此判断是否改名。第三方附件写入和历史会话迁移不在桥接控制范围内。

## 验收

写盘后优先等待空闲重载。必要时在同一项目新开原生对话检查服务。按[运行状态说明](../README.zh-CN.md#如何判断更新已生效)核对两端状态，再完成两个方向各一次新建和同 ID 续发，用[回执核验工具](../LOCAL.md#只读核验真实短码)核对四项实收。只看到磁盘注册成功时，不能判定桌面通信已恢复。
