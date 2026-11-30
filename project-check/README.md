# Project Check

跨项目运行已有测试、构建命令和 ego 浏览器验收。Python 3.10+；不增加 Python 第三方运行依赖。程序版本 1.0.0。

## 开始使用

```powershell
python D:\开发tool\project-check\scripts\check.py init --project D:\项目路径 --id my-project
```

这只生成 `.delivery/project.json` 草案。先读该项目 AGENTS.md、README 和现有脚本，核实检测到的命令，调整 `package.include`，明确必须通过的 `package.required_check_groups`。初始化不会执行项目命令或连接服务器。已有配置不会被覆盖。

```powershell
python D:\开发tool\project-check\scripts\check.py plan --config D:\项目路径\.delivery\project.json --group frontend-build
python D:\开发tool\project-check\scripts\check.py run --config D:\项目路径\.delivery\project.json --group frontend-build
```

多个组重复 `--group`。`--source 候选目录` 用于验证 release-package 准备的候选；命令的 cwd 相对候选，`{project}` 仍指原项目，适合引用已安装的解释器/依赖。各命令使用 argv 数组；需要 shell 时显式配置 PowerShell/Bash 脚本，不把动态参数拼成 shell 文本。

结果在本工具 `runs/每次执行目录/report.json`，步骤输出在同目录日志。错误即停止，未运行的后续步骤不计通过。报告保存来源文件与产物摘要；报告中的 passed 表示所选命令成功且来源未变，不保证项目所有功能已通过。标准 pytest、Node TAP、unittest 最终摘要会记录通过/失败/跳过数量，全部跳过不能用于通过检查。其他格式保留原始输出，不猜测测试数量；混合或自定义报告仍需按框架日志核对。

## 浏览器

先读 ego-browser skill 并执行 `ego-browser skill`。确认当前用户目标的任务空间和控制状态，核对实际页面及场景选择器，再运行：

```powershell
python D:\开发tool\project-check\scripts\check.py browser --config D:\项目路径\.delivery\project.json
# 同一目标的后续轮次传 --space-id 上次返回的编号
```

工具生成 UTF-8 `.mjs` 并直接调用官方 `ego-browser nodejs`。默认为配置页面的文本、错误与横向溢出检查，桌面/窄屏尺寸由配置指定，并核对页面实际 CSS 尺寸。输入方式和 user agent 仍为桌面，不能当作真机或触摸模拟。步骤仅支持 click/fill/wait/expect_text，配置了操作时需要 `--allow-actions`；这是任务范围声明，不是绕过用户授权的开关。登录、验证码、用户接管遵守 ego 规则，由 AI 在原空间交接处理。不要用注入 token 或另开浏览器绕过登录。

观察成功完成后，AI 先检查报告与页面状态，再单独执行收尾：

```powershell
python D:\开发tool\project-check\scripts\check.py browser-finish --report 浏览器报告路径
```

遇到错误或用户接管不自动 finish。默认不截图；布局、Canvas 或需要人工视觉确认时，在同一空间按 ego skill 补截图并查看。DOM 检查不证明 HTTP 状态、完整业务流程或布局美观；带权限的业务场景需单独配置和验收。

## 配置与测试

配置字段见 [配置说明](references/project-config.md)。示例在 `examples/`，是模板而不是可直接对生产执行的配置。

```powershell
python -X utf8 -m unittest discover -s D:\开发tool\project-check\tests -v
```

三份工具各携带相同版本的 `scripts/contracts.py`，避免一个工具依赖另一个工具的安装路径；变更文件契约时同步三份并运行跨工具测试。
