# 网站开发工具

更新时间：2026-11-30。工具源码、Skill 正本、脚本和执行记录集中保存在这里；每个工具独占一个文件夹。

GitHub 仓库地址名：`website-dev-tools`。本仓保存工具源码、技能、模板和说明；本机 runs、日志、发布包、依赖、凭据和构建目录由忽略规则排除。

## 工具与入口

| 目录 | 负责什么 | 怎么调用 | 当前状态 |
| --- | --- | --- | --- |
| [project-check](project-check/README.md) | 项目测试、构建、ego 页面验收；生成项目配置草案 | `$project-check`；`python project-check/scripts/check.py --help` | v1.0.0，Windows 命令执行和真实 ego 本地页面已验证 |
| [release-package](release-package/README.md) | 独立发布候选、文件差异、检查证据核对、tar.gz 与 SHA256 | `$release-package`；`python release-package/scripts/package.py --help` | v1.0.0，Git 基线叠加和来源/产物变化拒绝已验证 |
| [server-deploy](server-deploy/README.md) | OpenSSH 上传、预检、发布、健康/静态资源/可选数据库 head 核对 | `$server-deploy`；`python server-deploy/scripts/deploy.py --help` | v1.0.0，静态发布 Linux 测试及 Windows OpenSSH 回环全链路已验证；生产未试发 |
| [vibe-ssh-windows](vibe-ssh-windows/README.windows.md) | GitHub Vibe-SSH 的 Windows 适配工程与学习参考 | 阅读项目说明 | Windows 适配仍未实现；本次只借鉴批量计划、状态、日志等设计，不是上述工具的运行依赖 |

## 以后开发项目怎样使用

在 Codex 打开项目目录，告诉 AI 本次目标与完成标准。一般无需重新提供技术栈、测试命令和已有部署文档；AI 应先从项目读取。首次接入可说：

> 使用我的开发工具接入这个项目，先读取现有说明，建立交付配置。本次目标是……，完成标准是……。

三个工具读取项目内同一份 `.delivery/project.json`，格式见 [配置说明](project-check/references/project-config.md)。项目 AGENTS.md 记录该入口与项目约定；Codex 的全局 AGENTS.md 只保留跨项目路由规则，不保存服务器密码和项目细节。

拼豆项目可直接复制 [完整开场提示词／日常简短版](project-check/examples/pindodata-prompt.md)。

常用请求：

- “使用 `$project-check` 验证这次改动，执行相关测试和页面验收。”
- “使用 `$release-package`，从这个明确基线和文件清单准备候选，验证后生成发布包。”
- “使用 `$server-deploy` 检查线上状态。”
- “把这个已验证候选部署到指定测试环境，并完成验收。”

测试、打包、部署分别按用户当前目标执行。安装 skill 不等于对所有项目自动发布；已授权的发布步骤不重复询问。

## 完整交付的衔接

```text
release-package prepare → 独立候选及文件差异
project-check run --source 候选目录 → 测试、构建、来源与产物证据
release-package pack → 固定发布包、manifest、SHA256
server-deploy preflight → 绑定发布包与线上基线的回执
server-deploy deploy → 锁内核对基线、执行项目发布器
server-deploy verify → 当前版本、健康接口、公开资源与可选数据库版本
```

页面验收按项目需要在候选或线上执行，沿用官方 ego-browser skill 的任务空间、登录、用户控制、批处理和清理规则。DOM 检查不替代视觉验收；窄屏 CSS 检查不等同真机。

## 目录与维护

```text
D:/开发tool/
├── README.md                 总索引
├── project-check/            检查工具与 Skill；公共配置说明、实际项目配置例子
├── release-package/          候选与打包工具及 Skill
├── server-deploy/            服务器发布工具及 Skill；发布适配器说明
└── vibe-ssh-windows/          保留独立 SSH 工程与学习材料
```

各工具的 scripts/ 是代码，references/ 是按需说明，tests/ 是行为验证，runs/ 是日志、候选和报告。根目录不设共用 scripts 或工具链。三个工具独立携带同一版本 contracts.py，通过带 schema_version 的 JSON 文件交接；更新契约必须同步三份并运行跨工具测试。

本机示例在 [project-check/examples](project-check/examples/)，覆盖 Vue/Python、TypeScript/Vue、Node CLI/MCP、Flutter。示例未配置真实服务器；复制到项目 `.delivery/project.json` 时将 project_root 改为 `..` 并按项目指令审查。不要把配置例子的状态理解为全项目验收通过。

## 安装、更新与卸载

每个工具运行自己的 install.ps1，在 `%USERPROFILE%/.agents/skills/工具名` 创建 Junction，指向本目录中的正本，无需复制维护多份 Skill。第一次为 project-check 传 `-UpdateGlobalGuidance`，会追加/更新带标记的全局规则并备份原 AGENTS.md，保留已有浏览器偏好。

```powershell
& D:/开发tool/project-check/install.ps1 -UpdateGlobalGuidance
& D:/开发tool/release-package/install.ps1
& D:/开发tool/server-deploy/install.ps1
```

日常更新正本即可。若当前 Codex 会话未显示新 Skill，开启新聊天或重新启动 Codex，再确认技能列表能看到三个名称。发现和自动匹配是宿主行为，本次不能强制刷新已有会话的技能清单。

卸载某个工具的发现入口：运行它的 install.ps1 -Uninstall，只移除已核对目标的 Junction，保留工具文件。需要撤销全局规则时，仅删除 AGENTS.md 中 delivery-tools:begin/end 标记之间的块；原文件备份记录在 project-check/runs/setup-*/。不要覆盖后续其他个人规则。

## 实现与验证边界

当前 server-deploy 支持 Linux 静态版本与兼容现有 new-host helper 的项目；Compose、任意 systemd 服务、数据库迁移和客户端签名分发需要各自适配，未标成可用。OpenSSH 断线或无完成回执标记 unknown，先检查实际状态，不能盲目重试修改步骤。

## Vibe-SSH 来源与嵌套仓库

`vibe-ssh-windows/` 作为源码快照收录，基于 [IntMainJhy/Vibe-SSH](https://github.com/IntMainJhy/Vibe-SSH) 的 `v0.2.0-beta.1`，源码提交 `5044543d307c0d49ec22090140850c39df1e1f43`。原作者署名、该版本 MIT 许可证、第三方声明和本地 Windows 规划文件完整保留，详见 [来源记录](vibe-ssh-windows/docs/windows/baseline.json)。Windows 适配未实现。

本机该目录原有的 `.git` 和 upstream 配置仍保留，但不上传；本仓使用普通文件快照而非 submodule，克隆后可直接得到源码。更新快照时须从嵌套仓库明确导出源码及需保留的本地改动，在不含 `.git` 的临时目录中暂存文件，再将该目录作为本仓 work-tree 暂存 `vibe-ssh-windows/`；不要直接将嵌套目录暂存为 gitlink。未来引入新版本时重新核对来源和许可证。

验证记录见 [验收记录](project-check/references/validation-20261130.md)。本次未连接生产服务器、未替任何业务项目发布，也未修改其现有业务代码。
