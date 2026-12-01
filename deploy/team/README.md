# 团队版 FastGPT：Docker 部署

管理员在一台服务器上部署一次，团队成员用浏览器访问同一个地址、登录各自账号即可。
本目录部署独立的团队版 FastGPT，不包含 GraphRAG。现有华为云 GraphRAG 主站继续使用原固定版本机制，不能用本目录直接接管。

## 安装前准备

- Linux amd64 服务器，或启用 Linux 容器的 Docker Desktop；Docker 和 Compose 2.20+ 已可用。
- Python 3.10+，不需要另外安装 Python 库；Linux 通常使用 `python3`，Windows 使用 `python`。
- 小规模环境建议至少 4 核、8 GiB 内存、20 GiB 可用磁盘；不包含本地大模型所需资源。
- `images.lock.json` 记录主站和所有依赖的固定镜像摘要。主站字段为空表示该源码检查点尚未完成镜像发布，不能当作已交付版本。

## 在新服务器安装

```bash
git clone --branch main https://github.com/smileatlifeq/yunshu-fastgpt-team.git
cd yunshu-fastgpt-team/deploy/team

# 将 192.0.2.10 换成成员实际访问的服务器 IP；保留 HTTP。
python3 configure.py init --url http://192.0.2.10:8084 --bind 0.0.0.0
python3 configure.py start
```

只在自己电脑测试时，可直接运行 `python configure.py init`，默认地址为 `http://127.0.0.1:8084`，只监听本机。
一台机器安装多套实例时，分别使用独立目录及不同的 `--project`、`--port`，例如 `--project team-test --port 18094`。

安装器会生成 `.env` 和 `private/`，先在本机监听地址启动新数据库与主站，激活 root 并设为随机密码，
绑定这套实例新建的 root 团队，然后才开放指定监听地址。它不会重置已有数据、重新生成已有密码或执行共享授权同步。
已有 `.env` 时再次执行 `init` 会拒绝覆盖；已有同名项目的数据卷也会阻止首次安装。

首次启动完成后，访问配置中的 HTTP 地址。管理员用户名为 `root`，初始随机密码保存在本机 `.env` 的
`INITIAL_ROOT_PASSWORD` 中，请在服务器文件中查看，不要把该文件发给成员或提交到 GitHub。
root 在 `/yunshu` 创建每位成员的独立账号；新普通成员的技能和 MCP 开关默认开启，管理员可分别关闭。

团队协作开关默认开启，安装器只绑定本次新实例的团队；不会寻找其他环境的团队。
成员可轮流编辑、发布同一个工作流及维护普通 MCP，仍不获得 root、owner、API 密钥管理或身份代理权限。
同一工作流同时保存不会自动合并，仍应轮流维护。

本包不附带模型服务或业务密钥。管理员登录后配置团队实际使用的模型渠道；安装检查使用代码节点与固定结果，不消耗模型额度。

## 日常启动与数据保存

完成首次 `configure.py start` 后，在本目录使用：

```bash
docker compose up -d
docker compose ps
docker compose stop
```

首次安装保留了一次性 Mongo 副本集检查服务；重复启动只检查已存在的副本集，不重复初始化或清库。
数据库、向量、缓存、文件和 AI Proxy 数据分别存放在本 Compose 项目的五个数据卷中。
不使用固定容器名或全局网络名，不发布数据库、Redis、对象存储和插件端口；对外只开放主站 HTTP 端口。
不要使用 `docker compose down -v`，该选项会删除这套实例的数据卷。

## 升级、备份和回退

这个部署包面向新建环境。现有实例升级前，先保存当前源码提交、镜像清单、`.env`、`private/`，
停止本实例的应用写入后，对上述五个数据卷做完整备份，并在独立环境验证恢复。
备份包含密码及业务资料，应放在团队私有存储，不能上传到公开仓库。

镜像以摘要固定，不使用 `latest` 自动追随升级。新版本先在独立数据副本验证，确认迁移和权限范围后再更换
`.env` 中的 `FASTGPT_IMAGE`。只更新主站时使用 `docker compose up -d --no-deps --no-build fastgpt-app`。
若新版本迁移了数据库，回退必须同时恢复匹配的数据备份，不能只改回旧镜像。
关闭协作开关也不会撤销已经写入的资源共享授权；接入已有团队或同步旧资源前须单独核对影响。

## 可选技能代码环境

默认启动包含工作流代码节点需要的轻量代码执行服务。浏览器中的技能文件编辑、终端和脚本运行使用另一套可选服务，
按仓库 [TEAM_README.md](../../TEAM_README.md#可选技能沙盒) 配置现有启动器，部署一次供本实例成员使用。
远程成员访问还需要配置实际可达的代理地址；这里不把只适合本机的端口设置伪装成已验收的团队远程方案。
GraphRAG 不增加技能沙盒依赖。

## 镜像来源与验证

当前已发布版本为 `4.17.5-66c729d66095`，构建源码为 `66c729d66095b8a6d316f6e19e3d82af8126b534`。
固定下载地址已写入 `images.lock.json`，安装器会自动使用，无需手工填写摘要：

```text
ghcr.io/smileatlifeq/yunshu-fastgpt-team@sha256:cd2cb38cdc1da8b3a44c6450c981c53e4f0ead07cafb9e913fb88ca59305cb4d
```

[本次完整验收与发布记录](https://github.com/smileatlifeq/yunshu-fastgpt-team/actions/runs/46577440571)
已通过全新数据库初始化、root 激活、两名普通成员共享工作流、代码节点返回 42、普通 MCP 调用、
越权拒绝、三个账号浏览器登录/刷新和主站重启后的重复业务检查；未调用模型，也未接触生产数据。
首次安装未配置模型时，root 可先在 `/yunshu` 创建成员，再去模型配置页填写团队渠道。
这次验收不代表现有华为云部署已更新，不包含 GraphRAG、外部模型调用、远程技能终端或旧版本数据恢复演练。

主站从本仓库指定提交干净构建，镜像关联同一个 GitHub 仓库的 Packages，发布名为
`ghcr.io/smileatlifeq/yunshu-fastgpt-team`，每次使用 `4.17.5-提交号` 标签并登记固定摘要。
公开镜像允许匿名下载，无需 GitHub 会员；镜像公开设置与源码仓库公开设置分别管理。

GitHub 的 `Yunshu team image` 流程仅手动触发：`inspect` 核对依赖；`release` 构建镜像，
在全新数据库和测试端口激活 root、进行双成员工作流/代码节点/MCP调用、浏览器登录及重启保留检查，通过后才上传。
发布回执和脱敏验收结果放在该流程的 `yunshu-team-release` 附件中，正式可安装版本以当前 `images.lock.json` 为准。
仓库继承的官方发布和测试流程保持停用，避免依赖官方密钥或误发布其他组件。
