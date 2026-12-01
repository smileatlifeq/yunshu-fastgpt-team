# 云枢图谱内部账号与 GraphRAG 管理接通

> **当前版本说明（2026-11-27）**：团队协作已改为默认开启，仍只作用于明确绑定的团队，显式 `YUNSHU_TEAM_COLLABORATION_ENABLED=false` 可关闭。指定团队全体活跃成员（包括 query_user）可管理图谱和编辑共享工作流；技能/MCP 的逐人开关保持独立。下文默认关闭的旧实施记录属于历史，以第 12 节为准。早期“查询用户不能管理”的验收只对应关闭开关的行为。

基础：官方 FastGPT v4.17.5；GraphRAG 使用 smileatlifeq/graph-rag-agent-new 的 FastgptPlugins，起点 a60886b990d497ba1ccadcdbc946c5b972f62f10。

目标是一个内部团队、多名独立图谱管理员，不实现完整商业版多租户后台。复用 FastGPT 原生用户、成员、个人团队 ACL 和登录会话；GraphRAG 沿用每次向 tokenLogin 核验身份、指定团队管理权限和独立 CSRF 镜像的现有机制。

## 边界与配置

- 原生 root 负责创建、停用、恢复、重置密码和授予角色；图谱管理员没有 root 身份，成员不设为 owner。
- 专用用户名限制在 yunshu_ 命名空间。只操作本模块创建并绑定指定团队的账户；不物理删除用户或历史数据。
- 密码采用当前原生浏览器摘要与 MongoUser setter 的双层协议，不新建密码库，不返回或记录摘要。
- 创建用户、成员、ACL 与元数据绑定在一个 Mongo 事务中完成。
- 修改必须携带已读版本。改变密码、启用状态或权限时，在原生用户锁内先撤销旧会话；撤销失败不改变数据库。
- FastGPT 配置 YUNSHU_ADMIN_TEAM_ID、YUNSHU_ADMIN_ORIGINS；GraphRAG 配置同一 GRAPHRAG_FASTGPT_ADMIN_TEAM_ID、固定 FastGPT 内部地址与来源。
- 登录使用原有 /login，root 登录后访问 /yunshu。图谱工作台通过既有同源网关 /graphrag/ 访问。
- 不开启 isPlus，不伪造商业授权，不修改部署 YAML。测试只用独立数据库、目录和端口。

## 验证与待办

- [x] 请求字段、角色、用户名和来源严格校验。
- [x] 创建失败回滚；重复用户名不留下成员或 ACL。
- [x] 更新版本冲突和会话撤销失败保持数据库状态。
- [x] 新成员通过真实原生 ACL 获得管理权限，不使用 owner 捷径。
- [x] 两位管理员使用原生 Cookie 独立建立 GraphRAG 身份和 CSRF。
- [x] 查询用户、伪造角色、错误团队和已停用账号无法执行管理操作。
- [x] FastGPT 类型检查、局部自动测试及新副本 HTTP/页面交互验证（范围见下）。

## 已实现行为

新增 `/yunshu` 账号入口：root 创建账号、切换角色、启用/停用、重置密码及分页查看账号。账号名例如 `yunshu_admin_01`、`yunshu_admin_02`、`yunshu_reader_01`；显示名可使用“云枢图谱·张三”。所有图谱管理员共同管理同一实例中的领域，不新增按成员隔离的领域或多租户平台。

原生密码登录的创建会话步骤纳入现有用户锁，消除“旧密码已验证、管理员改密后才创建会话”的空隙。GraphRAG 兼容旧身份返回，同时拒绝新版返回的非 active 用户状态。

## 配置与迁移

1. 使用官方 v4.17.5 所需的 Node 与 pnpm 版本构建 FastGPT，安装依赖并执行官方 SDK、工作流和 app 构建命令。部署新增入口需要从这份修改后的 FastGPT 源码构建镜像，直接拉官方预制镜像不会包含 `/yunshu`。测试新增入口不需要开启商业授权。
2. root 登录 `/yunshu`，读取页面显示的内部团队 ID；FastGPT 设置 `YUNSHU_ADMIN_TEAM_ID`、`YUNSHU_ADMIN_ORIGINS`。示例在 `projects/app/.env.yunshu.example`，需要补充到实际服务环境，它不会自动加载。
3. GraphRAG 使用 `GRAPH_RAG_RUNTIME_MODE=managed`，将 `GRAPHRAG_FASTGPT_ADMIN_TEAM_ID` 设为同一个团队 ID。设置固定的 `GRAPHRAG_FASTGPT_INTERNAL_URL`、稳定实例名 `GRAPHRAG_FASTGPT_ISSUER`、`GRAPHRAG_ADMIN_ORIGINS` 和独立随机 `GRAPHRAG_ADMIN_SESSION_HASH_KEY`（至少 32 字符）。
4. 同一 HTTPS 域名下，现有网关将 `/graphrag/` 显示为图谱界面、`/graphrag-api/` 转发至 GraphRAG API，其余路径转发至 FastGPT；浏览器 Cookie 跟随此同源入口。开发测试 HTTP 仅允许回环地址。
5. Mongo 必须支持事务（副本集）；Redis 必须可用以提供原生会话及用户锁。GraphRAG managed 数据库沿用当前分支自己的迁移流程。账号创建没有替代图谱数据迁移，旧域、旧构建及生产数据需另按项目迁移文档处理。

本次不修改部署 YAML，不连接华为云，不向 GitHub 推送，不写现有 FastGPT、Mongo 或图谱数据。源码及补丁可先合入统一集成分支，再按上述配置连接服务。

## 实际验证范围

- 账号服务 7 项自动检查：使用独立 Mongo 副本集，恢复真实事务，覆盖回滚、字段及来源、权限、停用 root、版本冲突、撤销失败、单独改密与审计字段。
- 原生密码登录已有 30 项检查通过。
- GraphRAG 管理身份 15 项检查通过，新增用户状态核验；其中 2 位管理员的 CSRF 不能互用。
- 无认证/事务/Redis 模拟的 HTTP 联调通过：真实 FastGPT 原生密码登录和 tokenLogin、真实 Mongo 与 Redis、独立 GraphRAG SQLite 迁移；两个管理员创建领域，查询用户被拒绝，降权、停用、改密后旧会话失效。
- 账号页面 2 项交互检查通过：root 角色操作携带版本、加载下一页、未授权时不能创建账号。
- 最终 FastGPT app TypeScript 类型检查通过；原生 SDK、工作流包和 4 个 app workers 构建通过。

HTTP 联调启动器 `projects/app/scripts/yunshu-auth-smoke.ts` 只用于隔离检查，不能替代完整 Next.js 启动。测试未执行模型调用、全量构图、生产 Docker 镜像、完整浏览器页面验收或华为云发布。

重复局部验证可用 service/app 各自 Vitest 配置及新 `test/support/yunshu/accounts.test.ts`、`test/yunshu/accounts-page.test.tsx`；无模拟 HTTP 使用 `vitest.yunshu.config.ts`，需独立回环 Mongo（27018）、Redis（6380）、随机专用 DB、临时密钥与 GraphRAG 测试路径。测试账号和密码均为临时生成，收尾删除专用数据库，不提供固定默认管理员密码。

## 社区版升级与合并记录

### 2026-11-30：按部署指定登录 Cookie 名称

云端普通 Edge 可收发一般及 HttpOnly 测试 Cookie，却拒收名为 `fastgpt_token` 的同条件测试 Cookie；
InPrivate 登录正常。未确认是历史 Secure Cookie 冲突还是扩展拦截，不把猜测当结论。
新增 `AUTH_COOKIE_NAME`（默认 `fastgpt_token`，仅允许 1～64 位字母、数字、下划线），
统一用于鉴权、写入、清理和聊天页服务端登录检查。GraphRAG 的
`GRAPHRAG_FASTGPT_COOKIE_NAME` 必须相同；改名后各浏览器重新登录。
不兼容读取旧名称，不放宽 HttpOnly、SameSite、过期时间或 CSRF/来源规则，不修改数据库。
本次 FastGPT 46 项配置/Cookie 测试及 7 项 CSRF 测试通过，生产构建通过；
GraphRAG 新增 5 项名称隔离与原有 15 项鉴权检查通过。真实部署/浏览器结果
继续登记在工作区 fastgpt_cloud_integration_20261130 回执，不以单测替代。

### 1. 保存位置与版本基线

本段是团队用户管理改造的持续开发记录。以后调整这些功能时，同一提交更新本文件、相关局部测试和接口说明，不依赖聊天记忆。2026-11-26 本轮仅整理开发记录并保存已有功能改动，不再修改运行中的授权逻辑。

| 对象 | 已核对的基线或位置 |
|---|---|
| 官方源码版本 | `projects/app/package.json` 为 `4.17.5` |
| 本地官方源码快照 | `c44c8816787b147d874376393a4646e9d9643226` |
| 第一轮：独立账号管理 | `44e525f544ebcb4daec7045dddc364c2e69918a1`，19 个文件；其中仅密码登录路由是在官方现有逻辑上插入修改 |
| 第二轮：全员协作 | 当前功能分支新增的独立提交；精确 commit ID 记录在随补丁生成的 `merge-manifest.json` 中 |
| 当前维护分支 | `yunshu-internal-accounts` |
| 本文 | `.agents/design/yunshu-internal-accounts.md` |
| 配套 GraphRAG | 单独仓库；不是 FastGPT 的子目录，不能把它的改动当成 FastGPT 补丁 |

**历史来源边界：**这个本地仓库从官方源码快照建库，当前没有 Git remote。`c44c881...` 是本地快照提交，不等于官方 Git 仓库的提交 ID。基于同一份本地仓库的团队副本可以直接 merge/cherry-pick；一个全新的官方仓库不能据此假定有共同历史。不要为此使用 `--allow-unrelated-histories` 合并整棵源码树。

### 2. 两轮改造记录

| 轮次 | 原问题 | 当前实现 | 后续必须保留 |
|---|---|---|---|
| 独立账号管理 | 多人共用 root，权限及审计混在同一身份；退出登录会影响同账号其他会话 | `/yunshu` 由 root 创建和维护 `yunshu_` 账号，复用原生用户、团队成员、ACL、密码与会话 | 成员有独立用户 ID；不设为 owner；不伪造 root；不另建密码数据库 |
| 账号修改 | 停用、改密、降权后旧会话可能继续操作；旧密码验证与新会话创建之间存在空隙 | 用户锁包住登录收尾及账号修改；先撤销会话，再提交更新；版本号拒绝过期修改 | 撤销失败时不能提交新密码/新角色；不能缩短用户锁而重新引入登录竞争 |
| 全员图谱维护 | 只读基础角色不能进入图谱管理 | 默认关闭的开关只对配置的内部团队生效，活跃真人成员增加团队管理和应用创建能力 | 不给成员 root/owner；其他团队、停用成员及系统 Agent 身份不扩大权限 |
| 全员共享工作流 | 社区版协作者页面依赖未配置的 Pro API；单有团队管理不等于应用写入 | 新应用初始化时补全员组 ACL；root 使用独立 `/api/yunshu/collaboration` 补现有应用权限 | 继续使用原生应用写入校验，不改 isPlus，不依赖商业版授权接口，不降低已有更高权限 |
| 工作流配套资源 | 成员编辑应用时可能读不到引用的知识库 | 指定团队的配套知识库补全员读取；系统模型继续按既有规则使用 | 知识库读取不等于知识库编辑；个人团队模型、技能等仍按原权限检查，不宣称所有引用自动可用 |
| GraphRAG 跨成员任务 | 各自登录后仍不能查看/处理同事创建的任务 | 配套 GraphRAG 显式开关建立逐请求的同实例认证范围；原创建者保留，实际操作人记任务事件 | 身份/来源/CSRF、版本、领域写锁、执行资格及恢复证据不删除；该部分须在 GraphRAG 仓库独立维护 |

### 3. 官方代码的四个合并接点

大部分代码在 `yunshu` 独立目录。下列四处是升级时需要对照新版本重新接线的位置；**合并最小调用逻辑，不覆盖整个官方文件**。

| 官方文件 | 当前接入位置与职责 | 官方升级时要核对什么 |
|---|---|---|
| `projects/app/src/pages/api/support/user/account/loginByPassword.ts` | 查真实 user ID，使用 `withUserLock` 覆盖凭据验证到 `finishPasswordLogin` 完成会话创建的全过程 | 若官方拆分登录、增加多因素验证或迁移会话服务，把相同并发边界接到新的登录收尾处；保留官方新增验证分支 |
| `packages/service/support/user/team/controller.ts` | `getTeamMember` 先读原团队 ACL，再仅为绑定团队活跃真人成员补管理/创建应用角色 | 若角色位、状态枚举、成员读取入口或 Agent 身份初始化变化，改用新服务的等效接口；基础 ACL 原值仍是关闭开关后的依据 |
| `packages/service/support/permission/resourcePermissionService.ts` | `createResourcePermissions` 保留父级继承和创建者 owner，追加绑定团队默认全员组的共享权限 | 若官方重构 ACL 初始化、个人权限优先级或资源继承快照，重新定位“新资源创建时”的统一入口；同时保证已有个人读取记录不阻断全员编辑 |
| `packages/service/env.ts` | 注册默认 true 的 `YUNSHU_TEAM_COLLABORATION_ENABLED` | 沿用环境变量校验方式，支持显式 false；团队 ID 仍来自受控服务配置 |

`packages/service/support/user/session.ts`、用户/团队/权限 Schema 是依赖，**本改造没有直接修改它们**。升级时需要核对这些依赖的签名和行为，但不要把整份旧文件复制到新版。

### 4. 自有目录与文件职责

| 文件或目录 | 内容 |
|---|---|
| `packages/global/support/yunshu/type.ts` | 两种基础角色、专用 ID、账号绑定元数据及安全视图 |
| `packages/global/openapi/support/yunshu/api.ts` | 创建/列表/修改/团队/协作同步的输入输出 Schema |
| `packages/service/support/yunshu/entity.ts` | 原生 Mongo 用户、成员与 ACL 的事务适配；root 和团队所有者校验；会话撤销及安全审计 |
| `packages/service/support/yunshu/service.ts` | 创建/更新业务流程、用户名冲突、版本检查及撤销失败处理 |
| `packages/service/support/yunshu/types.ts`、`utils.ts` | 适配接口、固定团队配置、精确 Origin 校验及安全错误 |
| `packages/service/support/yunshu/collaborationPolicy.ts` | 指定团队协作开关、系统 Agent 排除、新资源全员组授权 |
| `packages/service/support/yunshu/collaboration.ts` | 现有普通应用及知识库的事务内补权，保留原 owner 和更高权限 |
| `projects/app/src/service/yunshu/entry.ts` | 原生会话认证、root-only、精确请求来源、方法和错误响应 |
| `projects/app/src/pages/api/yunshu/` | `team`、`accounts`、`accounts/[userId]`、`collaboration` 路由 |
| `projects/app/src/pages/yunshu/index.tsx` | 账号维护页面；开启全员协作时显示真实协作状态与存量同步按钮 |
| `projects/app/.env.yunshu.example` | 无密钥的配置示例，不自动加载 |
| `packages/service/test/support/yunshu/` | 账号事务和协作授权局部回归 |
| `projects/app/test/yunshu/`、`projects/app/vitest.yunshu.config.ts`、`projects/app/scripts/yunshu-auth-smoke.ts` | 页面测试及独立原生 HTTP 验收工具；启动前核对隔离数据库和测试依赖 |

完整导出文件及每个文件的基线/结果 SHA256 由 `merge-manifest.json` 自动登记，新增文件也必须出现在补丁里。不要只使用普通 `git diff HEAD` 导出，这样会漏掉未跟踪的新文件。

### 5. 配置、数据和权限约定

FastGPT 使用：

```dotenv
YUNSHU_ADMIN_TEAM_ID=<从 root 的 /yunshu 页面读取的固定团队 ID>
YUNSHU_ADMIN_ORIGINS=https://your-team.example.com
YUNSHU_TEAM_COLLABORATION_ENABLED=true
```

- 开关默认开启；管理员仍须绑定团队并配置实际访问地址，重启后由 root 在 `/yunshu` 同步已有资源。新资源随后自动补权，新成员通过默认全员组获得权限；显式 false 可关闭，旧配置中的 false 不会被覆盖。
- 两种基础角色仍保存在账号绑定和原团队 ACL 中。开启协作时，query_user 也获得本团队的图谱管理和共享应用编辑能力；页面不再将它显示为只读限制。
- 应用“写入”包含工作流保存和版本发布，不等于应用 owner，也不开放系统账号管理。当前没有多人实时合并同一草稿的能力。
- 复用既有 Mongo 用户/团队/成员/ACL，用户元数据使用 `meta.yunshu.schemaVersion=1`，通过 `revision` 做并发修改检查；未增加用户表、Mongo 索引或数据库迁移。
- Mongo 必须支持事务，Redis 负责原生会话与用户锁。账号名全局唯一；不按同名账号继承历史身份。
- 关闭协作开关只停止动态加权和新资源自动共享，**不会撤销已经物化的应用 ACL**。回退先备份并核对授权差异，不能把“关开关”当作权限已恢复。
- 密码、Cookie、真实模型密钥、数据库和本机 private 文件不进入补丁、Git 提交或交接包。

配套 GraphRAG 的 `GRAPHRAG_FASTGPT_ADMIN_TEAM_ID` 必须相同。它另外使用 `GRAPHRAG_TEAM_COLLABORATION_ENABLED`，只对当前固定 issuer 的已验证映射身份开放批次/任务/日志协作。换团队或认证实例不能直接复用旧数据身份映射；旧图盘点/接管计划未在本轮扩大授权。

### 6. 以后跟进社区版的合并方式

先在独立升级分支上操作，保留当前能运行的版本。此处的分支名和路径是示例，执行前换成实际目标。

**情况 A：团队仓库继承了本地快照历史。**将独立功能分支或 Git bundle 导入后，使用正常的 `git merge` 或按顺序 cherry-pick 两个功能提交。导出的 bundle 保留基线提交作为前置依赖；如果目标没有该提交，先改用下面的完整补丁路线，不能强行拼无关历史。

**情况 B：目标是官方最新源码仓库，没有这份快照历史。**优先使用从官方 v4.17.5 本地基线导出的完整补丁，在新分支先检查：

```bash
git switch -c integration/yunshu-team-management
git apply --check /path/to/fastgpt-user-team-complete.patch
git apply --index /path/to/fastgpt-user-team-complete.patch
```

若不能干净应用，不加 `--reject` 后忽略失败继续发布。可以在旧版基线的临时集成分支应用并提交，再逐个处理上面四个接点；或者在目标对象库包含旧 blob 时使用 `git apply --3way --index` 并人工解决冲突。三方合并不是跨大版本兼容保证，冲突解决后必须重新验证角色、登录和权限行为。

已经有第一轮账号提交 `44e525f...` 的目标，使用“协作增量”补丁或第二个功能提交即可，不能重复套完整补丁。完全没有改造的目标才按顺序使用账号补丁＋协作增量，或者使用一次完整补丁；两种路线任选一种，不能重复应用。

合并后检查：

1. 列出本补丁的文件，确认独立目录、四个官方接点、测试和配置示例均存在。
2. 重新核对新版本的权限角色位、登录会话、用户锁、成员启停、Agent 身份集合、默认全员组、ACL 优先级和模型资源鉴权。
3. 运行局部测试及类型/构建检查；不要用旧版本的“通过”记录替代新版本验证。
4. 在隔离环境验证 root 和两个独立成员：登录、共享应用可见、互相保存/发布、其他团队拒绝、系统 Agent 私有应用拒绝、账号停用和旧会话失效、错误 CSRF 和过期版本拒绝。
5. 如配套 GraphRAG 更新，再验证同事任务可见、日志导出、取消和按原证据恢复，保留创建者及真实操作人记录。
6. 备份原环境的授权和业务数据，再构建新镜像/启动新版本；保存回退版本。合并成功不等于已经部署。

### 7. 验证记录与复核命令

2026-11-26 上一轮功能实施已实际通过：FastGPT service/app 类型检查、账号与协作服务共 11 项局部测试、FastGPT 生产构建；本机三个独立账号轮流编辑并互读同一个工作流，一位成员发布测试版本。配套 GraphRAG 新增 5 项协作测试通过；既有 33 项回归中 32 通过，1 项需要显式独立 MySQL 环境的五分钟容量测试未运行。真实本机还验证了跨成员上传、排队任务取消、日志导出、原创建者保留、实际操作人记录及错误 CSRF/过期版本拒绝。

这些是 v4.17.5 本机功能记录，不表示任何未来社区版已验证兼容。界面已有测试主要覆盖原账号管理，尚未完整覆盖新增协作按钮；多浏览器拖拽编辑和完整账号生命周期仍需人工验收。完整构图语义、真实吞吐和本轮华为云发布不在上述通过范围。

在支持正常 pnpm 调用的开发环境中，局部服务验证命令为：

```bash
pnpm --dir packages/service exec vitest run --config vitest.config.ts --coverage.enabled=false --maxWorkers=1 --no-fileParallelism test/support/yunshu/accounts.test.ts test/support/yunshu/collaboration.test.ts
pnpm --dir projects/app exec tsc --noEmit
pnpm --filter @fastgpt/app build
```

本机 Windows 根测试包装器曾出现 `spawn pnpm ENOENT`；可直接用拥有相同配置的 workspace 命令，不为了测试修改全局 PATH。app 类型检查需要约 4 GiB Node 堆空间；实际使用的 Node/pnpm 应以当前目标版本的 package.json 为准。

升级完成后，补充目标官方版本/commit、合并提交、冲突解决位置、新测试结果和发布结果到本文件；下一轮继续沿同一维护分支记录。

### 8. 2026-11-26 技能与 MCP 细粒度开发权限接续

> 本节记录第一版实现。新建账号默认值和后续真实验收以第 9 节为准。

本轮在 yunshu-internal-accounts 分支完成技能与 MCP 权限收口，并保存为本地提交。账号元数据新增 permissions.skills 与 permissions.mcp，由 root 在 /yunshu 创建或单独修改；二者默认关闭，不扩展 API key、模型、root 或 owner 权限。技能权限沿原技能 ACL 读取/写入校验，撤权后保留已共享技能的读取但禁止借旧 ACL 写入；协作同步覆盖指定团队的个人技能。MCP 仅允许指定团队真人成员共同维护普通服务，系统 Agent、代理授权和其他团队保持原边界，列表与单项鉴权共用归属过滤。

本轮新增/修改的代码与验证清单见 E:/work/graphrag_plugin/project_checkpoints/fastgpt_permission_extension_20261126_r1/implementation-receipt.json 和 source-sha256.json。packages/service 局部测试 18/18、账号页面测试 3/3、app TypeScript 检查和生产构建均通过，git diff --check 通过。构建提示当前 Node 版本低于声明范围，并有既有 styled-jsx/style.js 非阻断警告。

当前仍未重启本机 FastGPT 运行时做两个独立成员的真实技能/MCP 登录与 HTTP 验收；本地提交已保存但未推送，也未发布云端；这些静态验证不能代替运行时权限验收。后续先在隔离运行时验证创建、跨成员读写、撤权、代理授权和系统 Agent 排除，再决定提交。

### 9. 2026-11-26 默认开发授权与团队仓库交付

按用户要求，新建内部账号的技能共同开发和普通 MCP 服务共同维护默认开启，root 仍可逐人独立关闭。显式 false 不会被默认值覆盖。旧账号缺少 permissions 字段时保留旧 ACL 对应的关闭状态；升级不能隐式扩权。本机现有三个测试成员已通过带版本的账号接口显式开启，权限改变时旧会话撤销。

本机生产构建、service 类型检查、26 项局部服务测试及 3 项页面测试通过，已重启本机 3040 的 FastGPT。真实原生登录与 HTTP 已验证 root 和三个独立成员：导入技能 ZIP、跨成员读取/修改技能描述、创建及跨成员维护普通 MCP、保留原创建者；撤权后旧会话失效、共享技能仍可读但不能写、MCP 创建/修改拒绝；恢复后重新登录正常。非 root 账号管理、身份代理、错误来源与过期修改版本均被拒绝。未调用模型。

浏览器已核对 root 的账号开关、新成员默认勾选、成员共享技能/MCP 列表与新建 MCP 表单；成员身份代理不可选。此前技能详情提示未配置虚拟机，现已追加可选官方 Agent Sandbox 配套启动器和 TEAM_README.md：官方固定版本控制服务健康，FastGPT 已重启，普通成员经真实技能鉴权、短期终端票据和 WebSocket 代理在沙盒执行 Python 算术，实际返回 42。随后浏览器实际打开共享技能详情，SKILL.md 的文件树、正文和“已保存”状态可见，终端显示已连接；在页面输入 python3 算术命令，实见输出 42。未调用模型、未挂载主机源码或凭据。Docker Hub 下载失败改用官方国内镜像，运行镜像的国内大文件层停滞后改用同版本 GHCR 下载；未更改全局 Docker 配置。

已逐文件确认本地快照 c44c881 与真实官方 v4.17.5 标签 e74f923690170e8f438061380b75617ecd28b5fd 完全相同；改造曾在隔离副本逐一移植到官方标签且最终 Git 源码树相同，但向新独立仓库推送时，上游浅克隆缺少标签父提交被 GitHub 拒收。正式私有交付保留完整本地快照历史 c44c881 及后续功能提交；以后升级按本记录的补丁路线处理，不强合并无关历史。用户后续明确改为自己的独立私有仓库，完整 FastGPT 只放在 smileatlifeq/yunshu-fastgpt-private；不属于官方 fork 网络，不向官方推送。先前在用户名下建立的公开 fork 只有上游原代码，没有上传改造；清理须完成 GitHub 身份复核。图谱侧配套修改在原私有仓库另开 PR，按用户最新选择保留待同事审核，不合并 FastgptPlugins、不更新同事运行服务。

### 10. 同一源码保留本机调试与团队协作

用户最终确认：使用自己名下的独立公开仓库，只放团队部署版本。仓库为 smileatlifeq/yunshu-fastgpt-team，仅 main 分支；本机调试副本仍保留在电脑，不增加远端 dev 或上游实验分支。两种运行环境用不同数据库、端口和私有配置，保留原本默认关闭的团队协作开关，不增加分叉的业务实现。仓库所有者是 smileatlifeq，提交作者只描述提交来源；保留官方署名、LOGO 和许可证，不把上游作者改写为本仓库维护者。本次仅整理说明和仓库交付，不改权限/运行时业务逻辑，不修改 GraphRAG 或同事待审核 PR。

用户要求仓库简介、首页及团队说明不使用个人维护者表述，现统一以“FastGPT 团队部署版”介绍用途。此次仅修改说明文字，不改业务代码。

### 11. 2026-11-27 团队启用步骤、部署注意事项与功能说明

按用户要求，TEAM_README.md 补充可向团队说明的功能表、管理员首次启用步骤、总协作开关与成员技能/MCP 开关的区别、权限范围和部署注意事项；README 首页增加直接入口，环境示例只完善注释，默认值仍为 false。手册开头保持“本仓库用于团队部署 FastGPT，基于官方 v4.17.5。”的简短说明，不增加个人维护者或作者归属解释。

本次逐项对照当前源码：自动共享只作用于绑定团队、全体活跃成员含 query_user；应用/技能写权限与知识库读权限分开；系统专用账号不是普通业务 Agent 应用；普通 MCP 共同维护不授予身份代理或 API 密钥管理权限，维护者仍会接触对应服务入口和令牌。关闭总开关不撤销既有资源 ACL；同一草稿没有同时编辑自动合并；技能代码环境为官方沙盒接入，由部署管理员集中配置。

文档明确区分本机已完成的真实登录、HTTP、浏览器终端验收与尚未部署验收的团队服务器；不将沙盒算作新写的执行引擎，不声称商业功能解锁，不把另一仓库待审核的 GraphRAG 多人任务/日志/恢复配套算作本 FastGPT 已上线功能。此次仅做文档、链接、差异及远端内容核对，不重新运行构建、业务测试或模型调用；未更改业务代码、部署 YAML、运行时服务及同事 GraphRAG 分支。

### 12. 2026-11-27 团队协作默认开启

按用户最新要求，`YUNSHU_TEAM_COLLABORATION_ENABLED` 在服务环境 Schema 和配置示例中默认 true。缺省及空值使用默认开启，显式 false 保持关闭；旧实例配置中已有的 false 不被默认值覆盖。未绑定 `YUNSHU_ADMIN_TEAM_ID` 仍不共享，存量应用/技能仍由 root 执行同步，技能和普通 MCP 的逐人开关、系统专用账号与其他团队边界保持原规则。

配套 GraphRAG 功能分支同步将团队协作默认开启，未绑定团队时保留 root 原用法及创建者边界；独立公开 FastGPT 仓库仍为团队部署来源，GraphRAG 不引入 FastGPT 整份源码或技能沙盒。GraphRAG PR 继续等待同事审核，不合并同事分支。本次针对环境默认值与显式关闭执行局部回归，不将旧浏览器/真实登录验收记录冒充为新版本验收。

本轮实际验证：FastGPT 环境、账号、共享和 MCP 四份局部测试共 61 项通过、退出码 0，测试收尾出现一次 ECONNRESET 输出，未导致测试失败；GraphRAG 身份和协作共 22 项通过、退出码 0，修改的三份 Python 文件语法检查通过。未重新构建主站或重启服务，未调用模型、修改业务数据库或部署服务器；提交前核对差异和文档链接。

### 13. 2026-11-30 现有云端 HTTP 入口的显式兼容

在独立本地分支增加 `YUNSHU_ADMIN_ALLOW_PUBLIC_HTTP=true`，仅供现有公网 HTTP 入口迁移时显式启用；缺省或 false 仍拒绝公网 HTTP。来源仍须逐字匹配配置，拒绝通配主机、账号密码、路径及末尾斜杠。保留 HTTPS 与本机 HTTP 行为、绑定团队和 root 核验。同步环境示例和用户手册，账号测试补来源覆盖；直接执行实际 TypeScript 来源函数的 18 项断言通过。完整账号集成测试及新候选真实登录尚待执行，不以旧验收代替。本改动未推送 GitHub。


### 14. 2026-12-01 本机双成员与 Cookie 联调

基于 `998bde1` 在全新本机数据环境完成两个普通成员的工作流创建/修改/发布、
MCP 创建/交接、拒绝身份代理和账号管理、撤权旧会话失效及新会话拒写。
GraphRAG 配套完成 A 上传/B 构图发布/A 真实工作流问答和同源图谱展示。
主站生产构建成功；46 项 Cookie/权限相关检查与 7 项 CSRF 检查为此前本次源码检查。
新增文档只记录本机观察，不声称云端已同步。技能沙盒代码与既有验收保留，本次未重新执行。
### 2026-12-01 独立团队 Docker 部署包

新增 `deploy/team`，仅用于全新独立环境，不接管华为云现行固定发布，也不分发 GraphRAG。
镜像与依赖使用固定摘要；主站从指定源码提交构建，通过全新数据库、双成员工作流和 MCP、代码节点、浏览器密码登录及重启检查后才发布至本仓库关联的 GHCR。
首次启动只监听本机，激活 root 并设置随机密码、绑定本实例新团队后再开放访问；不执行已有资源授权同步。
私有密码与安装状态只保存在被忽略的 `.env` 和 `private/`，重复初始化、已有项目数据卷及更换团队均拒绝处理。
本地安装边界检查 6 项通过；真实镜像构建及全新环境验证尚待本次发布流程执行。`images.lock.json` 的主站字段在验证和发布成功后登记，未登记前不表示已交付可安装镜像。
首轮镜像构建成功；全新Mongo初始化检查发现旧版mongo shell的`rs.status()`返回错误对象而不抛异常，初始化脚本已改为检查`ok/code`并断言初始化成功。首次验收因此停止，未发布镜像，待修正后重验。
第二轮Mongo初始化成功，插件与主站的日志枚举不接受`warn`；配置统一改用源码和插件镜像实际支持的`warning`，未绕过启动检查。
第三轮所有服务启动和root激活/绑定成功，验收脚本的测试账号不符合既有`yunshu_`前缀规则，已更正测试数据，业务账号校验规则保持原样。
第四轮13项真实HTTP业务检查全部通过（含双成员发布、代码节点42、MCP调用和拒绝越权）；浏览器脚本被首次Cookie提示遮挡，补充正常关闭提示的页面操作后重验，不强制点击或绕过认证。
第五轮root浏览器登录/刷新通过，访问账号管理时被新安装缺模型的全局引导跳转到模型页。全局模型引导对`/yunshu`跳过，让管理员可以先建账号，模型配置页及其他业务页原检查保留；这是独立团队版首次安装页面行为修正，不部署华为云。后续需重新构建并验收。
最终构建源码`66c729d66095b8a6d316f6e19e3d82af8126b534`（与本地原提交0816a3b源码树一致）在Actions46577440571全部通过：13项双成员HTTP、root和两个普通成员真实浏览器登录/刷新、账号管理页保持可用，以及主站重启后再次执行13项检查。发布标签`4.17.5-66c729d66095`，摘要`sha256:cd2cb38cdc1da8b3a44c6450c981c53e4f0ead07cafb9e913fb88ca59305cb4d`；images.lock.json已登记，匿名镜像清单可读。没有使用生产数据、迁移云端数据库、同步旧授权或修改GraphRAG。本次未验证外部模型、远程技能终端和旧版灾备恢复。
