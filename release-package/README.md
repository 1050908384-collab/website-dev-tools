# Release Package

准备独立候选，封装经过 project-check 验证的同一份来源和产物。Python 3.10+，仅标准库。版本 1.0.0。

## 准备候选

在项目内先建立并审查 `.delivery/project.json`，详见 `D:/开发tool/project-check/references/project-config.md`。

```powershell
# 使用明确 Git 基线，仅叠加指定文件；文件删除也写入清单
python D:\开发tool\release-package\scripts\package.py prepare --config 项目配置路径 --baseline 完整提交号 --files-list 本次文件清单.txt
# 或明确选择整个配置范围内的工作区快照
python D:\开发tool\release-package\scripts\package.py prepare --config 项目配置路径 --workspace
```

`--file 路径` 可重复指定。清单是 UTF-8，每行一个相对文件名，支持 # 注释。不修改原分支、索引和业务源码。Git 模式的 baseline 由操作者核对，工具不会自行推断某个提交等于线上版本；线上基线还要由 server-deploy 核对。

返回 `candidate.json` 和候选目录。对这个目录运行 project-check 的相关组与构建。缺依赖时按项目现有锁文件安装到候选，或使用明确的既有依赖引用方式。

## 封包

```powershell
python D:\开发tool\release-package\scripts\package.py pack --config 项目配置路径 --candidate candidate.json路径 --report 检查报告路径
```

多个报告重复 `--report`。必须覆盖配置的 required_check_groups。来源、配置或产物变化时停止。生成 `release.tar.gz`、`package.json`，其中包含 manifest、SHA256、Git 基线、目标平台和检查报告引用。Git 基线叠加未提交文件时，该 Git SHA 只代表基线，实际候选以 manifest 文件摘要为准。

运行记录在本工具 runs/；封包不表示已经上传或发布。数据库、环境文件和持久数据由项目自己的部署契约处理。
