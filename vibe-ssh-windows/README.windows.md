# Vibe-SSH Windows 个人版入口

本项目基于 IntMainJhy 的 `v0.2.0-beta.1` MIT 源码进行 Windows 适配规划。原作者、许可、上游 README 和工程结构保留。

当前状态：源码已取得，开发分支为 `windows-port`，Windows 代码适配尚未实现。当前没有可用于 Windows 真实部署的已验证程序；浏览器中的开发示例不是真实 SSH 连接。

## 阅读入口

- [Windows 实施计划](docs/windows/PLAN.zh-CN.md)：平台适配工作、阶段与验收标准。
- [部署网站前要准备什么](docs/windows/DEPLOYMENT.zh-CN.md)：服务器、网站、域名以及首次和日常部署操作。
- [上游版本与许可记录](docs/windows/baseline.json)。
- [上游中文说明](README.zh-CN.md)、[上游开发约定](AGENTS.md)、[MIT 许可](LICENSE)。

## 一个项目文件夹

源码、脚本、文档及后续构建文件都留在本项目内：

```text
vibe-ssh-windows/
├── README.windows.md          # 本地 Windows 项目的入口
├── AGENTS.md                  # 上游工程约定
├── LICENSE
├── Cargo.toml / Cargo.lock
├── crates/                    # Rust 内核、CLI、协议
├── apps/desktop/              # 已有 React + Tauri 工作台
├── skills/vibe-ssh/            # 与程序版本对应的 AI 操作说明
├── scripts/                   # 项目自身的开发和发布脚本
├── docs/windows/              # 适配、使用、部署与验收记录
├── .toolchains/               # 需要时创建：本项目工具链
├── target/                    # 构建时生成：Rust 产物
├── artifacts/windows/         # 发布时创建：Windows 包
├── configs/templates/         # 需要时创建：无密钥的项目配置样例
└── work/                      # 需要时创建：本项目中间文件
```

后五类辅助目录按实际任务创建，不提前放占位文件。运行数据采用系统应用目录、凭据采用系统存储；这种系统集成不改变项目工程文件集中保存的安排。

## Rust 与 AI 的接入安排

Rust 负责 SSH 内核、任务执行、协议和 CLI。AI 通过本地命令行调用工具，读取 JSON 状态与日志。图形界面继续复用上游 React + Tauri 实现。

接口以仓库既有 `hosts`、`space`、`run`、`put`、`job wait`、`batch` 和 `skill` 为基础做 Windows 适配，保留每步结果、失败停止、人工接管及旧租约失效。上述接口属于待适配的上游能力，目前不能作为 Windows 可用命令直接使用。

Skill 发现目录、CLI 入口及安装流程在 Windows 阶段落实。只安装本项目需要的入口，不覆盖现有 ego-browser 或其他工具的配置。

## 已验证与尚未验证

已验证：来源提交和 MIT 许可一致，分支存在，四个 Rust 工作区包的清单可以读取。

尚未验证：Windows 编译、安装、SSH 连接、AI 调用、网站部署、回滚及用户真实服务器。下一步是实施计划中的 Windows 构建与平台底座阶段。
