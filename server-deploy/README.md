# Server Deploy

通过系统 OpenSSH 执行明确项目的上传、预检、发布和线上验证。Python 3.10+；远端 Linux 需要 Python 3.10+。版本 1.0.0。Vibe-SSH 仅作为批量步骤、状态和任务记录的设计参考，不依赖它的 Windows 实现，也不复制其源码。

## 第一版适配范围

- `static`：已有 Nginx/静态服务读取 remote_root/current；在自有发布目录中准备新版本、锁内比较基线、切换链接、核对 HTTP/资源摘要，验收失败恢复原链接。保留发布版本。
- `new-host`：调用项目已有、兼容 `new-host-release.py` 接口的发布器。在它取得原共享锁后核对基线，保留它的数据库、依赖、服务和回退检查。额外公网验收失败时标注“需要处理”，按项目原回退通道处理；不自行回退数据库。
- Compose、任意 systemd 服务、Windows 远端和数据库迁移不是当前内置适配器。接入时增加可测试的项目适配器，禁止把它们伪装成已有支持。数据库 head 可配置固定只读探针。

## 使用顺序

```powershell
python D:\开发tool\server-deploy\scripts\deploy.py plan --config 项目配置路径
python D:\开发tool\server-deploy\scripts\deploy.py inspect --config 项目配置路径
python D:\开发tool\server-deploy\scripts\deploy.py preflight --config 项目配置路径 --package package.json路径
python D:\开发tool\server-deploy\scripts\deploy.py deploy --config 项目配置路径 --receipt preflight报告路径
python D:\开发tool\server-deploy\scripts\deploy.py verify --config 项目配置路径 --receipt deploy报告路径
```

plan 不连接网络。inspect 读取线上版本。preflight 会上传到专用 incoming 并创建临时候选，检查后不切换当前版本。deploy 要求成功 preflight 回执，并校验同一配置、包元数据、包摘要和锁内线上基线。verify 不带回执时检查当前状态，带回执时额外核对该次发布版本。

上传使用同一个 SSH runner 的标准输入流和摘要校验，支持登录账号通过已允许的 `sudo -n -u` 切到部署身份；不要求登录账号能直接写部署目录。不会安装 sudo 规则或改变 SSH 信任设置。

各步骤日志与 report.json 在 runs/。SSH 断线、超时或没有有效结束回执标记 unknown，停止后续动作；先 inspect/核对远端进程和版本，不能自动重放修改操作。OpenSSH 进程结束不证明远端进程已经停止。命令输出只作为证据读取。

配置和接入例子见 [适配器说明](references/adapters.md)。首次服务器目录、Nginx、账号权限、健康接口、凭据应已按项目契约准备。工具本身不购买域名、不自动安装数据库，不会因 skill 被选中就获得额外发布权限。
