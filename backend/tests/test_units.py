from ra_api.api.messages import derive_title
from ra_api.crypto import decrypt_api_key, encrypt_api_key, mask_api_key
from ra_api.services.chat import _merge_consecutive, estimate_tokens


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
