# Vibe-SSH Windows 个人版实施计划

记录日期：2026-11-30。

目标：基于 IntMainJhy 已发布的 Vibe-SSH MIT 版本，适配 Windows 桌面端，用于管理自己的 Linux 服务器、上传网站、执行部署、查看日志和恢复旧发布版本，并允许外部 AI 通过配套 CLI 与 Skill 使用。

当前状态：源码和计划已准备；Windows 平台实现尚未修改，未编译出 Windows 应用，也未连接或修改真实服务器。

目录安排已按用户要求调整：`D:\开发tool` 为多个工具的父目录，根 `README.md` 是总索引；本 SSH 项目的源码、专用工具链、脚本和发布包均收纳到 `vibe-ssh-windows` 内。项目入口见 [README.windows.md](../../README.windows.md)，具体网站上线准备见 [部署准备说明](DEPLOYMENT.zh-CN.md)。

## 1. 上游基础与复用范围

| 项目 | 已确认内容 |
| --- | --- |
| 原项目 | https://github.com/IntMainJhy/Vibe-SSH |
| 固定标签 | `v0.2.0-beta.1` |
| 标签对象 | `3c382f312cbd2de7e616c86c100cc62db6009d13` |
| 实际源码提交 | `5044543d307c0d49ec22090140850c39df1e1f43` |
| 检出版本许可 | MIT，保留作者和许可声明 |
| 本地目录 | `D:\开发tool\vibe-ssh-windows` |
| 开发分支 | `windows-port` |
| 上游远端名 | `upstream` |

这是带注释的标签，因此标签对象与源码提交的 ID 不同。以本地 LICENSE、标签及实际提交共同记录来源。

作者当前主分支已采用不同许可，明确不授予修改或衍生权。后续继续基于这里固定的 MIT 版本开发；引入其他版本前逐项核对授权，不能直接将当前 main 合入当作 MIT 更新。

复用上游已有的 Rust SSH/SFTP 内核、协议、任务与控制权逻辑、React 工作台、CLI、部署 Skill，以及相关测试。Windows 适配中为操作系统差异建立边界，保持上游领域逻辑。

沿用桌面路线：Windows 上运行本地客户端，通过 SSH 连接服务器。原仓库的浏览器开发预览使用示例数据；打开预览页面不等于已经具有真实 SSH 能力。

## 2. 本机环境检查

| 项目 | 本机结果 | 后续处理 |
| --- | --- | --- |
| Rust | `rustc 1.99.1`、`cargo 1.99.1`，满足上游 Rust 1.89 最低版本 | 在首次构建中核对目标与链接情况 |
| Node.js | 22.18.0，上游构建说明要求 24 | 优先准备项目专用 Node 24，不先替换全局环境 |
| npm | 10.9.3 | 配合选定 Node 版本验证锁文件安装 |
| Git | 2.55.0.windows.2 | 源码已取得并创建本地分支 |
| OpenSSH | Windows 9.5p2 | 可用于对照验证，不替代原项目内核 |
| Visual Studio | 检测到 Community 18 和 C++ 工具组件 | 首次原生构建确认 Windows SDK 是否齐全 |
| WebView2 | 检测到已安装运行时 | 后续原生窗口验收 |
| Docker | 能找到 CLI | 守护进程、Linux 容器可用性尚未检查 |

已运行 `cargo metadata --no-deps --format-version 1 --locked --offline`，成功读取四个工作区包。此结果只验证清单可读取，不代表依赖已下载、代码已编译或应用已运行。

## 3. 已定位的 Windows 适配工作

| 范围 | 上游实现位置 | 需要落实的变化 |
| --- | --- | --- |
| CLI 与应用通信 | `crates/core/src/server.rs` | Unix Socket、Unix 用户检查；抽象传输层，在 Windows 采用仅限本机、限制当前用户访问的命名管道等机制 |
| 用户与数据路径 | `server.rs`、CLI 与桌面 `main.rs` | 将 HOME 等 Unix 假设改为平台目录解析；保留可指定隔离测试目录的能力 |
| 凭据存储 | `apps/desktop/src-tauri/src/credentials.rs`、Cargo 清单 | macOS Keychain 依赖；引入 Windows Credential Manager 或经验证的系统加密存储后端 |
| 本地文件与历史 | `diff.rs`、`folder.rs`、`resume_upload.rs`、`history.rs`、`job_archive.rs` | Unix 权限、元数据、锁和 no-follow 标志；适配 Windows ACL、文件身份、文件锁、重解析点与替换语义 |
| 桌面文件传输 | `downloads.rs`、`uploads.rs`、`folder_transfers.rs` | 移除无条件 Unix 扩展，验证中文、空格、长路径、取消及覆盖行为 |
| 本地上传打包 | `crates/core/src/upload.rs` | 写死 `/usr/bin/tar` 和 macOS 参数；选择并验证 Windows 可用的归档实现，保留流式上传与完成标志 |
| Skill 和命令安装 | `crates/core/src/skill.rs` | Unix 符号链接与 `.local/bin` 假设；提供不要求管理员或开发者模式的 Windows 接入方式，不覆盖已有同名配置 |
| 系统剪贴板 | 桌面 `main.rs` 的 `copy_text` | `/usr/bin/pbcopy`；使用跨平台接口 |
| 桌面与安装包 | `tauri.conf.json`、发布脚本和图标 | macOS app 目标、窗口布局；配置 Windows 图标、独立应用身份和安装/卸载流程 |
| 测试与发布 | `crates/*/tests`、`scripts`、`.github/workflows` | 部分测试依赖 macOS sshd 和 Unix 文件行为；保留领域测试，补 Windows 本地与隔离 Linux 服务验证 |

本机 Windows 路径与远端 Linux 路径必须分开处理。远端 `/srv/...` 等路径和 POSIX 命令仍然属于服务器环境，不能全局替换为 Windows 路径。

## 4. 分阶段实施与验收

### 阶段 0：固定基础（本次完成）

- 取得 MIT 标签源码，记录真实提交和许可。
- 创建 `windows-port` 分支，将原仓库记作 `upstream`。
- 阅读上游工程约定、架构和验收说明，定位平台相关模块。
- 记录本机依赖情况和待解决项。

### 阶段 1：Windows 构建与平台底座

- 使用项目专用 Node 24，安装锁定前端依赖并执行上游前端检查。
- 拆分平台路径、文件系统、凭据和本地通信实现，对 macOS 代码增加正确的目标条件。
- 保持 Rust 协议、核心、CLI 和桌面四层边界。
- 先验证协议和核心，再验证 CLI，最后启动 Tauri 原生窗口。

验收：Windows 目标的格式检查、针对性测试、Clippy 和构建通过；原生窗口能启动；CLI 能读取与本版本一致的指南，并与本地服务交换真实状态。仅浏览器示例预览不能作为该阶段通过的证据。

### 阶段 2：SSH 基本功能与 AI 控制

- 验证人工添加测试主机、指纹核对、密钥/密码认证、终端输入及日志。
- 验证文件上传和读回，覆盖中文与空格路径。
- 验证外部 AI 通过 CLI 打开任务空间、执行命令、读取输出。
- 验证人工接管、归还、旧租约失效以及关闭接入后的状态。

验收：通过回环临时 OpenSSH 或隔离 Linux 容器完成真实连接与文件读回；人工会话与 AI 空间保持隔离；测试使用临时凭据与独立数据目录。

### 阶段 3：一个静态网站的部署闭环

先选择已构建的 `dist` 或类似静态产物，复用上游 static-site Skill：

1. 检查目标测试服务器、Nginx 配置和部署目录。
2. 上传到新的发布目录，保留原版本。
3. 校验配置与文件，再切换当前发布版本。
4. 从客户端访问目标 URL，验证预期正文和资源。
5. 在隔离环境验证失败诊断及切回旧发布版本。
6. 保存每步结果与日志，明确未执行或结果未知的步骤。

验收：首次部署、再次部署、受控失败与恢复均有实际记录。Shell 返回 0 与页面确实可访问分开验证。

### 阶段 4：个人常用项目与 Windows 分发

- 将已验证部署参数整理为个人项目配置或模板，具体字段根据阶段 3 的真实使用确定。
- 为现有 Docker Compose 项目补部署与健康检查；是否实施取决于实际网站类型。
- 生成 Windows 安装包，验证安装、升级、卸载和配置保留。
- 验证打包后的 CLI 与 Skill 能由本机 AI 使用。
- 使用相同任务与环境，对照批处理的 Windows OpenSSH 记录耗时和工具往返，不预设提速倍数。

验收：在安装后的应用中复现部署流程；明确支持的平台、网站类型和已知限制。数据库迁移不能当作普通文件回滚处理。

## 5. 本地目录与配置安排

```text
D:\开发tool\
├── README.md
├── vibe-ssh-windows\
│   ├── AGENTS.md                  # 上游开发约定
│   ├── LICENSE                    # 原始 MIT 声明
│   ├── Cargo.toml / Cargo.lock
│   ├── crates\
│   │   ├── protocol\              # 保留协议边界
│   │   ├── core\                  # SSH、控制权与平台适配
│   │   └── cli\                   # 外部 AI 的操作入口
│   ├── apps\desktop\             # React + Tauri 原生工作台
│   ├── skills\vibe-ssh\           # 保留并随适配更新的使用流程
│   ├── docs\windows\             # 本计划、版本记录、后续验收记录
│   ├── scripts\                   # 后续增加 Windows 检查与打包脚本
│   ├── .toolchains\               # 按需创建，仅此项目的工具链
│   ├── artifacts\windows\         # 按需创建，已验收的 Windows 发布包
│   ├── configs\templates\         # 按需创建，无密钥的配置模板
│   └── work\                      # 按需创建，本项目中间文件
└── （后续工具各自放一个子文件夹）
```

上述辅助目录在需要时创建。`D:\开发tool` 根目录不再规划公共工具链、包目录或混合脚本目录。

运行数据拟使用 `%LOCALAPPDATA%\SuhangTools\VibeSSH\`，具体实现时核对路径和应用身份。系统凭据存储和 AI 宿主 Skill 发现目录属于必要的系统集成；实现时记录入口及清理方式。服务器配置、凭据、任务日志和构建产物不提交 Git。平台适配测试通过指定独立目录隔离，不读取或迁移用户现有 SSH 凭据。

## 6. 下一步与所需信息

接下来首先实施阶段 1。该阶段不需要公网服务器，也不需要提供密码。

进入实际网站部署前，再确认：

- 网站属于静态站点、Node 服务还是 Docker Compose 项目。
- 本地项目位置、构建方式和产物目录。
- 测试服务器系统、域名、已有服务与部署目录。
- 由用户在应用中配置并核对服务器连接信息。

这份计划只记录源码准备与适配安排，不将上游 macOS 验收记录算作本地 Windows 验收。
