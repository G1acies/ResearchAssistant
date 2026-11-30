import pytest

from ra_api.api.messages import derive_title
from ra_api.crypto import decrypt_api_key, encrypt_api_key, mask_api_key
from ra_api.providers.base import provider_error_from_response
from ra_api.schemas import PaperUpdate
from ra_api.services.chat import _merge_consecutive, estimate_tokens
from ra_api.services.storage import (
    StorageError,
    clean_original_name,
    derive_paper_title,
    looks_like_pdf,
    resolve_storage_key,
)


def test_crypto_roundtrip_and_mask() -> None:
    token = encrypt_api_key("sk-test-1234567890")
    assert token != "sk-test-1234567890"
    assert decrypt_api_key(token) == "sk-test-1234567890"
    assert mask_api_key("sk-test-1234567890") == "sk-…7890"


def test_estimate_tokens() -> None:
    assert estimate_tokens("") == 0
    assert estimate_tokens("hello") == 1
    assert estimate_tokens("这是一个测试") >= 1


def test_derive_title_truncates() -> None:
    assert derive_title("  多轮  对话  ") == "多轮 对话"
    assert derive_title("a" * 40).endswith("…")
    assert len(derive_title("a" * 40)) == 31


def test_merge_consecutive_roles() -> None:
    merged = _merge_consecutive(
        [
            {"role": "user", "content": "one"},
            {"role": "user", "content": "two"},
            {"role": "assistant", "content": "answer"},
        ]
    )
    assert merged == [
        {"role": "user", "content": "one\n\ntwo"},
        {"role": "assistant", "content": "answer"},
    ]


def test_looks_like_pdf() -> None:
    assert looks_like_pdf(b"%PDF-1.7\n...")
    assert looks_like_pdf(b"\n\n" + b"%PDF-1.4")
    assert not looks_like_pdf(b"<html>not a pdf</html>")
    assert not looks_like_pdf(b"x" * 2048 + b"%PDF-1.7")


def test_clean_original_name() -> None:
    assert clean_original_name("C:\\Users\\me\\paper.pdf") == "paper.pdf"
    assert clean_original_name("../../etc/passwd") == "passwd"
    assert clean_original_name(None) == "document.pdf"
    assert clean_original_name("   ") == "document.pdf"


def test_derive_paper_title() -> None:
    assert derive_paper_title("attention_is_all_you_need.pdf") == "attention is all you need"
    assert derive_paper_title("  my-paper.PDF  ") == "my-paper"
    assert derive_paper_title(None) == "document"


def test_resolve_storage_key_rejects_traversal() -> None:
    with pytest.raises(StorageError):
        resolve_storage_key("../outside.pdf")
    assert resolve_storage_key("files/projects/x/original.pdf").name == "original.pdf"


def test_quota_error_is_friendly() -> None:
    error = provider_error_from_response(
        status_code=403,
        body=(
            '{"error":{"message":"Free quota exhausted. To continue accessing '
            'the model on a paid basis, please add funds.","type":'
            '"insufficient_quota","code":"insufficient_quota"}}'
        ),
        provider_name="OpenAI 兼容 Provider",
    )
    assert error.code == "insufficient_quota"
    assert error.status_code == 402
    assert "额度" in error.message
    assert not error.retryable


def test_paper_update_normalizes_fields() -> None:
    update = PaperUpdate(title="  A Paper  ", authors=[" A ", "", "B", "  "])
    assert update.title == "A Paper"
    assert update.authors == ["A", "B"]
    with pytest.raises(ValueError):
        PaperUpdate(title="   ")
