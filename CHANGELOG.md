# 版本与修复记录

## v8.0.0 · Windows 正式版

这是 V8 首个正式版，基于 `@minhspark/codex-mcp-bridge` 3.2.5。工具包版本和 npm 基础组件版本分别管理。

### 从候选版升级

从 [GitHub Release](https://github.com/wangtengteng888/codex-antigravity-bridge-kit/releases/tag/v8.0.0) 下载 `codex-antigravity-bridge-kit-v8.0.0-windows.zip`，校验附件和包内清单。保留已有授权与备份，按[部署提示词](docs/second-pc.md)运行正式版工具。RC4、RC5 与正式版的默认通信模块相同。若已注册且预检显示 `changed=[]`，跳过核心写入，继续诊断与桌面验收。

### V8 解决的问题

| 使用场景 | 处理方式 | 首次纳入的提交 |
|---|---|---|
| 接收端已回复，发送端仍显示等待，或新任务暂未列出 | 查询原请求和已落盘的回复，避免重复创建任务。仅在证据完整时清理失效项目的内存观察记录 | [`2efa2c0`](https://github.com/wangtengteng888/codex-antigravity-bridge-kit/commit/2efa2c098938d1db7cc88a4ee7e5e7c7373ec448) |
| 多台 Windows 电脑的安装步骤容易遗漏 | 增加引导安装、图解、增量预检和第二台电脑的验收提示词 | [`04ed4de`](https://github.com/wangtengteng888/codex-antigravity-bridge-kit/commit/04ed4dead0974912de6737de875054a95750a5c3) |
| 桌面项目登记、原生权限或服务启动状态不一致 | 分开检查两端目录、权限字段、桌面进程与重载状态。保留原生审批 | [`c9dea7f`](https://github.com/wangtengteng888/codex-antigravity-bridge-kit/commit/c9dea7f974278b9c94b2c85de7e28a9d77e7aaad) |
| 新版 Codex 的旧 JSON 快照过期，或仅凭 accepted 误判成功 | 优先读取 SQLite 项目登记。核验原生问答、请求、目标 ID、摘要、完成顺序和反向回执持久化 | [`0e67611`](https://github.com/wangtengteng888/codex-antigravity-bridge-kit/commit/0e6761179dd13187a96bdcc1c60f2035e1963c08) |
| 项目改名后旧回合仍指向原目录 | 对有明确本地归属的回合核对登记目录，发现冲突返回 `PROJECT_PATH_CHANGED`，不改投、不扩权 | [`ddecc65`](https://github.com/wangtengteng888/codex-antigravity-bridge-kit/commit/ddecc6515ce17a297519bb307a21dd3097175e41) |
| 切换供应商后丢失两项注册，或桌面升级后 Relay 找不到旧运行时 | 在同账号且基线匹配时恢复缺失注册。支持核验签名后单独修复 Relay 命令。加密目录中的恢复记录按版本保留 | [`ddecc65`](https://github.com/wangtengteng888/codex-antigravity-bridge-kit/commit/ddecc6515ce17a297519bb307a21dd3097175e41) |
| 找不到 Windows 重定向的备份，隔离测试留下字面量 `%SystemDrive%` 目录 | 区分撤销所用原路径与文件检查位置。隔离环境保留系统盘变量，缺失时从 `SystemRoot` 推导 | [`dec594f`](https://github.com/wangtengteng888/codex-antigravity-bridge-kit/commit/dec594f7425b4c61b110bd278ccf954c85d69ac4) |

### 正式版相对 RC5 的变化

- [`114b1db`](https://github.com/wangtengteng888/codex-antigravity-bridge-kit/commit/114b1db4ad23787fe9c8ccc9468e116c2fd3f7f0) 汇总两台电脑的[实测范围](README.md#验证范围)，补充常规 Python 在 Codex 环境下的路径重定向说明。
- [正式版提交记录](https://github.com/wangtengteng888/codex-antigravity-bridge-kit/compare/v8.0.0-rc.5...v8.0.0) 包含版本、下载链接、部署提示词、本文和校验清单的更新。程序、测试和依赖锁与 RC5 一致。

### 适用范围

四项真实桌面记录分别来自电脑 A 的 RC5 和电脑 B 的 RC4。正式版 ZIP 在隔离环境中验证，首次注册写入采用模拟。工具不会迁移历史会话、修改第三方附件写入行为或跨账号恢复配置。发生路径、身份或审批冲突时，按[恢复指南](docs/recovery.md)核对原因。
