from fastapi import APIRouter
from sqlalchemy import select

from ra_api.config import get_settings
from ra_api.db import SessionLocal, database_health
from ra_api.models import Project
from ra_api.schemas import HealthOut

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthOut)
async def health() -> HealthOut:
    settings = get_settings()
    database_ok = await database_health()
    project_name = None
    if database_ok:
        async with SessionLocal() as session:
            project_name = await session.scalar(
                select(Project.name).order_by(Project.created_at).limit(1)
            )
    return HealthOut(
        status="ok" if database_ok else "degraded",
        database="ok" if database_ok else "unavailable",
        version=settings.app_version,
        project=project_name,
    )
