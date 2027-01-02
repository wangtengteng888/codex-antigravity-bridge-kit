# 第二台 Windows 电脑部署与验收

> **RC5** 包含[双端预检与回执核验](../LOCAL.md)。请同时阅读[恢复指南](recovery.md)。

在两端已登记、指向同一目录的普通本地项目中打开 Codex Desktop。选择一个可以创建测试对话的项目，避开用户主目录、磁盘根目录和工作区集合。先登录两个桌面客户端。请把下面整个文本框交给这台电脑上的 Codex。授权只适用于该项目和本次部署。已有策略不包含该项目时，先选一个已授权项目。

```text
请在当前 Windows 项目部署并验收 Codex ↔ Antigravity Bridge Kit v8.0.0-rc.5。你负责执行，Antigravity Desktop 负责原生反向验收和独立复核。按以下范围自主完成，已有授权不重复询问。

1. 仅从 https://github.com/wangtengteng888/codex-antigravity-bridge-kit/releases/tag/v8.0.0-rc.5 获取附件 codex-antigravity-bridge-kit-v8.0.0-rc.5-windows.zip。对照发布正文和可用的 GitHub 资产摘要验证 SHA-256，有冲突就停止。解压到不参与同步的独立新目录，按 README.zh-CN.md 校验 SHA256SUMS，确认无额外可执行文件。先读 README.zh-CN.md、LOCAL.md 和 docs/recovery.md。保留 RC5 工具目录，后续检查和恢复均从该目录执行。不要用其他包、旧备份或单独补丁部署。
2. 先记录当前项目绝对路径。只读检查两端桌面登录、项目唯一匹配及原生信任，排除 Sidecar 内部项目、同名目录、链接和嵌套 Git 子目录。首次 Git 授权要求只有一个工作树。检查 Python 3.12、Node 24、npm、Git、Codex CLI、已有安装、两端实际注册、策略路径、授权/拒绝/撤销、活动请求与待审批。逐个静态核对已有授权项目。只对当前项目做实际通信。不得导出凭据、会话库、完整配置或其他项目内容。
3. 从解压根目录执行 python -B ./setup.py plan --project "<当前项目绝对路径>"。允许在缺少组件时用锁文件在临时目录执行 npm ci --ignore-scripts 预检。若出现 CLI_VERSION_DIFFERENCE，以预检实际选择的原生 CLI 为准。SQLite 设置异常时停止，不回退到过期 JSON。确认计划符合授权且服务空闲后允许按用户级安装或增量更新，先备份再写入。已注册用 python -B ./setup.py apply --project "<当前项目绝对路径>"。RC5 沿用 RC4 的默认核心。已注册且 changed=[] 时跳过写入，继续用 RC5 工具诊断与验收。两端全未注册时可追加 --register，允许注册原生桥接、启用 Relay 桌面任务和建立其专用执行线程。仅在真正首次安装、确认无既有策略与拒绝/撤销记录时才可同时加 --allow-project，仅授权当前项目。已有策略必须复用，不增加范围。保留已有规则、工具审批、沙箱和浏览器策略，不开全权限或全盘授权，不编辑会话库。
4. RC5 专项检查。若有项目改名或移动，核对当前回合目录与两端项目登记。有 PROJECT_PATH_CHANGED 时保留原对话，从已授权的新目录继续，不为旧路径补授权。用 python -B ./tests/run.py 在隔离环境检查项目改名、工作树、注册恢复、运行时回退和加密目录。不要为复现故障而切换真实账号、删除注册、移动项目或更改加密。运行前后比对清单，确认 41 个文件摘要相符，工具目录没有额外文件或名为 %SystemDrive% 的缓存目录。无论 Python 来自何处，若 Windows 重定向目录，保留原始命令路径及启动环境，仅用实际位置核对文件。分别记录备份与恢复目录，标明每项结果来自隔离模拟还是实机验收。
5. 更新核心后执行 python -B ./setup.py diagnose --project "<当前项目绝对路径>"。如仅为 RELAY_RUNTIME_MISSING，且原有两项注册都在，允许按 docs/recovery.md 先 plan --repair-runtime、再 apply --repair-runtime，仅改缺失的受管 Relay 命令。仅在两项 Codex 注册因切换工具意外丢失、已有同账号匹配基线且确认没有主动禁用或移除时，允许先 plan --repair-codex 再 apply --repair-codex。两种修复都须指定 --project，先备份再写入。遇到部分注册、账号不匹配、两项注册和旧运行时同时缺失、未知入口、待审批或活动请求时，保留现场并说明原因。不要盲用 --confirm-idle。
6. 按 README.zh-CN.md 运行 install.py check 和 runtime.mjs，核验文件、桌面进程、实际加载版本、项目身份和两端共用策略。核对 antigravity_bridge_status、native_relay_status，优先等待空闲热重载。不强退、不打断任务、不抢前台、不模拟输入、不用剪贴板。若注册中断，保留本次备份，对照 before.json 和 README.zh-CN.md 的恢复说明查明已写入项，不要覆盖已有配置。若新注册未在当前会话加载，保留进度，只说明待加载项及最小恢复动作。
7. 双端使用原生桌面 MCP。生成四个不同的随机短码，每项只要求目标回复对应短码。Codex 新建专用反重力对话，核实标题、项目、ID 和空闲状态后向同一 ID 续发。再用该对话下达独立复核指令，让反重力调用 agent_bridge_status(checkReadiness=true)，确认 sender.status=verified、readiness.codex.available 和 canCreate 均为 true，再核对目标清单，新建独立 Codex 桌面对话，核实该目标空闲后向同一 ID 续发。严禁回投正在等待的发起线程。控制指令的回复不计反向实收。
8. 每项保存独立 requestId。accepted、列表暂缺或回执延迟时只查原请求，结果不明不重投。逐条核对原生问答和落盘回执，须 reply_received、completed=true、实收文本等于对应短码，正向来源 native-transcript，反向 codex_desktop_rollout。不得用 CLI、计划短码或历史记录替代实收。按 LOCAL.md 用 check_receipts.py 复核四项原生完成记录。测试清单仅存本机私有目录。默认只测四项，只有另行追加两次续发时才用原四项加两条新记录执行 --followup。保留原生测试对话供复查。
9. 若 sender 未验证，分别检查项目与全局 browserJsExecutionPolicy 的存在性、值、实际分支及版本。核对工具 Allow/Ask/Deny，区分发送方校验和工具审批。不要自行补权限。故障时先完成独立检查，能联系反重力则共同核对，集中一次说明阻塞点、所需最小决定、影响和回退方法。遇到未决请求保留原编号供续查，不无限等待。
10. 仅在四项通过且账号及配置变更均已核实后，允许为当前用户首次执行 setup.py remember，或对同账号预期变更执行 setup.py refresh，均指定 --project。已有匹配记录则跳过。再用 diagnose 复核。恢复记录和私有备份只留在本机。
11. 输出脱敏报告，列出系统与两端版本、附件摘要、安装前后差异、授权项目数量、运行版本、双方结论、四项各自的实收短码/来源/回执/同 ID 证据、人工审批次数（未知写未核实）、备份位置和遗留问题。分开写磁盘安装、桌面已加载与真实通信。不要上传配置、日志或测试记录。
```

## 如何回报结果

直接把脱敏报告发回原协作对话。若 4 项未全通过，请附第一处失败的阶段和错误码。若中途需要新开原生会话，在同项目中接续已有结果，先查原请求。不要从头再发四条。
