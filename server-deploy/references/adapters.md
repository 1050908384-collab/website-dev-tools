# 发布适配器配置

公共字段放在 project.json 的 deploy 中：

```json
{
  "adapter": "static",
  "ssh_host": "my-test-server",
  "port": 22,
  "remote_root": "/srv/my-site",
  "runner": ["python3"],
  "timeout_seconds": 600,
  "static_subdir": "dist",
  "entry_file": "index.html",
  "public_url": "https://test.example.com/",
  "public_path": "/",
  "health": [{"url": "https://test.example.com/", "status": 200}]
}
```

ssh_host 使用已有 OpenSSH Host 别名或 user@host。主机指纹已由用户确认；工具使用 BatchMode 和 StrictHostKeyChecking=yes。可选 identity_file/known_hosts_file 只引用已有文件；不记录私钥内容。IPv6 直连先配置 Host 别名。runner 是远端 argv，可设为已有受控身份，如 `["sudo","-n","-u","deploy-user","python3"]`。需要密码或缺发布权限时停止并说明具体缺项，不尝试提权。

remote_root 必须预先存在且可写；incoming 和 releases 在其中创建。静态服务必须读取 current 链接。锁默认为 remote_root/.delivery-release.lock，可用 lock_path 指向项目共用的发布锁；所有发布渠道必须遵守同一把锁，工具无法阻止绕过锁的外部发布。

static_subdir 仅从发布包中的这个目录复制公开文件，包里的后端来源不会被公开。公开产物模式设为目录 0755、文件 0644，部署账号上级路径可遍历性仍需实际验收。公网 HTML 与入口同域 JS/CSS 会比对摘要，不递归验证所有动态 import、CDN 文件和浏览器业务行为；浏览器验收由 project-check 补充。

## 现有 new-host helper

```json
{
  "adapter": "new-host",
  "ssh_host": "my-data-server",
  "remote_root": "/srv/backend-data-service",
  "runtime": "/srv/backend-data-service/runtime",
  "static_root": "/srv/backend-data-service/static",
  "helper_path": "/srv/backend-data-service/runtime/current/deploy/new-host-release.py",
  "runner": ["sudo","-n","-u","deploy-data","env","XDG_RUNTIME_DIR=/run/user/实际UID","DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/实际UID/bus","python3"],
  "public_url": "https://你的域名/pindodata/",
  "public_path": "/pindodata/",
  "health": [{"url":"https://你的域名/pindodata/api/health","status":200,"json_equals":{"db":"ok"}}]
}
```

示例中的路径和 UID 必须根据实际项目核实。helper 需提供 main()/release_lock()，接受 preflight/deploy、runtime/archive/revision/sha256 参数。wrapper 在已安装 helper 的原 release_lock 内加入基线断言，不修改 helper 磁盘文件，不取消已有只读库探针。离线包格式配置为 new-host。不要将这套接口强套到另一种发布器；为其新增适配器。

## 数据库迁移版本

可选 `database`：

```json
{
  "psql_argv": ["psql", "service=my-project-readonly"],
  "heads": [
    {"schema":"console","table":"alembic_version_console","expected":["实际版本"]},
    {"schema":"public","table":"alembic_version","expected":["实际版本"]}
  ]
}
```

psql_argv 使用服务器已经配置的权限和连接环境，无密码/连接串。工具仅生成固定版本 SELECT，BEGIN READ ONLY，语句超时5秒、进程超时15秒。schema/table 只接受标识符；不支持自定义 SQL。未配置就不宣称已核对数据库版本。new-host helper 自身的数据库门禁照常执行。

首次只读 inspect 可帮助确定 expected_state；若配置 expected_state，preflight 必须匹配。发布期间不应编辑配置；需要变更时重新生成检查、包和预检证据，确保配置和产物关系清楚。
