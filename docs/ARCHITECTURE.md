# 微信群活码服务 — 技术架构（简化版）

- 版本：v1.0，2026-12-17
- 依据：PRD v1.0、OpenAPI v1.0.0
- 场景：团队内部少量使用，低并发，先跑通核心流程。
- 原则：单机、单进程、一个数据库文件、一个图片目录；不为未来需求提前增加复杂度。

## 1. 整体架构

```mermaid
flowchart TD
    A["React 管理端"] --> B["FastAPI RESTful API"]
    C["React H5 展示端"] --> B
    D["外部 Agent"] --> B
    B --> E["SQLite：容器信息"]
    B --> F["本地文件：微信群二维码"]
```

前端与 Agent 使用同一套接口。完成 React 构建后，FastAPI 同时提供 API、前端页面和静态资源，只需启动一个 Python Web 服务。开发联调时可额外启动 Vite。

| 层级 | 技术 | 作用 |
| --- | --- | --- |
| 前端 | React + TypeScript + Vite | 管理页与 H5 展示页 |
| UI 与路由 | Ant Design、React Router | 管理界面、页面导航 |
| HTTP 请求 | Axios | 请求同一套业务 API |
| 后端 | FastAPI + Pydantic + Uvicorn | HTTP 接口、数据校验与 Web 服务 |
| 数据 | SQLite + SQLAlchemy | 容器持久化 |
| 图片 | 本地文件 + Pillow + qrcode | 校验上传图片、生成固定入口二维码 |
| Agent | RESTful API + OpenAPI 3.1 | 调用现有业务接口，不新增服务 |

**不引入：** Redis、业务缓存、消息队列、分布式架构、微服务、额外中间件、任务调度系统、集群及对象存储。不做部署设计、性能压测或高并发优化。

## 2. 项目结构

```text
wechat-qr-service/
├── frontend/
│   ├── src/
│   │   ├── pages/          # 管理列表、容器详情、H5
│   │   ├── components/     # 必要时提取复用组件
│   │   ├── api.ts          # HTTP 请求封装
│   │   ├── types.ts        # 接口数据类型
│   │   └── App.tsx         # 路由和页面入口
│   ├── package.json
│   └── vite.config.ts
├── backend/
│   ├── app/
│   │   ├── main.py         # 应用入口、静态资源、页面路由
│   │   ├── config.py       # 环境配置
│   │   ├── db.py           # SQLite 连接、表初始化
│   │   ├── models.py       # SQLAlchemy 数据模型
│   │   ├── schemas.py      # Pydantic 输入输出模型
│   │   ├── routes.py       # 管理与公开 API、API Key 校验
│   │   └── services.py     # 容器、图片以及入口二维码业务逻辑
│   ├── tests/              # 核心接口及业务测试
│   └── requirements.txt
├── data/
│   ├── app.db
│   └── uploads/
├── api/
│   ├── openapi.yaml
│   └── API_USAGE.md
├── docs/
│   ├── PRD.md
│   └── ARCHITECTURE.md
├── .env.example
├── .gitignore
└── README.md
```

初期不再拆分独立的 repository、domain、infra 等层，也不建立复杂的抽象接口。只有文件明显变大或职责混乱时才拆分。结构与早期 PRD 的推荐目录相比已简化，业务功能和接口契约保持不变。

## 3. 页面与接口

| 页面 | 路径 | 功能 |
| --- | --- | --- |
| 管理列表 | /qrcode/admin | 创建、查询、停用、删除、复制固定入口 |
| 容器详情 | /qrcode/admin/containers/:id | 编辑信息、上传/替换群码、预览、下载入口 PNG |
| H5 展示 | /qrcode/g/:code | 展示标题、简介及当前群码；处理未上传、停用、不存在 |

React 管理端与外部 Agent 调用受保护的管理 API；H5 调用两个无密钥的公开 API。所有 10 个业务接口及字段以 `api/openapi.yaml` 为准，不再增加额外服务或业务接口。

前端只需要组件状态和少量应用内共享状态；不必引入 Redux 等状态管理框架。受保护的图片使用携带 API Key 的 blob 请求，预览结束后释放对象 URL；公开图片正常以 img 展示。

## 4. 数据存储

仅使用一张 `qr_container` 表和本地图片目录。表保存 id、code、name、title、description、status、qr_image_path、qr_updated_at、created_at、updated_at、deleted_at。code 是不可修改的小写 UUID v4。

```text
data/
  app.db
  uploads/
    c2c58e79-50c8-48a2-936c-d891238c8f54/
      a8f13c0e7e7c4bd19460fe200be29438.png
```

- 路径相对 data 目录；每次成功上传生成 32 位随机十六进制图片版本，按实际解码格式决定扩展名。
- 不保存历史二维码，不存储入口 PNG；固定入口 PNG 根据 public_url 按需生成。
- 启动时创建缺失目录及初始表，不覆盖现有数据库。
- 删除仅保留必要的墓碑标记，当前图片引用清空，旧 code 不复用。数据库与 uploads 目录一起备份；实际数据、密钥不提交 Git。
- uploads 不作为公开静态目录挂载；通过 API 按容器状态和版本读取图片。

## 5. 三条核心业务流程

**创建容器：** 提交名称等信息 → 校验 → 生成 UUID code → 写入 SQLite → 返回 id、code、public_url → 按需生成入口 PNG。

**上传/替换群码：** 校验实际图片格式（PNG/JPEG/WEBP）、大小（最大 5 MiB）、尺寸（宽高最大 4096 像素） → 保存新图片 → 提交数据库当前引用 → 成功后删除旧图。写入或提交失败时保留旧图、清理未提交的新文件。旧文件清理失败只记录技术错误，不回滚已完成的业务操作。

**用户查看：** 扫描固定入口 → 访问 /qrcode/g/:code → 公开 API 查询 SQLite → active 且有图片时返回当前版本地址 → 图片 API 再检查状态、版本及文件 → H5 展示原图。未上传、停用或不存在时显示对应提示。

团队低并发场景只运行一个 Uvicorn worker。SQLite 写入使用短事务；同一进程内用一个普通锁保护上传替换、停用、删除和图片读取涉及的文件引用操作，避免偶发误删。文件最大 5 MiB，可在锁内读取当前完整字节后释放锁再返回，避免流式读取期间旧图被删除。不需要分布式锁、队列或复杂事务协调。

不新增缓存系统：按接口契约返回简单的 `Cache-Control: no-store` 响应头，使页面刷新后读取最新数据。已打开页面不要求实时刷新。

## 6. 最少的配置与安全约束

| 配置 | 本地默认或来源 |
| --- | --- |
| MANAGEMENT_API_KEY | 必须由操作者设置；无密钥时启动报错，不允许匿名管理 |
| PUBLIC_BASE_URL | http://localhost:8000 |
| DATA_DIR | 项目根目录下 data/ |

- 管理 API 通过 FastAPI 路由依赖校验 X-API-Key；无需登录页、账号、服务端会话或额外鉴权中间件。管理端校验成功后使用标签页会话存储，支持刷新后继续使用及手动清除。公开页面无需密钥。
- 路由统一校验参数并返回接口契约中的 JSON 错误，不泄露密钥、堆栈或绝对路径。使用内置异常处理器即可。
- 公开链接按配置地址生成，不信任客户端 Host 头。若未来更换公开域名，已分发的入口可能不再可用。
- 本地服务默认只监听环回地址；团队其他设备或外部 Agent 访问时需要实际可达的地址及可信网络。公网部署不属于本期任务。

## 7. 本地运行与验收

开发阶段：安装前后端依赖 → 配置环境变量 → 启动 FastAPI 与 Vite，Vite 将 /api 请求代理到后端。

完整运行：在 frontend 执行 npm run build → FastAPI 提供 frontend/dist 的静态资源 → 从项目根目录启动（示例：`python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --workers 1`）。开发时若需要热加载可另设 --reload。具体依赖版本与初始化命令由实现阶段记录到 README。

页面路由仅为 /qrcode/admin、/qrcode/admin/...、/qrcode/g/... 提供 SPA 入口回退，不能把不存在的 /api 路由返回成 HTML 成功响应。运行时 /qrcode/docs 和 /openapi.json 与静态契约语义一致。

完成下列基础闭环即可达到本期架构目标：

1. 创建多个容器并生成不同固定入口。
2. 上传、替换群码，原入口不变，新访问得到最新图。
3. 停用、启用、删除后展示行为正确，非法上传不损坏当前图。
4. 重启后 SQLite 数据与图片仍在，已构建前端可由一个 Python 服务访问。
5. 无需依赖 Web UI，使用 API 示例完成 Agent 核心调用；管理接口拒绝无效密钥。

以 PRD 的验收清单作为正式验收依据。本文件仅为简化架构说明，尚未实现或启动实际服务。
