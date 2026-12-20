# 微信群活码服务 — 数据库设计与开发计划（MVP）

- 版本：v1.0，2026-12-17
- 依据：PRD.md v1.0、api/openapi.yaml v1.0.0、api/API_USAGE.md、ARCHITECTURE.md（简化版）
- 目标：让 Coding Agent 按确定的需求一次实现最小可运行的 React + FastAPI Web 服务。
- 场景：团队少量使用，一台机器、一个 Python 服务、SQLite + 本地图片，不引入新基础设施。

## 1. 数据库设计（仅一张表）

数据库文件：`data/app.db`。表名：`qr_container`。

| 字段 | SQLite 类型 | 用途及约束 |
| --- | --- | --- |
| id | INTEGER | 自增主键，正整数 |
| code | TEXT | 服务端生成的小写 UUID v4，全局唯一、不可修改、不复用 |
| name | TEXT | 管理名称，去首尾空白后 1–100 字符，允许重名 |
| title | TEXT | 公开标题，同样为 1–100 字符；创建时省略则使用 name |
| description | TEXT | 纯文本简介，最多 500 字符，默认空字符串 |
| status | TEXT | active / disabled，默认 active |
| qr_image_path | TEXT | 可空，当前图片相对 data 目录的路径 |
| qr_updated_at | TEXT | 可空，最后一次成功上传时间 |
| created_at | TEXT | 创建时间 |
| updated_at | TEXT | 最后一次有效修改时间 |
| deleted_at | TEXT | 可空，软删除标记；删除业务上不可恢复 |

SQLite 用 TEXT 保存 ISO 8601 UTC 时间，以 Z 结尾；统一由后端生成并输出，便于直接满足 API 契约。建议固定毫秒精度，避免排序歧义。无需为 SQLite 创建独立服务器。

### 建表参考 SQL

以下 DDL 是数据库模型的参考；开发时使用 SQLAlchemy 定义等价模型，并在启动时执行 create_all 初始化缺失表。不要维护两套独立建表逻辑，不清空已存在的数据。

```sql
CREATE TABLE IF NOT EXISTS qr_container (
    id INTEGER PRIMARY KEY AUTOINCREMENT
        CHECK (id BETWEEN 1 AND 9007199254740991),
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 100),
    title TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 100),
    description TEXT NOT NULL DEFAULT ''
        CHECK (length(description) <= 500),
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'disabled')),
    qr_image_path TEXT,
    qr_updated_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT,
    CHECK (
        (qr_image_path IS NULL AND qr_updated_at IS NULL)
        OR (qr_image_path IS NOT NULL AND qr_updated_at IS NOT NULL)
    ),
    CHECK (deleted_at IS NULL OR qr_image_path IS NULL)
);
```

- 初期使用主键和 code 唯一约束自带的索引即可，不建立额外查询优化。
- 所有管理端列表及详情、公开读取均排除 deleted_at 非空的记录；按 created_at DESC、id DESC 分页。
- 应用层负责 UUID、Unicode 空白规范化、字段长度、时间格式、路径安全等完整校验；不允许 PATCH 修改 id、code 等只读字段。
- 不建立账号表、群码历史表、访问记录表。初期无需引入数据库迁移框架；以后变更表结构时另行处理，不用 create_all 假装做迁移。
- 根据存储引用动态计算公开 URL、入口 PNG 地址、是否有群码、display_state 等 API 字段，不额外存进数据库。

## 2. 本地文件设计

```text
data/
├── app.db
└── uploads/
    └── c2c58e79-50c8-48a2-936c-d891238c8f54/
        └── a8f13c0e7e7c4bd19460fe200be29438.png
```

qr_image_path 示例：`uploads/c2c58e79-50c8-48a2-936c-d891238c8f54/a8f13c0e7e7c4bd19460fe200be29438.png`。

每次成功上传生成 uuid4().hex 格式的 32 位小写版本 ID，不使用客户端文件名；扩展名根据实际图片格式确定。PNG、JPEG、WEBP 原比例保存。最大 5 MiB，最大尺寸 4096×4096。使用 Pillow 检查实际格式和完整解码，拒绝异常文件；无需检测微信二维码是否过期。

**替换流程：**

1. 校验新图，确认容器未删除；上传可以用于 active 或 disabled 容器。
2. 在上传目录内写入新图（唯一文件名），写入完成前不修改数据库。
3. 在 SQLite 短事务中更新 qr_image_path、qr_updated_at、updated_at 并提交，然后删除旧文件。
4. 写入或提交失败：清理未提交的新文件，原二维码仍有效。旧图清理失败只记录错误，不回滚成功操作。异常退出可能留下孤立文件，本期允许人工清理。
5. 单 worker 以内使用简单进程内锁保护涉及当前文件引用的替换、停用、删除和读取；读取当前文件时在锁内获取完整字节，避免误删或读到错误版本。所有涉及同一记录的写操作使用短事务。

**访问及删除：**

- 入口 PNG 不落盘，根据固定 public_url 按需生成。
- H5 只能通过公开图片 API 访问 active、未删除且版本与当前图片一致的文件；uploads 目录不公开挂载。
- 停用保留图片，重新启用恢复展示。删除设置 deleted_at，清空当前图片路径及对应时间字段（已删除记录不再返回），提交后移除旧文件；墓碑保留 code 以保证不复用。
- 读取资源时校验规范化路径在指定 uploads 根目录之内，禁止路径穿越；实际引用存在但文件丢失或无法读取返回存储错误。
- API 响应按既定契约设置 Cache-Control: no-store；不增加缓存设施。保存过的旧二维码图片不能被远程撤回。

## 3. 开发任务（按顺序完成，不扩张范围）

### T1 — 初始化项目与配置

- [ ] 按简化 ARCHITECTURE.md 创建前后端目录；将五份设计/接口文件放入项目相应目录，本文放入 docs。
- [ ] 创建 Python 环境及依赖清单：FastAPI、Uvicorn、Pydantic、SQLAlchemy、python-multipart、Pillow、qrcode 和测试所需依赖。
- [ ] 初始化 React + TypeScript + Vite、Ant Design、React Router、Axios；前端接口请求统一使用相对路径，Vite 开发代理到 API。
- [ ] 创建 config.py、db.py、models.py、schemas.py、main.py；通过配置读取 MANAGEMENT_API_KEY、PUBLIC_BASE_URL、DATA_DIR。
- [ ] 应用启动时初始化数据库和图片目录；缺密钥时不允许匿名管理，启动给出安全的配置提示。
- [ ] .gitignore 排除 .env、真实业务数据、上传图片、虚拟环境、node_modules 等；保留 .env.example 和依赖版本记录。

完成标准：FastAPI 可以本地启动，SQLite 新表初始化成功，重复启动不覆盖数据；React 开发服务和构建正常。

### T2 — 实现后端容器管理和固定入口

- [ ] 实现 5 个管理 CRUD 接口：创建、分页列表、详情、PATCH、删除。
- [ ] 创建自动生成不可变 code；title 省略时取 name；修改字段采用部分更新，显式 null 或空 PATCH 对象拒绝。
- [ ] 默认 active；PATCH 支持停用与重新启用。删除采用墓碑并排除已删除记录。
- [ ] public_url 使用受信任的 PUBLIC_BASE_URL 配置及 code 拼出，不使用任意 Host 请求头；固定入口二维码编码此 URL，返回 PNG。
- [ ] 管理端 API 统一用 FastAPI 路由依赖校验 X-API-Key；无效密钥返回 401。JSON 错误结构、状态码严格匹配接口契约，204 无响应体。
- [ ] 编写容器、校验、鉴权、固定入口测试。暂不需要前端即可调用 API 验证。

完成标准：合法密钥可以创建两个不同入口的容器、读取、修改状态和删除；无效密钥被拒绝；原 code 和 URL 不随字段修改变化。

### T3 — 实现群码上传与公开展示 API

- [ ] 实现 PUT 群码上传和 GET 管理图片接口（图片二进制响应）。
- [ ] 按第 2 节处理验证、写入、替换、清理；拒绝非法文件、重复文件部分、超限文件。
- [ ] 实现公开容器详情和公开版本化图片接口；不要求密钥，不泄露内部 ID、名称、文件路径。
- [ ] 根据状态返回 available / empty / disabled；已删除、不存在或非法公开 code 返回 404。公开图片停用、失效版本、不存在统一返回 404。
- [ ] 对所有业务响应按契约设置 no-store，画像、扫码次数、缓存、群码历史一律不做。
- [ ] 提供 /qrcode/docs 和 /openapi.json，保持其语义与静态 OpenAPI 契约一致。实现可选择加载既有契约作为 FastAPI schema，避免重复维护；必须测试运行中实际接口是否遵循契约。
- [ ] 增加上传失败恢复、并发替换基本一致性、状态及公开图片访问测试（不进行压力测试）。

完成标准：后端的 10 个业务 API 全部可独立调用；上传、替换、停用、启用、删除及空状态通过核心测试；新图失败不破坏旧图。

### T4 — 实现 React 管理端与 H5

- [ ] /qrcode/admin：容器列表、分页、创建弹窗、复制固定链接、下载固定入口 PNG、状态操作、带明确确认的删除。
- [ ] /qrcode/admin/containers/:id：编辑信息、当前群码预览、上传/替换、入口二维码预览及下载、打开 H5。
- [ ] /qrcode/g/:code：移动端优先，显示标题、描述、原比例群码及长按识别提示；包含未上传、停用、不存在、加载失败提示。
- [ ] 管理端提供 API Key 校验输入，校验通过后用标签页会话存储支持刷新和手动清除。不开发账户登录页，不长期保存密钥，不拼入图片 URL。受保护图片使用 blob 请求，前端及时释放对象 URL。
- [ ] 区分固定入口二维码与微信群二维码，上传失败不假报成功，操作进行时避免重复提交。
- [ ] 不引入复杂全局状态管理、主题体系、统计图表或多余页面。

完成标准：可以全程通过界面操作，H5 在手机宽度下可读；Web 管理端与 Agent 调用同一个后端，不复制业务逻辑。

### T5 — 完整运行、Agent 联调与验收

- [ ] React 构建后由 FastAPI 提供静态文件及 SPA 页面回退，避免把 API 404 变成 HTML 200。
- [ ] 写清 README：本地依赖安装、环境配置、构建、启动及测试命令。
- [ ] 验证从项目根目录启动单 worker 的完整 Web 服务；不额外运行 Node 服务、数据库服务器或其他基础设施。
- [ ] 使用 api/API_USAGE.md 中的 Python 或 curl 示例执行完整 API 调用（模拟 Agent，无需专门平台）。
- [ ] 按 PRD 的 AC-01 至 AC-20 核心验收清单进行验证，并记录结果。用临时数据库和上传目录跑自动化测试，不污染真实团队数据。
- [ ] 真实手机微信长按识别及远程 Agent 访问仅在具备可达网络与测试条件时执行；未验证的部分如实记录，不声称已通过。
- [ ] 整理测试结果及已知限制；本期不做公开部署。

完成标准：一套可启动、可持久化、可人工管理、可公开展示、可通过标准 API 调用的完整 Python Web 应用。

## 4. Coding Agent 执行规则

1. 以 PRD 为业务边界、OpenAPI 为接口契约、本简化架构及开发计划为实现约束；存在冲突时指出具体冲突，先修正规范再改代码。
2. 按 T1 → T5 顺序推进。每一阶段先验证再开始下一阶段；产出可运行代码及实际测试结果，不只输出设计方案、伪代码或成功宣称。
3. 尽量使用现有技术栈和简短代码，不做过度抽象。不开发账号、访问统计、二维码历史、MCP、缓存、消息队列、微服务、分布式组件，也不负责部署。
4. SQLite + 本地文件是真实持久化；不得以纯内存、假 API 或前端静态演示替代最终功能。保留失败处理和鉴权；不硬编码密钥。
5. 新增需求或变更接口需要明确记录，不擅自扩大范围。

### 推荐启动指令（供 Coding Agent 使用）

> 阅读 docs/PRD.md、docs/ARCHITECTURE.md、docs/DEVELOPMENT_PLAN.md、api/openapi.yaml 和 api/API_USAGE.md。按照 DEVELOPMENT_PLAN.md 中的 T1–T5 分阶段实现微信群活码服务 MVP。保持 React + FastAPI + SQLite + 本地图片存储、单进程轻量架构。先实现后端 API 并逐阶段测试，再实现前端并完成完整业务联调。不要自行增加功能、缓存、基础设施或部署环节。最终交付实际可运行的完整项目、README 和测试结果；按 PRD 验收清单说明已通过与未验证事项。

---

当前阶段仅完成实施计划与建表设计。DDL 已作为参考设计，应用代码、真实 API、前端及端到端验收留到下一阶段，不将设计文档视为功能已实现。
