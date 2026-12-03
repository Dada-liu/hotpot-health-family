"""应用入口。启动：uvicorn app.main:app --reload"""

from __future__ import annotations

import logging

from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from app.api import api_router, system_router
from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import CsrfMiddleware, RequestIdMiddleware
from app.core.security import SESSION_COOKIE

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="hotpot 健康家 API",
        version=settings.version,
        description="hotpot 健康家：本地优先的家庭健康档案 API。契约见 docs/06-data-model-and-api.md。",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )

    # 后添加的中间件在最外层执行：RequestId → CSRF → Session
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.secret_key,
        session_cookie=SESSION_COOKIE,
        max_age=settings.session_max_age,
        same_site="lax",
        https_only=False,
    )
    app.add_middleware(CsrfMiddleware)
    app.add_middleware(RequestIdMiddleware)

    install_error_handlers(app)
    app.include_router(system_router)
    app.include_router(api_router, prefix="/api")

    logger.info("app ready env=%s version=%s", settings.env, settings.version)
    return app


app = create_app()
