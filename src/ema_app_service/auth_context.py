from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


class PrincipalDecodeError(ValueError):
    """Raised when the App Service principal header is malformed."""


@dataclass(frozen=True)
class Principal:
    authentication_type: str
    name: str | None
    subject: str | None
    tenant_id: str | None
    client_id: str | None
    roles: tuple[str, ...]
    scopes: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "authentication_type": self.authentication_type,
            "name": self.name,
            "subject": self.subject,
            "tenant_id": self.tenant_id,
            "client_id": self.client_id,
            "roles": list(self.roles),
            "scopes": list(self.scopes),
        }


def _first(claims: Mapping[str, list[str]], *names: str) -> str | None:
    for name in names:
        values = claims.get(name)
        if values:
            return values[0]
    return None


def decode_client_principal(encoded_principal: str) -> Principal:
    try:
        padding = "=" * (-len(encoded_principal) % 4)
        raw = base64.b64decode(encoded_principal + padding, validate=True)
        payload = json.loads(raw)
    except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PrincipalDecodeError("X-MS-CLIENT-PRINCIPAL is not valid base64 JSON") from error

    if not isinstance(payload, dict) or not isinstance(payload.get("claims"), list):
        raise PrincipalDecodeError("X-MS-CLIENT-PRINCIPAL must contain a claims array")

    claims: dict[str, list[str]] = {}
    for item in payload["claims"]:
        if not isinstance(item, dict) or not isinstance(item.get("typ"), str) or not isinstance(item.get("val"), str):
            raise PrincipalDecodeError("Every principal claim must contain string typ and val fields")
        claims.setdefault(item["typ"], []).append(item["val"])

    name_type = payload.get("name_typ")
    role_type = payload.get("role_typ")
    if name_type is not None and not isinstance(name_type, str):
        raise PrincipalDecodeError("name_typ must be a string")
    if role_type is not None and not isinstance(role_type, str):
        raise PrincipalDecodeError("role_typ must be a string")

    auth_type = payload.get("auth_typ")
    if not isinstance(auth_type, str) or not auth_type:
        raise PrincipalDecodeError("auth_typ must be a non-empty string")

    name = _first(
        claims,
        *(name for name in [name_type, "preferred_username", "name"] if name),
    )
    subject = _first(
        claims,
        "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/nameidentifier",
        "sub",
        "oid",
    )
    tenant_id = _first(claims, "tid", "http://schemas.microsoft.com/identity/claims/tenantid")
    client_id = _first(claims, "azp", "appid")

    role_names = [name for name in [role_type, "roles"] if name]
    roles = tuple(dict.fromkeys(value for role_name in role_names for value in claims.get(role_name, [])))
    scopes_value = _first(
        claims,
        "scp",
        "http://schemas.microsoft.com/identity/claims/scope",
    ) or ""
    scopes = tuple(dict.fromkeys(scopes_value.split()))

    return Principal(
        authentication_type=auth_type,
        name=name,
        subject=subject,
        tenant_id=tenant_id,
        client_id=client_id,
        roles=roles,
        scopes=scopes,
    )


def principal_from_headers(headers: Mapping[str, str]) -> Principal:
    encoded = next((value for key, value in headers.items() if key.lower() == "x-ms-client-principal"), None)
    if not encoded:
        raise PrincipalDecodeError(
            "App Service did not provide X-MS-CLIENT-PRINCIPAL; verify that App Service Authentication is enabled"
        )
    return decode_client_principal(encoded)
