# 配置契约入口

三个工具读取项目内同一份 `.delivery/project.json`，格式和字段的唯一维护说明位于：

[project-check 配置说明](../../project-check/references/project-config.md)

本工具核心要求：明确 package.include、exclude、artifacts、非空 required_check_groups，以及 format/target。候选生成后配置变化要重新验证。运行时无须安装 project-check Python 模块；两者通过 JSON 证据文件交接。若单独复制本工具到其他机器，同时复制该配置说明，或按 CLI 校验信息接入。
