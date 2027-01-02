# Codex ↔ Antigravity Bridge Kit

> **RC5** 增加了 [Windows 备份路径提示](docs/recovery.md#windows-备份路径重定向)，修复隔离测试在工作目录留下缓存的问题。保留[双端预检和原生回执核验](LOCAL.md)。

**让 Codex 和反重力在同一个 Windows 项目里互相开对话、追问和核对回复。**

[下载 Windows 候选版](https://github.com/wangtengteng888/codex-antigravity-bridge-kit/releases/tag/v8.0.0-rc.5) · [复制部署提示词](docs/second-pc.md) · [安装、检查与回退](README.zh-CN.md) · [English](README.en.md)

比如，让 Codex 修复一个问题，再请 Antigravity 独立审查修改。你可以在原对话里继续追问“这个边界情况有测试吗？”。反重力也能在 Codex 桌面新建独立任务，再向同一任务续发。两端都保留原生对话，方便回看谁提出了什么问题、谁实际回复了什么。

![双向桌面通信示意图。上方为 Codex 到反重力，下方为反重力到 Codex，标明对应桥接服务和回复来源。](docs/images/desktop-flow.svg)

## 在另一台电脑试用

1. 在 Windows 上登录 Codex Desktop 和 Antigravity Desktop，在两端打开并信任同一个本地项目。准备 Python 3.12、Node.js 24、npm、Git 和 Codex CLI。
2. 在这个项目的 Codex 桌面对话中粘贴[完整部署与验收提示词](docs/second-pc.md)。首次授权只限该项目。已有安装保留原来的授权、拒绝和撤销记录。
3. 从 RC4 升级时，保留解压后的 RC5 工具目录。两版默认核心相同，已注册且计划为 `changed=[]` 时跳过写入，使用 RC5 的脚本继续诊断和验收。
4. 查看四条实际回复。若只看到 `accepted`，应继续查询原请求。进程仍在运行旧代码时，先等空闲重载。

![部署检查流程。先区分新装和更新，再检查桌面加载，最后核对两个方向各自的新建和同一 ID 续发。](docs/images/deployment.svg)

## 自己运行安装器

下载发布页的 **Windows ZIP 附件**，核对发布页 SHA-256，再按[文件校验步骤](README.zh-CN.md#校验安装与回退)检查解压内容。在解压根目录打开 PowerShell，输入实际项目目录。

```powershell
$Project = Read-Host 'Project absolute path'
python -B ./setup.py plan --project $Project
if ($LASTEXITCODE) { throw 'Review the reported issue before applying' }
```

确认没有在途任务和待审批请求后，按预检结果选择一行执行。命令只适用于默认用户目录和已核对的项目。

| 本机状态 | 执行命令 |
|---|---|
| 已注册，项目已获授权 | `python -B ./setup.py apply --project $Project` |
| 尚未注册，已有策略授权当前项目 | `python -B ./setup.py apply --project $Project --register` |
| 首次安装，确认无既有策略并同意仅授权本项目 | `python -B ./setup.py apply --project $Project --register --allow-project` |

缺少基础组件时，预检和安装都会用锁文件下载上游 3.2.5 到临时目录，禁用 npm 安装脚本。预检不会注册服务或写入授权。首次授权请选择独立目录或只有一个工作树的 Git 仓库根目录。注册会启用 Relay 桌面任务，可能创建专用执行线程。已有安装只更新识别出的核心文件。脚本不定时联网更新，不自动更改浏览器脚本策略或工具审批。遇到自定义路径、部分注册或拒绝记录时先查明原因。

完成后按[运行检查](README.zh-CN.md#如何判断更新已生效)核对进程与原生回复。[备份与恢复](README.zh-CN.md#注册备份与恢复)说明了模块回退和首次注册恢复的区别。

## 验证范围

**v8.0.0-rc.5 是 Windows 候选版。** 两台电脑都通过了双向新建和同 ID 续发，分别使用 RC5 和 RC4。两个版本的默认通信模块逐字节相同，备份路径提示和隔离测试环境有变化。

| 环境 | RC5 部署与诊断 | 原生桌面通信 |
|---|---|---|
| 电脑 A · Windows 11，常规 Python 3.12.10，Node.js 24.19.0 | 复用原有核心，4 个授权项目静态通过。核对了签名运行时及已有恢复记录 | RC5 在 1 个项目完成 4 项实收。两端同 ID 续发，人工审批 0 次 |
| 电脑 B · Windows 11，Microsoft Store Python 3.12.10，Node.js 24.16.0 | 既有 RC4 安装通过 RC5 只读预检、核心检查和注册诊断 | RC4 增量升级时有 6 个项目静态通过，1 个项目完成 4 项实收。未记录 RC5 重新投递 |

两台电脑分别通过 61 项 Python 测试、77 项 Node.js 测试、7 组安装回退检查及隔离安装检查。RC5 全新注册写入仅做了隔离模拟。两台电脑的授权数按各自机器统计。

电脑 A 用 [check_receipts.py](LOCAL.md#只读核验真实短码) 核对了四个独立请求、短码、目标、回复摘要和原生完成顺序。正向来源为 `native-transcript`，反向来源为 `codex_desktop_rollout`。两次反向回复都已持久化。验收清单和回执仅保留在本机。

电脑 B 的结果来自 [RC5 发布记录](https://github.com/wangtengteng888/codex-antigravity-bridge-kit/releases/tag/v8.0.0-rc.5)、[修复 PR #2](https://github.com/wangtengteng888/codex-antigravity-bridge-kit/pull/2) 和[该版验收摘要](https://github.com/wangtengteng888/codex-antigravity-bridge-kit/blob/v8.0.0-rc.5/README.md#验证范围)。本次未读取电脑 B 的原始回执。

历史验收中，第二台实体机曾用 RC2 完成首次安装并提供[现场修复记录](docs/windows-second-pc-fixes.md)。RC3 在已有安装上核对了 3 个授权项目，在其中 1 个完成 4 项双向桌面验收，并各追加 1 条同目标续发。RC3 的全新注册写入仅做了隔离模拟。

基于 [@minhspark/codex-mcp-bridge 3.2.5](https://github.com/buidangminh23/codex-mcp-bridge/tree/908740a05ba5bd68eb60591811836989a3cfbd95) 独立维护，与 OpenAI、Google 和上游项目均无官方隶属关系。见 [MIT 许可证](LICENSE) 和 [修改说明](NOTICE)。反馈问题时请隐去凭据、私人路径、完整会话 ID 和配置。
