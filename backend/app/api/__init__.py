"""路由聚合。新增领域路由在这里挂载，保证 OpenAPI 前缀稳定。"""

from fastapi import APIRouter

from app.api import auth, documents, health, jobs, members, qa, reminders, settings

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(members.router)
api_router.include_router(documents.router)
api_router.include_router(qa.router)
api_router.include_router(reminders.router)
api_router.include_router(settings.router)
api_router.include_router(jobs.router)

system_router = APIRouter()
system_router.include_router(health.router)
