# 拼豆控制台常用提示词

适用于在 Codex 本机打开拼豆控制台项目后的新聊天。以下为可复制文本；其中的本次任务与验收标准按实际要求填写。

## 完整开场提示词

```text
这是我的拼豆控制台项目，请先理解现有实现和项目规则，再处理本次任务。

项目位置：
- 控制台 pindodata：D:\我的项目\W_projection_collections\拼豆
- Flutter APP：D:\我的项目\W_projection_collections\拼豆APP\mobile-app
- 开发 Web／业务后端 pixel-processor：D:\我的项目\W_projection_collections\拼豆开发台\pixel-processor

三个项目使用同一个云端数据库，控制台与 APP／业务后端使用不同 schema。修改前按实际配置和模型核对表的归属；跨项目改动先读取对应仓库的 AGENTS.md 和相关说明，保护共享数据库及既有功能。

当前生产服务器：sue@8.166.135.232，使用本机已有 SSH 配置和 ssh-agent 中已加载的密钥。
控制台地址：https://healingpix.cn.heiling.tech/pindodata/
开发 Web 地址：https://healingpix.cn.heiling.tech/pindo/
47.86.227.89 是旧服务器，日常发布按当前新机规则执行。

先读取本项目的 AGENTS.md（如存在）、相关 README 和 docs 中与本次任务有关的说明。涉及发布时，以 docs/DEPLOY.md 的最新规则为准；文档内标明的历史步骤不作为当前默认流程。

使用本机已安装的通用技能，按任务选择：
- $project-check：相关测试、构建和页面验收。
- $release-package：独立候选、明确发布文件范围、封装已验证产物。
- $server-deploy：本次任务包含部署或线上检查时使用。
工具总入口：D:\开发tool\README.md。

如果缺少 .delivery/project.json，先从已有代码、命令和部署文档建立并核实需要的配置；不要猜测服务器权限、数据库版本或发布参数。只询问无法从项目与现有配置中确定的必要信息。

按本次改动选择检查，保护工作区中其他未完成的改动。发布时确保候选、验证报告和实际部署产物一致。页面验收遵守全局 ego-browser 规则，直接使用官方 nodejs 接口。

本次任务：
【填写要分析、修复或新增的内容，并写明是否需要部署／上传 GitHub。】

完成标准：
【填写预期行为、效果或需要通过的场景；没有特别要求时可省略此项。】
```

## 日常简短版

```text
在当前拼豆控制台项目中完成以下任务，先读取项目规则和相关说明，按全局规则选择 project-check、release-package、server-deploy。缺少交付配置时先根据现有实现补齐并核实。涉及发布时遵循 docs/DEPLOY.md 最新的新机 SSH 流程。

本次任务：……
完成标准：……
本次交付：仅分析／修改并验证／准备发布包／部署上线／另需上传 GitHub（按需要写明）。
```

## 放在哪里

- 全局规则：`C:/Users/Suhang/.codex/AGENTS.md`，三个工具的路由已经配置。
- 全局技能入口：`C:/Users/Suhang/.agents/skills/`，链接到 `D:/开发tool` 的三个正本。
- 项目固定背景与约定：适合写入控制台根目录 `AGENTS.md`；本次只提供提示词，没有新建该项目文件。
- 项目执行参数：首次接入时审查并建立 `.delivery/project.json`；它由技能读取，本身不自动成为 Codex 指令。
- 本次需求和验收标准：写在聊天里。

原项目专用 skill／AGENTS.md 的具体规则继续生效。通用工具负责执行与记录，不替代 Flutter 发版、业务后端或控制台已有发布契约。
