"""核心基础模块单元测试：security、deps、response、middleware、errors、logging、health。"""

import logging

import jwt
import pytest

from app.core.logging_config import setup_logging
from app.utils.errors import (
    BusinessException,
    ConflictException,
    NotFoundException,
    UnauthorizedException,
)
from app.utils.response import ApiResponse, PaginatedData
from app.utils.security import (
    JWT_ALGORITHM,
    JWT_SECRET,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


# ---------------------------------------------------------------------------
# 1. security.py：密码哈希与 JWT 边界条件
# ---------------------------------------------------------------------------


def test_hash_password_rejects_short_password():
    with pytest.raises(BusinessException) as exc_info:
        hash_password("1234567")
    assert exc_info.value.code == 40003
    assert exc_info.value.status_code == 400


def test_hash_password_salted_and_verifiable():
    h1 = hash_password("passw0rd123", iterations=1000)
    h2 = hash_password("passw0rd123", iterations=1000)
    assert h1 != h2
    assert h1.startswith("pbkdf2_sha256$1000$")
    assert verify_password("passw0rd123", h1) is True
    assert verify_password("wrong-pass", h1) is False


@pytest.mark.parametrize(
    "stored",
    [
        "",
        "not-a-valid-hash",
        "pbkdf2_sha256$only$three",
        "bcrypt$1000$c2FsdA==$ZGlnZXN0",
    ],
)
def test_verify_password_handles_malformed_or_unsupported_hash(stored: str):
    assert verify_password("passw0rd123", stored) is False


def test_jwt_roundtrip_and_expired_token():
    token = create_access_token(user_id=42, expires_minutes=5)
    assert decode_access_token(token) == 42

    expired = create_access_token(user_id=42, expires_minutes=-1)
    with pytest.raises(UnauthorizedException) as exc_info:
        decode_access_token(expired)
    assert exc_info.value.code == 40101
    assert "过期" in exc_info.value.message


def test_jwt_invalid_signature_raises_unauthorized():
    forged = jwt.encode(
        {"sub": "1"},
        "wrong-secret-key-with-at-least-32-bytes!",
        algorithm=JWT_ALGORITHM,
    )
    with pytest.raises(UnauthorizedException) as exc_info:
        decode_access_token(forged)
    assert exc_info.value.code == 40101


@pytest.mark.parametrize(
    ("payload", "expected_keyword"),
    [
        ({}, "不完整"),
        ({"sub": None}, "无效"),
        ({"sub": "not-an-int"}, "不完整"),
    ],
)
def test_jwt_missing_or_non_int_sub_raises_unauthorized(payload: dict, expected_keyword: str):
    token = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
    with pytest.raises(UnauthorizedException) as exc_info:
        decode_access_token(token)
    assert exc_info.value.code == 40101
    assert expected_keyword in exc_info.value.message


# ---------------------------------------------------------------------------
# 2. response.py & errors.py：响应外壳与异常类型
# ---------------------------------------------------------------------------


def test_api_response_helpers_and_paginated_data():
    ok = ApiResponse.success(data={"k": "v"}, message="ok")
    assert ok.code == 0
    assert ok.message == "ok"
    assert ok.data == {"k": "v"}

    err = ApiResponse.error(code=40001, message="bad")
    assert err.code == 40001
    assert err.data is None

    page = PaginatedData(items=[1, 2], total=10, limit=2, offset=0)
    assert page.total == 10
    assert page.items == [1, 2]


def test_builtin_business_exception_subclasses():
    nf = NotFoundException()
    assert nf.code == 40402 and nf.status_code == 404

    ua = UnauthorizedException()
    assert ua.code == 40101 and ua.status_code == 401

    cf = ConflictException()
    assert cf.code == 40901 and cf.status_code == 409


# ---------------------------------------------------------------------------
# 3. deps.py：Bearer 头与已删除用户边界
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Basic dXNlcjpwYXNz"},
        {"Authorization": "Bearer "},
        {"Authorization": "Bearer    "},
    ],
)
def test_get_current_user_rejects_bad_auth_headers(client, headers):
    resp = client.get("/conversation", headers=headers)
    assert resp.status_code == 401
    assert resp.json()["code"] == 40101


def test_get_current_user_rejects_deleted_or_missing_user(client):
    ghost_token = create_access_token(user_id=99999)
    resp = client.get("/conversation", headers={"Authorization": f"Bearer {ghost_token}"})
    assert resp.status_code == 401
    assert resp.json()["code"] == 40101
    assert "不存在" in resp.json()["message"]


# ---------------------------------------------------------------------------
# 4. middleware.py / health.py / main.py 全局异常处理器 & logging_config.py
# ---------------------------------------------------------------------------


def test_root_and_health_attach_request_id(client):
    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert "Agent Backend" in root_resp.json()["message"]
    assert len(root_resp.headers["X-Request-ID"]) == 8

    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json() == {"status": "ok", "service": "agent-backend"}
    assert len(health_resp.headers["X-Request-ID"]) == 8


def test_global_500_handler_masks_internal_error_and_sets_request_id(client):
    resp = client.get("/boom")
    assert resp.status_code == 500
    body = resp.json()
    assert body["code"] == 50000
    assert body["data"] is None
    assert "X-Request-ID" in resp.headers
    assert len(resp.headers["X-Request-ID"]) == 8


def test_http_404_and_405_use_unified_error_envelope(client):
    not_found = client.get("/does-not-exist-xyz")
    assert not_found.status_code == 404
    assert not_found.json()["code"] == 40400

    method_not_allowed = client.delete("/health")
    assert method_not_allowed.status_code == 405
    assert method_not_allowed.json()["code"] == 40500


def test_setup_logging_sets_level_and_single_handler():
    setup_logging(level=logging.DEBUG)
    root = logging.getLogger()
    assert root.level == logging.DEBUG
    assert len(root.handlers) == 1
    setup_logging(level=logging.INFO)
    assert root.level == logging.INFO
