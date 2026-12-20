import logging
import re
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path, PurePosixPath
from uuid import uuid4

import qrcode
from PIL import Image, UnidentifiedImageError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import FRONTEND_PREFIX
from .errors import ApiError, not_found, storage_error
from .models import Container
from .schemas import ContainerPage, ContainerView, CreateContainer, PublicContainer

ADMIN_PATH = "/api/v1/containers"
PUBLIC_PATH = "/api/v1/public/containers"
CODE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
VERSION = re.compile(r"[0-9a-f]{32}")
MAX_BYTES = 5 * 1024 * 1024
MAX_DIMENSION = 4096
FORMATS = {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp"}
MIME_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp"}
logger = logging.getLogger(__name__)


def now():
    return datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def public_url(container: Container, base_url: str):
    return f"{base_url}{FRONTEND_PREFIX}/g/{container.code}"


def admin_view(container: Container, base_url: str):
    path = f"{ADMIN_PATH}/{container.id}"
    return ContainerView(
        id=container.id, code=container.code, name=container.name, title=container.title,
        description=container.description, status=container.status,
        has_qr_image=bool(container.qr_image_path), qr_updated_at=container.qr_updated_at,
        current_qr_image_url=f"{path}/qr-image" if container.qr_image_path else None,
        public_url=public_url(container, base_url), entry_qr_url=f"{path}/entry-qr",
        created_at=container.created_at, updated_at=container.updated_at,
    )


def public_view(container: Container):
    state = "disabled"
    image_url = None
    if container.status == "active":
        state = "empty"
        if container.qr_image_path:
            state = "available"
            version = PurePosixPath(container.qr_image_path).stem
            image_url = f"{PUBLIC_PATH}/{container.code}/qr-image/{version}"
    return PublicContainer(
        code=container.code, title=container.title, description=container.description,
        status=container.status, display_state=state, qr_image_url=image_url,
        qr_updated_at=container.qr_updated_at if image_url else None,
    )


def undeleted_rows():
    return select(Container).where(Container.deleted_at.is_(None))


def by_id(db: Session, id: int):
    container = db.scalar(undeleted_rows().where(Container.id == id))
    if container is None:
        raise not_found()
    return container


def by_code(db: Session, code: str):
    if not CODE.fullmatch(code):
        raise not_found()
    container = db.scalar(undeleted_rows().where(Container.code == code))
    if container is None:
        raise not_found()
    return container


def create(db: Session, body: CreateContainer):
    code = str(uuid4())
    while db.scalar(select(Container.id).where(Container.code == code)) is not None:
        code = str(uuid4())
    stamp = now()
    container = Container(
        code=code, name=body.name, title=body.title or body.name, description=body.description,
        status="active", created_at=stamp, updated_at=stamp,
    )
    db.add(container)
    db.commit()
    return container


def list_page(db: Session, page: int, page_size: int, base_url: str):
    total = db.scalar(select(func.count(Container.id)).where(Container.deleted_at.is_(None)))
    offset = (page - 1) * page_size
    items = []
    if offset < total:
        rows = db.scalars(undeleted_rows().order_by(Container.created_at.desc(), Container.id.desc())
                         .offset(offset).limit(page_size))
        items = [admin_view(row, base_url) for row in rows]
    return ContainerPage(items=items, page=page, page_size=page_size, total=total)


def update(db: Session, container: Container, values: dict):
    changed = {field: value for field, value in values.items() if getattr(container, field) != value}
    if changed:
        for field, value in changed.items():
            setattr(container, field, value)
        container.updated_at = now()
        db.commit()


def entry_png(container: Container, base_url: str):
    output = BytesIO()
    qrcode.make(public_url(container, base_url), box_size=8, border=4).save(output, format="PNG")
    return output.getvalue()


def unsupported_image():
    return ApiError(415, "UNSUPPORTED_MEDIA_TYPE", "仅支持 PNG、JPEG 和 WEBP 格式的图片")


def invalid_image():
    return ApiError(422, "INVALID_IMAGE", "图片为空或无法完整解码")


def too_large():
    return ApiError(413, "IMAGE_TOO_LARGE", "图片大小不能超过 5 MiB")


def dimensions_exceeded():
    return ApiError(422, "IMAGE_DIMENSIONS_EXCEEDED", "图片宽高均不得超过 4096 像素")


def validate_image(data: bytes):
    if len(data) > MAX_BYTES:
        raise too_large()
    if not data:
        raise invalid_image()
    if not (data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8")) or
            (data.startswith(b"RIFF") and data[8:12] == b"WEBP")):
        raise unsupported_image()
    try:
        with Image.open(BytesIO(data), formats=list(FORMATS)) as image:
            extension = FORMATS[image.format]
            if max(image.size) > MAX_DIMENSION:
                raise dimensions_exceeded()
            image.verify()
        with Image.open(BytesIO(data), formats=list(FORMATS)) as image:
            for frame in range(getattr(image, "n_frames", 1)):
                image.seek(frame)
                if max(image.size) > MAX_DIMENSION:
                    raise dimensions_exceeded()
                image.load()
    except Image.DecompressionBombError as exc:
        raise dimensions_exceeded() from exc
    except (UnidentifiedImageError, OSError, ValueError, EOFError, SyntaxError) as exc:
        raise invalid_image() from exc
    return extension


def image_path(data_dir: Path, container: Container, reference: str):
    relative = PurePosixPath(reference)
    if (relative.parts != ("uploads", container.code, relative.name) or
            not VERSION.fullmatch(relative.stem) or relative.suffix not in MIME_TYPES):
        raise storage_error()
    root = data_dir / "uploads"
    # A valid reference always names a regular file inside this container's directory.
    target = root / container.code / relative.name
    try:
        resolved = target.resolve()
    except (OSError, RuntimeError) as exc:
        raise storage_error() from exc
    if resolved != target or not resolved.is_relative_to(root):
        raise storage_error()
    return target


def remove_image(data_dir: Path, container: Container, reference: str | None):
    if reference:
        try:
            image_path(data_dir, container, reference).unlink(missing_ok=True)
        except (OSError, RuntimeError, ApiError):
            logger.error("无法清理群码文件，容器 %s，版本 %s", container.code, PurePosixPath(reference).stem)


def replace_image(db: Session, container: Container, data_dir: Path, data: bytes, extension: str):
    old = container.qr_image_path
    reference = f"uploads/{container.code}/{uuid4().hex}{extension}"
    target = image_path(data_dir, container, reference)
    created = False
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as image:
            created = True
            image.write(data)
        container.qr_image_path = reference
        container.qr_updated_at = container.updated_at = now()
        db.commit()
    except Exception:
        try:
            if created:
                remove_image(data_dir, container, reference)
        finally:
            db.rollback()
        raise
    remove_image(data_dir, container, old)


def delete(db: Session, container: Container, data_dir: Path):
    old = container.qr_image_path
    container.deleted_at = container.updated_at = now()
    container.qr_image_path = container.qr_updated_at = None
    db.commit()
    remove_image(data_dir, container, old)


def read_image(data_dir: Path, container: Container):
    target = image_path(data_dir, container, container.qr_image_path)
    return target.read_bytes(), MIME_TYPES[target.suffix]
