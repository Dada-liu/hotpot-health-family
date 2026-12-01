"""请求中间件：request_id 注入、CSRF 双提交校验。"""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.ids import new_id
from app.core.logging import request_id_var
from app.core.security import CSRF_COOKIE, CSRF_HEADER, csrf_tokens_match

CSRF_EXEMPT = {"/api/auth/login", "/api/auth/bootstrap"}
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get("X-Request-ID") or new_id("req")
        token = request_id_var.set(request_id)
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = request_id
        return response


class CsrfMiddleware(BaseHTTPMiddleware):
    """Cookie 认证的写操作必须带与 Cookie 一致的 X-CSRF-Token。"""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if (
            request.method in UNSAFE_METHODS
            and request.url.path.startswith("/api/")
            and request.url.path not in CSRF_EXEMPT
            and not csrf_tokens_match(
                request.cookies.get(CSRF_COOKIE), request.headers.get(CSRF_HEADER)
            )
        ):
            return JSONResponse(
                status_code=403,
                content={
                    "error": {
                        "code": "forbidden_csrf",
                        "message": "缺少或错误的 CSRF 令牌",
                        "request_id": request_id_var.get(),
                    }
                },
            )
        return await call_next(request)
