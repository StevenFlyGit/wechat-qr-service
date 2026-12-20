import logging
from contextlib import asynccontextmanager
from threading import Lock

import yaml
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from .config import FRONTEND_PREFIX, ROOT, Settings
from .db import initialize, session
from .errors import ApiError, NO_STORE, invalid_request, not_found, storage_error
from .routes import admin, public, validation_fields
from .services import by_code

logger = logging.getLogger(__name__)
DIST = ROOT / "frontend" / "dist"


def create_app(settings: Settings | None = None):
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = settings if settings is not None else Settings.from_env()
        app.state.lock = Lock()
        app.state.engine = initialize(app.state.settings)
        try:
            yield
        finally:
            app.state.engine.dispose()

    app = FastAPI(
        lifespan=lifespan,
        docs_url=f"{FRONTEND_PREFIX}/docs",
        swagger_ui_oauth2_redirect_url=f"{FRONTEND_PREFIX}/docs/oauth2-redirect",
        redoc_url=None,
    )
    app.openapi_schema = yaml.safe_load((ROOT / "api" / "openapi.yaml").read_text(encoding="utf-8"))
    app.openapi_schema["servers"] = [
        {"url": "/", "description": "当前服务地址"},
        *app.openapi_schema["servers"],
    ]
    app.include_router(admin)
    app.include_router(public)

    @app.middleware("http")
    async def disable_api_cache(request, call_next):
        try:
            response = await call_next(request)
        except Exception as exc:
            logger.error("请求处理失败，原因类型 %s", type(exc).__name__)
            return ApiError(500, "INTERNAL_ERROR", "服务暂时不可用，请稍后重试").response()
        if request.url.path.startswith("/api/"):
            response.headers.update(NO_STORE)
        return response

    @app.exception_handler(ApiError)
    async def api_error(request, exc):
        return exc.response()

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request, exc):
        return invalid_request(validation_fields(exc.errors())).response()

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        if exc.status_code == 404:
            return not_found().response()
        return PlainTextResponse(exc.detail, status_code=exc.status_code, headers=exc.headers)

    @app.exception_handler(SQLAlchemyError)
    @app.exception_handler(OSError)
    async def unavailable_storage(request, exc):
        logger.error("存储操作失败，原因类型 %s", type(exc).__name__)
        return storage_error().response()

    app.mount(f"{FRONTEND_PREFIX}/assets", StaticFiles(directory=DIST / "assets", check_dir=False), name="assets")

    def page(status_code=200):
        if not (DIST / "index.html").is_file():
            return PlainTextResponse("请先构建前端或使用 Vite 开发服务器。", status_code=503, headers=NO_STORE)
        return FileResponse(DIST / "index.html", media_type="text/html", status_code=status_code, headers=NO_STORE)

    @app.get("/", include_in_schema=False)
    @app.get(FRONTEND_PREFIX, include_in_schema=False)
    @app.get(f"{FRONTEND_PREFIX}/", include_in_schema=False)
    def home():
        return RedirectResponse(f"{FRONTEND_PREFIX}/admin")

    @app.get(f"{FRONTEND_PREFIX}/admin", include_in_schema=False)
    @app.get(f"{FRONTEND_PREFIX}/admin/containers/{{id}}", include_in_schema=False)
    def management_page():
        return page()

    @app.get("/admin", include_in_schema=False)
    def legacy_management_page():
        return RedirectResponse(f"{FRONTEND_PREFIX}/admin")

    @app.get("/admin/containers/{id}", include_in_schema=False)
    def legacy_container_page(id: int):
        return RedirectResponse(f"{FRONTEND_PREFIX}/admin/containers/{id}")

    @app.get("/docs", include_in_schema=False)
    def legacy_docs():
        return RedirectResponse(f"{FRONTEND_PREFIX}/docs")

    @app.get("/g/{code}", include_in_schema=False)
    def legacy_group_page(code: str, db: Session = Depends(session)):
        by_code(db, code)
        return RedirectResponse(f"{FRONTEND_PREFIX}/g/{code}")

    @app.get(f"{FRONTEND_PREFIX}/g/{{code}}", include_in_schema=False)
    def group_page(code: str, db: Session = Depends(session)):
        try:
            by_code(db, code)
        except ApiError as exc:
            return page(exc.status)
        return page()

    return app


app = create_app()
