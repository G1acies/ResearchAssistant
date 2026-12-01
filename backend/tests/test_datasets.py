from pathlib import Path

import pytest

from ra_api.services import datasets


def test_inspect_datasets_lists_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "dataset"
    (root / "cifar-10-batches-py").mkdir(parents=True)
    (root / "cifar-10-batches-py" / "data_batch_1").write_bytes(b"x" * 10)
    (root / "README.md").write_text("hello", encoding="utf-8")
    monkeypatch.setattr(datasets, "dataset_root", lambda: root)

    info = datasets.inspect_datasets()

    assert info.exists is True
    assert info.root == str(root.resolve())
    assert [entry.name for entry in info.entries] == ["cifar-10-batches-py", "README.md"]
    cifar = info.entries[0]
    assert cifar.is_dir is True
    assert cifar.file_count == 1
    assert cifar.size == 10
    readme = info.entries[1]
    assert readme.is_dir is False
    assert readme.file_count == 1


def test_inspect_datasets_handles_missing_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(datasets, "dataset_root", lambda: tmp_path / "missing")

    info = datasets.inspect_datasets()

    assert info.exists is False
    assert info.entries == []
