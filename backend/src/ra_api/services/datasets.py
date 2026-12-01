import os
from dataclasses import dataclass, field
from pathlib import Path

from ra_api.services.storage import dataset_root

MAX_SCAN_FILES = 10_000


@dataclass(slots=True)
class DatasetEntry:
    name: str
    path: str
    is_dir: bool
    size: int
    file_count: int
    truncated: bool = False


@dataclass(slots=True)
class DatasetInfo:
    root: str
    exists: bool
    entries: list[DatasetEntry] = field(default_factory=list)


def _scan_directory(path: Path) -> tuple[int, int, bool]:
    total_size = 0
    file_count = 0
    truncated = False
    for directory, dirnames, filenames in os.walk(path, followlinks=False):
        dirnames[:] = [name for name in dirnames if not (Path(directory) / name).is_symlink()]
        for name in filenames:
            file_path = Path(directory) / name
            if file_path.is_symlink():
                continue
            try:
                total_size += file_path.stat().st_size
            except OSError:
                continue
            file_count += 1
            if file_count >= MAX_SCAN_FILES:
                truncated = True
                return total_size, file_count, truncated
    return total_size, file_count, truncated


def inspect_datasets() -> DatasetInfo:
    root = dataset_root()
    if not root.exists() or not root.is_dir():
        return DatasetInfo(root=str(root), exists=False)

    entries: list[DatasetEntry] = []
    for child in sorted(root.iterdir(), key=lambda item: item.name.lower()):
        if child.name.startswith(".") or child.is_symlink():
            continue
        try:
            if child.is_dir():
                size, count, truncated = _scan_directory(child)
            else:
                size = child.stat().st_size
                count = 1
                truncated = False
        except OSError:
            continue
        entries.append(
            DatasetEntry(
                name=child.name,
                path=str(child.resolve()),
                is_dir=child.is_dir(),
                size=size,
                file_count=count,
                truncated=truncated,
            )
        )

    return DatasetInfo(root=str(root.resolve()), exists=True, entries=entries)
