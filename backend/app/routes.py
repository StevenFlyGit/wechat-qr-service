import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from pydantic import ValidationError
from python_multipart.exceptions import MultipartParseError
from python_multipart.multipart import parse_options_header
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from . import services as svc
from .db import session
from .errors import ApiError, invalid_request, not_found
from .models import MAX_ID
from .schemas import ContainerPage, ContainerView, CreateContainer, PublicContainer, UpdateContainer

Db = Annotated[Session, Depends(session)]
ContainerId = Annotated[int, Path(ge=1, le=MAX_ID)]


def authorize(request: Request):
    keys = request.headers.getlist("X-API-Key")
    expected = request.app.state.settings.api_key.encode()
    if len(keys) != 1 or not hmac.compare_digest(keys[0].encode(), expected):
        raise ApiError(401, "UNAUTHORIZED", "管理 API Key 缺失或无效")


def validation_fields(errors, prefix=()):
    messages = {
        "missing": "此项必填",
        "string_too_short": "请输入非空文本",
        "string_too_long": "文本超出允许长度",
        "string_type": "请输入文本",
        "extra_forbidden": "不允许提交此字段",
        "literal_error": "字段值不在允许范围内",
        "json_invalid": "JSON 格式有误",
    }
    return [
        {
            "field": ".".join(str(part) for part in (*prefix, *error["loc"])) or "body",
            "message": {"value_error": str(error.get("ctx", {}).get("error", "参数不合法"))}
            .get(error["type"], messages.get(error["type"], "参数格式或范围不合法")),
        }
        for error in errors
    ]


async def parse_body(request: Request, model):
    try:
        data = await request.json()
    except (ValueError, UnicodeError) as exc:
        raise invalid_request([{"field": "body", "message": "请提交有效的 JSON 对象"}]) from exc
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise invalid_request(validation_fields(exc.errors(), ("body",))) from exc


admin = APIRouter(prefix=svc.ADMIN_PATH, dependencies=[Depends(authorize)])
public = APIRouter(prefix=svc.PUBLIC_PATH)


@admin.post("", status_code=201, response_model=ContainerView)
async def create_container(request: Request, response: Response, db: Db):
    body = await parse_body(request, CreateContainer)

    def create():
        with request.app.state.lock:
            container = svc.create(db, body)
            return svc.admin_view(container, request.app.state.settings.public_base_url)

    result = await run_in_threadpool(create)
    response.headers["Location"] = f"{svc.ADMIN_PATH}/{result.id}"
    return result


@admin.get("", response_model=ContainerPage)
def list_containers(
    request: Request, db: Db, page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    with request.app.state.lock:
        return svc.list_page(db, page, page_size, request.app.state.settings.public_base_url)


@admin.get("/{id}", response_model=ContainerView)
def get_container(id: ContainerId, request: Request, db: Db):
    return svc.admin_view(svc.by_id(db, id), request.app.state.settings.public_base_url)


@admin.patch("/{id}", response_model=ContainerView)
async def update_container(id: ContainerId, request: Request, db: Db):
    body = await parse_body(request, UpdateContainer)

    def update():
        with request.app.state.lock:
            container = svc.by_id(db, id)
            svc.update(db, container, body.model_dump(exclude_unset=True))
            return svc.admin_view(container, request.app.state.settings.public_base_url)

    return await run_in_threadpool(update)


@admin.delete("/{id}", status_code=204)
def delete_container(id: ContainerId, request: Request, db: Db):
    with request.app.state.lock:
        svc.delete(db, svc.by_id(db, id), request.app.state.settings.data_dir)
    return Response(status_code=204)


@admin.get("/{id}/entry-qr")
def get_entry_qr(id: ContainerId, request: Request, db: Db):
    container = svc.by_id(db, id)
    return Response(
        svc.entry_png(container, request.app.state.settings.public_base_url),
        media_type="image/png",
        headers={"Content-Disposition": f'attachment; filename="entry-qr-{container.code}.png"'},
    )


class FileTooLarge(MultiPartException):
    pass


class GroupImageParser(MultiPartParser):
    # Reject a large file while parsing, before the entire part is written to disk.
    def on_part_begin(self):
        self.file_bytes = 0
        super().on_part_begin()

    def on_part_data(self, data, start, end):
        if self._current_part.file is not None:
            self.file_bytes += end - start
            if self.file_bytes > svc.MAX_BYTES:
                raise FileTooLarge("图片超过大小限制")
        super().on_part_data(data, start, end)

    async def parse(self):
        try:
            return await super().parse()
        except BaseException:
            # Starlette also closes these on MultiPartException. Close on malformed
            # boundaries and disconnects as well.
            for file in self._files_to_close_on_error:
                file.close()
            raise


async def upload_bytes(request: Request):
    content_type, _ = parse_options_header(request.headers.get("content-type"))
    if content_type != b"multipart/form-data":
        raise ApiError(415, "UNSUPPORTED_MEDIA_TYPE", "请使用 multipart/form-data 上传图片")
    try:
        form = await GroupImageParser(
            request.headers, request.stream(), max_files=1, max_fields=0,
        ).parse()
        try:
            file = form.get("file")
            if isinstance(file, UploadFile) and len(form) == 1:
                return await file.read(svc.MAX_BYTES + 1)
        finally:
            await form.close()
    except FileTooLarge as exc:
        raise svc.too_large() from exc
    except (MultiPartException, MultipartParseError):
        pass
    raise invalid_request([{"field": "body.file", "message": "请选择一个图片文件"}])


@admin.put("/{id}/qr-image", response_model=ContainerView)
async def upload_qr_image(id: ContainerId, request: Request, db: Db):
    data = await upload_bytes(request)

    def replace():
        extension = svc.validate_image(data)
        settings = request.app.state.settings
        with request.app.state.lock:
            container = svc.by_id(db, id)
            svc.replace_image(db, container, settings.data_dir, data, extension)
            return svc.admin_view(container, settings.public_base_url)

    return await run_in_threadpool(replace)


def image_response(request: Request, container):
    data, media_type = svc.read_image(request.app.state.settings.data_dir, container)
    return Response(data, media_type=media_type, headers={"X-Content-Type-Options": "nosniff"})


@admin.get("/{id}/qr-image")
def get_current_qr_image(id: ContainerId, request: Request, db: Db):
    with request.app.state.lock:
        container = svc.by_id(db, id)
        if not container.qr_image_path:
            raise ApiError(404, "QR_IMAGE_NOT_FOUND", "尚未上传微信群二维码")
        return image_response(request, container)


@public.get("/{code}", response_model=PublicContainer)
def get_public_container(code: str, db: Db):
    return svc.public_view(svc.by_code(db, code))


@public.get("/{code}/qr-image/{version}")
def get_public_qr_image(code: str, version: str, request: Request, db: Db):
    if not svc.VERSION.fullmatch(version):
        raise not_found()
    with request.app.state.lock:
        container = svc.by_code(db, code)
        view = svc.public_view(container)
        if view.qr_image_url != f"{svc.PUBLIC_PATH}/{code}/qr-image/{version}":
            raise not_found()
        return image_response(request, container)
