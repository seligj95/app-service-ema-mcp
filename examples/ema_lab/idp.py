from __future__ import annotations

import time
import uuid
from typing import Any

import jwt

from .config import IDP_ISSUER, IDP_SIGNING_KEY


def issue_id_jag(
    *,
    subject: str,
    client_id: str,
    audience: str,
    resource: str,
    scope: str,
    lifetime_seconds: int = 300,
    claim_overrides: dict[str, Any] | None = None,
) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {
        "iss": IDP_ISSUER,
        "sub": subject,
        "aud": audience,
        "client_id": client_id,
        "resource": resource,
        "scope": scope,
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + lifetime_seconds,
    }
    claims.update(claim_overrides or {})
    return jwt.encode(claims, IDP_SIGNING_KEY, algorithm="HS256", headers={"typ": "oauth-id-jag+jwt"})

