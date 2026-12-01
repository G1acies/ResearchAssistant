import asyncio

from fastapi import APIRouter

from ra_api.schemas import DatasetEntryOut, DatasetInfoOut
from ra_api.services.datasets import inspect_datasets

router = APIRouter(prefix="/datasets", tags=["datasets"])


@router.get("", response_model=DatasetInfoOut)
async def list_datasets() -> DatasetInfoOut:
    info = await asyncio.to_thread(inspect_datasets)
    return DatasetInfoOut(
        root=info.root,
        exists=info.exists,
        entries=[
            DatasetEntryOut(
                name=entry.name,
                path=entry.path,
                is_dir=entry.is_dir,
                size=entry.size,
                file_count=entry.file_count,
                truncated=entry.truncated,
            )
            for entry in info.entries
        ],
    )
