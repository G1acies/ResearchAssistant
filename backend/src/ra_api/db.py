from collections.abc import AsyncIterator
from datetime import UTC, datetime

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ra_api.config import get_settings
from ra_api.models import Base, Message, Project, Run

settings = get_settings()

engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=10,
)

SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


async def init_db() -> None:
    if settings.auto_create_tables:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)


async def ensure_default_project(session: AsyncSession) -> Project:
    project = await session.scalar(select(Project).order_by(Project.created_at).limit(1))
    if project is not None:
        return project

    project = Project(name=settings.default_project_name)
    session.add(project)
    await session.commit()
    await session.refresh(project)
    return project


async def get_default_project(session: AsyncSession) -> Project:
    return await ensure_default_project(session)


async def recover_interrupted_runs(session: AsyncSession) -> int:
    """Mark runs left running by a previous process as failed on startup."""
    now = datetime.now(UTC)
    result = await session.execute(
        update(Run)
        .where(Run.status.in_(("queued", "running")))
        .values(status="failed", error="interrupted by server restart", finished_at=now)
    )
    await session.execute(
        update(Message)
        .where(Message.status == "streaming")
        .values(status="stopped", error="interrupted by server restart")
    )
    await session.commit()
    return result.rowcount or 0


async def database_health() -> bool:
    async with SessionLocal() as session:
        value = await session.scalar(text("select 1"))
        return value == 1
