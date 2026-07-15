from __future__ import annotations

import base64
import json

import pytest

from ema_app_service.auth_context import PrincipalDecodeError, decode_client_principal, principal_from_headers


def encode_principal(payload: dict[str, object]) -> str:
    return base64.b64encode(json.dumps(payload).encode()).decode()


def test_decode_client_principal() -> None:
    encoded = encode_principal(
        {
            "auth_typ": "aad",
            "name_typ": "preferred_username",
            "role_typ": "roles",
            "claims": [
                {"typ": "preferred_username", "val": "alice@example.com"},
                {"typ": "oid", "val": "user-object-id"},
                {"typ": "tid", "val": "tenant-id"},
                {"typ": "azp", "val": "vscode-client-id"},
                {"typ": "roles", "val": "Mcp.Reader"},
                {"typ": "scp", "val": "mcp:whoami profile"},
            ],
        }
    )

    principal = decode_client_principal(encoded)

    assert principal.name == "alice@example.com"
    assert principal.subject == "user-object-id"
    assert principal.tenant_id == "tenant-id"
    assert principal.client_id == "vscode-client-id"
    assert principal.roles == ("Mcp.Reader",)
    assert principal.scopes == ("mcp:whoami", "profile")


def test_header_lookup_is_case_insensitive() -> None:
    encoded = encode_principal({"auth_typ": "aad", "claims": []})
    assert principal_from_headers({"X-Ms-Client-Principal": encoded}).authentication_type == "aad"


def test_decode_mapped_scope_claim() -> None:
    encoded = encode_principal(
        {
            "auth_typ": "aad",
            "claims": [
                {
                    "typ": "http://schemas.microsoft.com/identity/claims/scope",
                    "val": "user_impersonation",
                }
            ],
        }
    )

    assert decode_client_principal(encoded).scopes == ("user_impersonation",)


@pytest.mark.parametrize("value", ["not-base64", base64.b64encode(b"[]").decode()])
def test_invalid_principal_is_rejected(value: str) -> None:
    with pytest.raises(PrincipalDecodeError):
        decode_client_principal(value)


def test_missing_principal_is_rejected() -> None:
    with pytest.raises(PrincipalDecodeError, match="App Service did not provide"):
        principal_from_headers({})
