from __future__ import annotations

import time

import pytest
from mcp.server.auth.provider import IdentityAssertionParams, TokenError

from examples.ema_lab.client import run_demo
from examples.ema_lab.config import (
    DEMO_CLIENT_ID,
    DEMO_SCOPE,
    DEMO_SUBJECT,
    ISSUER,
    MCP_URL,
)
from examples.ema_lab.idp import issue_id_jag
from examples.ema_lab.server import IdentityAssertionAuthorizationServer


async def exchange(
    provider: IdentityAssertionAuthorizationServer,
    *,
    overrides: dict[str, object] | None = None,
    requested_scopes: list[str] | None = None,
):
    assertion = issue_id_jag(
        subject=DEMO_SUBJECT,
        client_id=DEMO_CLIENT_ID,
        audience=ISSUER,
        resource=MCP_URL,
        scope=DEMO_SCOPE,
        claim_overrides=overrides,
    )
    client = await provider.get_client(DEMO_CLIENT_ID)
    assert client is not None
    return await provider.exchange_identity_assertion(
        client,
        IdentityAssertionParams(assertion=assertion, scopes=requested_scopes, resource=MCP_URL),
    )


async def test_end_to_end_identity_assertion_flow() -> None:
    result = await run_demo()
    assert result == {
        "subject": DEMO_SUBJECT,
        "client_id": DEMO_CLIENT_ID,
        "scopes": [DEMO_SCOPE],
        "resource": MCP_URL,
    }


@pytest.mark.parametrize(
    ("overrides", "error_code"),
    [
        ({"aud": "https://wrong.example"}, "invalid_grant"),
        ({"iss": "https://wrong.example"}, "invalid_grant"),
        ({"client_id": "other-client"}, "invalid_grant"),
        ({"resource": "https://wrong.example/mcp"}, "invalid_target"),
        ({"scope": "mcp:admin"}, "invalid_scope"),
        ({"exp": int(time.time()) - 1}, "invalid_grant"),
    ],
)
async def test_invalid_assertions_are_rejected(overrides: dict[str, object], error_code: str) -> None:
    provider = IdentityAssertionAuthorizationServer()
    with pytest.raises(TokenError) as raised:
        await exchange(provider, overrides=overrides)
    assert raised.value.error == error_code


async def test_scope_escalation_is_rejected() -> None:
    provider = IdentityAssertionAuthorizationServer()
    with pytest.raises(TokenError) as raised:
        await exchange(provider, requested_scopes=[DEMO_SCOPE, "mcp:admin"])
    assert raised.value.error == "invalid_scope"


async def test_id_jag_replay_is_rejected() -> None:
    provider = IdentityAssertionAuthorizationServer()
    assertion = issue_id_jag(
        subject=DEMO_SUBJECT,
        client_id=DEMO_CLIENT_ID,
        audience=ISSUER,
        resource=MCP_URL,
        scope=DEMO_SCOPE,
    )
    client = await provider.get_client(DEMO_CLIENT_ID)
    assert client is not None
    params = IdentityAssertionParams(assertion=assertion, scopes=[DEMO_SCOPE], resource=MCP_URL)
    await provider.exchange_identity_assertion(client, params)
    with pytest.raises(TokenError) as raised:
        await provider.exchange_identity_assertion(client, params)
    assert raised.value.error == "invalid_grant"

