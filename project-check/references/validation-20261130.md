# 工具第一版验收记录

日期：2026-11-30（Asia/Shanghai）。版本：1.0.0。此次任务是建立工具和接入技能，未对业务生产服务器执行发布。

工具自动化行为测试共24项通过：跨工具16项、Linux发布6项、真实OpenSSH回环1项、实际new-host发布器离线兼容1项；另完成真实ego浏览器与实际项目命令验证。

## 已验证

- Windows Python 3.12、Node 22、系统 OpenSSH 9.5；Python 核心运行仅使用标准库。
- 跨工具行为测试：临时项目真实执行命令、Git 基线与指定叠加、独立构建、封包、摘要检查、失败即停止、来源/产物变化拒绝、目录链接拒绝、敏感文件排除、已有配置不覆盖、配置类型错误、契约副本一致性。
- WSL Ubuntu 的 Linux 发布行为：实际 fcntl、软链接、tar.gz 和本机 HTTP，覆盖预检不切换、发布、公开 JS 摘要、基线改变拒绝、健康/入口失败回退；已有 helper 的基线检查确实位于其锁内。
- 实际 Windows ssh.exe → 临时回环 SSH 服务 → WSL Linux，完成上传、preflight、deploy、verify；使用独立测试密钥和 known_hosts，没有修改用户 SSH 配置。Paramiko 仅作可选测试服务，不是工具运行依赖。
- 现有拼豆 `deploy/new-host-release.py` 的真实 inspect_archive 接口离线接受本工具生成的完整候选包；没有调用它的生产 preflight/deploy。证据：`D:/开发tool/release-package/runs/20261130-051752-package-uwkczinw/package.json`。
- 真实官方 ego-browser nodejs：本地临时页面、按钮动作、观察结果、无横向溢出、实际 CSS 视口 1440×1000 与390×844；同一任务空间恢复、独立收尾已执行。发现 OS/页面缩放会改变有效视口，已改为以页面实际尺寸校准并记录。
- 三个 SKILL.md 均通过 skill-creator 的 quick_validate（Python -X utf8）。技能发现入口为用户 `.agents/skills` 下 Junction，源码仍在 D:/开发tool。全局规则有原文备份，重复安装验证不重复追加。
- 标准 pytest、Node TAP、unittest 的摘要可记录通过/失败/跳过；真实 unittest 全跳过用例被标记 skipped，不能当作通过证据。其他格式保留日志、不会猜测数量。

## 实际项目配置调用

| 项目 | 执行范围 | 结果 | 报告 |
| --- | --- | --- | --- |
| 拼豆控制台 | 原有 tag-names Node 测试 | 1通过 | `../runs/20261130-050817-checks-6cd2jf4j/report.json` |
| 储能快充桩 | 原有 npm build，包括 vue-tsc 与 Vite；产物输出到工具 runs | 构建通过 | `../runs/20261130-051058-checks-kbpvckep/report.json` |
| 工单 Agent CLI/MCP | 原有 npm test | 14通过、1失败；如实返回 failed | `../runs/20261130-050818-checks-immua_g9/report.json` |
| Flutter 客户端 | 根据仓库已有约定提供配置样例 | 本次未跑 Flutter/签名构建 | `../examples/flutter-client.json` |

工单工具失败为 `test/config.test.js:175` 的测试断言对 undefined 调用 trim；本次没有修改该项目代码，也没有把这次失败写成全量通过。原框架日志保留完整数量。此问题属于该业务工具后续维护范围，不扩大本次交付工具任务。

报告相对路径基于本文件所在 references/。runs 属本机未入库执行记录。示例配置代表已检查命令结构，不代表所有组都已运行、整个项目已完成测试或已允许生产发布。

## 范围限制

- 内置服务器适配器为 Linux static 与兼容现有 new-host helper 的接口。未连接真实生产 helper 执行发布；其接口用隔离 helper 验证，生产具体权限、运行环境和数据库还需按项目契约预检。
- 可选数据库 head 生成固定只读 SELECT，但本次未连接实际 PostgreSQL 验证该项；未配置就不会宣称已核对数据库。没有自动迁移。
- Compose、任意 systemd 服务、远端 Windows、Flutter 真机/签名/商店发布未实现内置适配器。
- DOM/错误/尺寸检查不代表截图审美、Canvas 内容或完整业务验收；实际移动端触摸和 user agent 未模拟。
- 新 skill 自动选择由 Codex 宿主控制；本次验证了文件结构、安装和全局指令，不能在现有会话内强制重载或保证每个自然语言请求百分之百自动触发。可在新聊天显式用 `$project-check` 等调用。

## 复验入口

```powershell
python -X utf8 -m unittest discover -s D:/开发tool/project-check/tests -v
wsl -d Ubuntu_New -- python3 -m unittest discover -s /mnt/d/开发tool/server-deploy/tests -p test_linux_remote.py -v
$env:DELIVERY_TEST_WSL='1'
python -X utf8 -m unittest discover -s D:/开发tool/server-deploy/tests -p test_openssh_loopback.py -v
$env:DELIVERY_TEST_RELEASE_HELPER='实际项目/deploy/new-host-release.py'
python -X utf8 -m unittest discover -s D:/开发tool/release-package/tests -v
```

OpenSSH 回环复验需本机已有 Paramiko 和名为 Ubuntu_New 的 WSL；没有时该项跳过并明确说明，不安装额外服务或借用生产服务器替代。
