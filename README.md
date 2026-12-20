# 微信群活码服务

为每个微信群创建固定访问链接和入口二维码。管理员可以上传、替换群二维码，访客始终从同一入口查看当前图片。管理端和外部 Agent 调用同一套 API。

## 本地运行

需要 Python 3.11+、Node.js 20.19+ 或 22.12+。以下命令从项目根目录运行，适用于 Windows PowerShell。

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r backend/requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }

Push-Location frontend
npm ci
npm run build
Pop-Location
```

打开 `.env`，将 `MANAGEMENT_API_KEY` 设置为你自己的随机密钥，例如使用 `[guid]::NewGuid().ToString('N')` 生成。然后启动服务。

```powershell
.\venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
```

| 地址 | 用途 |
| --- | --- |
| [localhost:8000/qrcode/admin](http://localhost:8000/qrcode/admin) | 校验管理 API Key，创建容器，上传群码 |
| [localhost:8000/qrcode/docs](http://localhost:8000/qrcode/docs) | Swagger UI，加载界面资源需要能访问 CDN |
| [localhost:8000/openapi.json](http://localhost:8000/openapi.json) | 运行时 OpenAPI 契约，首选服务地址为当前访问源 |

在列表中找到容器，点击「上传群二维码」。选择从微信保存的群二维码图片，预览后点击「确认上传」。以后可在同一位置点击「替换群二维码」。分发时复制固定链接或下载详情中的入口 PNG，访客打开 H5 后可查看当前群二维码。已分发的 `/g/{code}` 链接会跳转到 `/qrcode/g/{code}`。

管理 API Key 校验通过后保存在标签页的会话存储中，刷新可继续使用。点击右上角「清除 API Key」，即可移除当前标签页保存的密钥并退出管理。

配置环境变量或根目录的 `.env`，同名环境变量优先。

| 变量 | 说明 |
| --- | --- |
| `MANAGEMENT_API_KEY` | 必填。管理接口通过 `X-API-Key` 校验 |
| `PUBLIC_BASE_URL` | 固定入口的基础地址，默认 `http://localhost:8000`。改变此值会改变生成的入口链接 |
| `DATA_DIR` | 数据目录，默认项目根目录的 `data`。备份时一起保留 `app.db` 和 `uploads/` |

## 开发和测试

后端继续使用上述启动命令。前端热更新在另一终端的 `frontend` 目录运行 `npm run dev`，从 Vite 输出的 `/qrcode/` 入口进入管理页。Vite 将 `/api/` 请求代理到本地 8000 端口。完整运行时由 FastAPI 提供 `frontend/dist`。

```powershell
.\venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
.\venv\Scripts\python.exe -m pytest backend/tests -q
```

自动化测试使用临时 SQLite 和上传目录。以独立 HTTP 客户端接入时，参照 [API_USAGE.md](api/API_USAGE.md) 安装 `requests`、设置客户端环境变量并运行示例。管理请求发送 `X-API-Key`，公开请求可以直接访问。

## 验收

验收使用可解码的测试二维码和隔离的临时数据。

| PRD 验收项 | 验证结果 |
| --- | --- |
| AC-01 至 AC-03 | 验证了必填项和超长输入、同名容器的独立身份、无图状态与分页 |
| AC-04 至 AC-08 | 浏览器验证了上传预览、固定入口下载、更换图片和重新加载，测试解码核对了入口 URL，非法图片保留旧图 |
| AC-09 至 AC-10 | 注入文件写入和数据库提交失败，并发送两次并发上传，验证了数据库引用和当前图片一致 |
| AC-11 至 AC-14 | 验证了停用、重新启用、删除确认、访问撤销和管理接口鉴权 |
| AC-15 至 AC-16 | 运行了 API 使用说明中的 Python 示例并补测更新、删除。停止并重新启动服务后，容器、图片和入口仍可读取 |
| AC-17 至 AC-18 | Swagger UI 实测通过鉴权、文件上传与入口 PNG 请求。运行时契约与静态契约的业务定义一致，构建后仅启动 FastAPI 即可操作管理端、访问 H5 深层链接并调用 API |
| AC-19 至 AC-20 | 在 360px Chrome 视口验证了 H5 状态和图片失败重试。API 拒绝旧图、停用图、已删除图片及直接访问上传路径 |

微信真机长按识别和远程 Agent 访问未验证。默认服务只在本机环回地址监听，手机不能直接访问 PC 的 `localhost`。
