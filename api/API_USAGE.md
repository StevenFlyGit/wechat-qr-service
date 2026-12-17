# 微信群活码服务 API 使用说明

- 对应 PRD v1.0 / OpenAPI v1.0.0。
- 接口契约：项目内 `api/openapi.yaml`。
- 当前阶段仅完成设计，下面的命令需等后端实现、配置管理密钥并启动服务后才能运行；示例不代表已经上线。

## 1. Agent 接入方式

将 OpenAPI 3.1 文件交给支持该规范的 Agent 平台，或由 Agent 的 HTTP 工具按契约发起请求。平台需要具有访问实际服务地址的网络能力，并能注入管理密钥。JSON 请求、multipart 文件上传以及图片二进制下载是否可用，取决于所选择的 Agent 平台。

### 1.1 环境变量

| 变量 | 说明 |
| --- | --- |
| CLIENT_BASE_URL | Agent 能访问的 FastAPI 服务地址，本地示例 http://localhost:8000 |
| MANAGEMENT_API_KEY | 与后端配置一致的管理 API Key；从安全配置注入 |
| GROUP_QR_FILE | 用户有权上传的本地群二维码文件路径，仅供客户端读取 |

后端 `PUBLIC_BASE_URL` 决定生成的固定 H5 链接，不一定等于 Agent 访问 API 的 CLIENT_BASE_URL。远程 Agent 无法借助自己的 localhost 自动访问你的个人电脑；本期不部署公开服务。

## 2. 操作清单

| 操作 ID | 请求 | 备注 |
| --- | --- | --- |
| create_container | POST /api/v1/containers | 创建并返回 ID、code、public_url |
| list_containers | GET /api/v1/containers | 分页；同名不代表同一容器 |
| get_container | GET /api/v1/containers/{id} | 查询详情、固定入口地址 |
| update_container | PATCH /api/v1/containers/{id} | 修改信息或状态 |
| delete_container | DELETE /api/v1/containers/{id} | 不可恢复，需得到明确授权 |
| upload_qr_image | PUT /api/v1/containers/{id}/qr-image | multipart/form-data，file |
| get_current_qr_image | GET /api/v1/containers/{id}/qr-image | 受保护的群二维码原图 |
| get_entry_qr | GET /api/v1/containers/{id}/entry-qr | 受保护的固定入口 PNG |
| get_public_container | GET /api/v1/public/containers/{code} | 无密钥，供 H5 使用 |
| get_public_qr_image | GET /api/v1/public/containers/{code}/qr-image/{version} | H5 获取当前版本图片 |

前八个管理操作都必须设置 `X-API-Key` 请求头，后两个公开操作不需要密钥。get_container 已包含 public_url，因此没有额外的 get_public_url HTTP 接口。

## 3. Python 调用示例

适合本地 Python 客户端，也可以作为 Coding Agent 封装 HTTP 工具的参考。需要安装 requests，配置上述环境变量，并使用当前业务群的真实图片文件。示例会创建新容器并上传图片，不会自动删除或停用任何容器。

```python
import os
from pathlib import Path
from urllib.parse import urljoin

import requests

base = os.environ.get("CLIENT_BASE_URL", "http://localhost:8000").rstrip("/")
key = os.environ["MANAGEMENT_API_KEY"]
image_path = Path(os.environ["GROUP_QR_FILE"])
if not image_path.is_file():
    raise SystemExit("找不到待上传图片")
if not 0 < image_path.stat().st_size <= 5 * 1024 * 1024:
    raise SystemExit("图片大小必须在 1 字节至 5 MiB 之间")

admin = requests.Session()
admin.headers["X-API-Key"] = key
public = requests.Session()  # 独立会话，绝不携带管理密钥


def checked(response):
    if 300 <= response.status_code < 400:
        raise RuntimeError(f"Unexpected redirect: {response.status_code}")
    if not 200 <= response.status_code < 300:
        try:
            error = response.json()["error"]
            raise RuntimeError(f"{response.status_code}: {error['code']} - {error['message']}")
        except (ValueError, KeyError, TypeError):
            response.raise_for_status()
    return response


# 1. 创建容器；若创建超时，应先查询列表核对，避免重复创建。
created = checked(admin.post(
    f"{base}/api/v1/containers",
    json={"name": "AI 机器人交流群", "description": "欢迎机器人开发者交流"},
    timeout=15,
    allow_redirects=False,
)).json()
container_id = created["id"]
code = created["code"]
entry_url = created["public_url"]
print("容器 ID:", container_id)
print("固定入口:", entry_url)

# 2. 上传真实微信群二维码。requests 自动生成 multipart 边界。
with image_path.open("rb") as f:
    updated = checked(admin.put(
        f"{base}/api/v1/containers/{container_id}/qr-image",
        files={"file": (image_path.name, f, "application/octet-stream")},
        timeout=30,
        allow_redirects=False,
    )).json()
assert updated["has_qr_image"] is True
assert updated["public_url"] == entry_url

# 3. 无密钥查询公开展示信息。
shown = checked(public.get(
    f"{base}/api/v1/public/containers/{code}",
    timeout=15,
    allow_redirects=False,
)).json()
assert shown["display_state"] == "available"
assert shown["qr_image_url"] is not None

# 4. 下载固定入口二维码（不是微信群二维码）。
entry = checked(admin.get(
    f"{base}/api/v1/containers/{container_id}/entry-qr",
    timeout=15,
    allow_redirects=False,
))
assert entry.headers.get("Content-Type", "").split(";")[0] == "image/png"
Path("entry-qr.png").write_bytes(entry.content)

# 5. 读取访客当前可见的群码。
image_url = urljoin(base + "/", shown["qr_image_url"])
group = checked(public.get(image_url, timeout=15, allow_redirects=False))
assert group.headers.get("Content-Type", "").split(";")[0] in {
    "image/png", "image/jpeg", "image/webp"
}
print("上传成功，入口二维码已保存至 entry-qr.png")
```

说明：本期不提供创建幂等键，故不要为 POST 自动配置重试。上传超时后也应先查询详情核对 qr_updated_at。示例中的 public_url 可能含 localhost；正式使用前需要配置实际可访问的固定入口地址。

## 4. 更新与状态操作

以下 curl 示例适用于 Bash；使用之前已确认的容器 ID。所有命令均假定服务已经启动、Client 环境变量已安全配置。

```bash
API="${CLIENT_BASE_URL:-http://localhost:8000}/api/v1"
ID=1   # 替换为实际已确认的容器 ID

# 修改展示标题、简介
curl -fsS -X PATCH "$API/containers/$ID" \
  -H "X-API-Key: $MANAGEMENT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"title":"机器人开发者交流群","description":"欢迎加入交流"}'

# 替换当前群二维码；固定入口 URL 保持不变
curl -fsS -X PUT "$API/containers/$ID/qr-image" \
  -H "X-API-Key: $MANAGEMENT_API_KEY" \
  -F "file=@$GROUP_QR_FILE"

# 停用
curl -fsS -X PATCH "$API/containers/$ID" \
  -H "X-API-Key: $MANAGEMENT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"status":"disabled"}'

# 重新启用
curl -fsS -X PATCH "$API/containers/$ID" \
  -H "X-API-Key: $MANAGEMENT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"status":"active"}'

# 下载入口二维码
curl -fsS "$API/containers/$ID/entry-qr" \
  -H "X-API-Key: $MANAGEMENT_API_KEY" \
  --output entry-qr.png
```

不要在未确认容器身份和用户删除意图时调用 DELETE。删除不可恢复，成功时 HTTP 204 无响应体。

## 5. 错误码

| HTTP | error.code | 客户端处理 |
| --- | --- | --- |
| 401 | UNAUTHORIZED | 检查请求头密钥；不得退回无鉴权调用 |
| 404 | NOT_FOUND | 判断资源不存在、已删除或不可公开读取 |
| 404 | QR_IMAGE_NOT_FOUND | 管理端提示尚未上传群码 |
| 413 | IMAGE_TOO_LARGE | 重新选择不超过 5 MiB 的图片 |
| 415 | UNSUPPORTED_MEDIA_TYPE | 按契约选择 PNG、JPEG、WEBP 及 multipart 请求 |
| 422 | VALIDATION_ERROR | 根据 fields 修正参数 |
| 422 | INVALID_IMAGE | 重新选择可完整解码的有效图片 |
| 422 | IMAGE_DIMENSIONS_EXCEEDED | 选择宽高均不超过 4096 像素的图片，保持扫码清晰 |
| 500 | STORAGE_ERROR | 保留旧图；核对状态后重试 |
| 500 | INTERNAL_ERROR | 提示服务异常；核对操作结果后决定是否重试 |

## 6. 设计阶段校验与后续验收

- 契约需在后端实现时与 FastAPI 运行时 `/openapi.json` 进行语义对照，不能只依赖自动生成文档。
- 后续集成测试应验证：更新图片后公开 URL 不变、旧版本图片地址拒绝访问、停用不公开图片、启用恢复、无密钥管理请求返回 401、非法上传不会破坏当前图片。
- Swagger UI/Agent 是否能实际上传和下载文件，需要在后端运行并选择具体 Agent 工具后实测。
- 不将包含群码的真实图片、API Key 或业务数据库提交到 Git。
