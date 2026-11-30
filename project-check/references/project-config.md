# 项目交付配置 v1

文件：项目内 `.delivery/project.json`。它是三个工具约定的普通 JSON，由 skill/CLI 显式读取；Codex 不会自动把它当系统指令。项目 AGENTS.md 应说明此入口。相对 project_root 基于配置文件目录；其余项目路径使用 `/` 分隔、相对项目或候选根目录。

```json
{
  "schema_version": 1,
  "project_id": "my-project",
  "project_root": "..",
  "configuration_state": "reviewed",
  "check": {
    "python": "python",
    "groups": {
      "verify": [{"name": "tests", "argv": ["npm", "test"], "cwd": ".", "timeout_seconds": 600}],
      "build": [{"name": "build", "argv": ["npm", "run", "build"], "cwd": ".", "timeout_seconds": 900}]
    },
    "browser": {
      "base_url": "http://127.0.0.1:5173/",
      "paths": ["/"],
      "ready_selector": "loc=css:#app",
      "viewports": [{"width": 1440, "height": 1000}, {"width": 390, "height": 844}],
      "expected_text": ["项目名称"],
      "steps": []
    }
  },
  "package": {
    "include": ["src", "public", "index.html", "package.json", "package-lock.json", "vite.config.js"],
    "exclude": ["**/*.log"],
    "artifacts": ["dist"],
    "required_check_groups": ["verify", "build"],
    "format": "generic",
    "target": "browser-static"
  },
  "deploy": {"adapter": null, "ssh_host": null, "remote_root": null, "health": []}
}
```

## 检查命令

`argv` 是独立参数数组；支持 `{project}`、`{source}`、`{python}` 占位符。cwd 默认 `.`。`env_refs` 可将现有环境变量映射给进程，例如 `{"DATABASE_URL":"MY_TEST_DATABASE_URL"}`；值是环境变量名，不是凭据。日志是本地文件，调用命令自身仍须避免打印 secrets。`timeout_seconds` 超时后终止本机进程树；SSH 远端结果未知时不推断远端进程已停止。

## 发布范围与证据

`include` 必须显式列文件/目录，不支持 glob；不存在的可选输入略过。`exclude` 使用 glob，敏感环境文件、私钥、依赖目录和缓存默认排除。`artifacts` 是构建产物路径：不参与来源摘要，但必须与检查报告中的产物摘要完全一致才能封包。`required_check_groups` 必须非空，并由报告覆盖；选择项目真正需要的组，不为凑数创建空测试。

构建需要 node_modules 等依赖时，在候选中按项目锁文件安装，或用明确脚本引用项目依赖；不要复制含凭据的环境文件。构建前置步骤会生成源码时，先在候选准备阶段执行并重新准备最终来源，再运行需要绑定证据的检查；不要绕过来源变化检查。

第一版输出 tar.gz，扩展后不超过 512 MiB。`generic` 包含选定来源与产物；`new-host` 生成兼容既有发布器的白名单布局和 manifest。平台、依赖兼容性由 `target`、实际命令和 Linux 验证共同确认，字符串 target 本身不是兼容性证明。

## 服务器适配器

详见 `D:/开发tool/server-deploy/references/adapters.md`。配置通过 SSH host alias 或 user@host 引用连接；Windows 本机使用 OpenSSH。不要把私钥内容、JWT、密码或连接串写入配置；数据库使用服务器已配置的 psql 连接环境或 service。

## 新项目给 AI 的最少信息

打开项目，说明当前目标和完成标准。AI 先读现有指令和构建文件，init 草案、核实命令、补项目 AGENTS.md 的配置入口，再执行与任务匹配的检查。部署时补环境、已有主机引用和发布要求；有文档的信息先自行读取。不会因为安装了工具就对所有项目自动部署或全量测试。
