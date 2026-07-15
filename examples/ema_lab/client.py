from __future__ import annotations

import anyio
import httpx2
from asgi_lifespan import LifespanManager
from mcp.client import Client
from mcp.client.auth.extensions.identity_assertion import IdentityAssertionOAuthProvider
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

from .config import DEMO_CLIENT_ID, DEMO_CLIENT_SECRET, DEMO_SCOPE, DEMO_SUBJECT, ISSUER, MCP_URL
from .idp import issue_id_jag
from .server import build_app


class InMemoryTokenStorage:
    def __init__(self) -> None:
        self.tokens: OAuthToken | None = None
        self.client_info: OAuthClientInformationFull | None = None

    async def get_tokens(self) -> OAuthToken | None:
        return self.tokens

    async def set_tokens(self, tokens: OAuthToken) -> None:
        self.tokens = tokens

    async def get_client_info(self) -> OAuthClientInformationFull | None:
        return self.client_info

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        self.client_info = client_info


async def fetch_id_jag(audience: str, resource: str) -> str:
    return issue_id_jag(
        subject=DEMO_SUBJECT,
        client_id=DEMO_CLIENT_ID,
        audience=audience,
        resource=resource,
        scope=DEMO_SCOPE,
    )


async def run_demo() -> dict[str, object]:
    app = build_app()
    async with (
        LifespanManager(app),
        httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app),
            base_url=ISSUER,
        ) as http,
    ):
        http.auth = IdentityAssertionOAuthProvider(
            server_url=MCP_URL,
            storage=InMemoryTokenStorage(),
            client_id=DEMO_CLIENT_ID,
            client_secret=DEMO_CLIENT_SECRET,
            issuer=ISSUER,
            assertion_provider=fetch_id_jag,
            scope=DEMO_SCOPE,
        )
        transport = streamable_http_client(MCP_URL, http_client=http)
        async with Client(transport) as client:
            result = await client.call_tool("whoami", {})
    if result.is_error or result.structured_content is None:
        raise RuntimeError(f"EMA lab failed: {result}")
    return result.structured_content


def main() -> None:
    result = anyio.run(run_demo)
    print(result)


if __name__ == "__main__":
    main()
