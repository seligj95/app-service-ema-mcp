from __future__ import annotations

import secrets
import time

import jwt
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    IdentityAssertionParams,
    OAuthAuthorizationServerProvider,
    RefreshToken,
    TokenError,
)
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp.shared.auth import JWT_BEARER_GRANT_TYPE, OAuthClientInformationFull, OAuthToken
from pydantic import AnyHttpUrl
from starlette.applications import Starlette

from .config import (
    DEMO_CLIENT_ID,
    DEMO_CLIENT_SECRET,
    DEMO_SCOPE,
    IDP_ISSUER,
    IDP_SIGNING_KEY,
    ISSUER,
    MCP_URL,
)


class IdentityAssertionAuthorizationServer(
    OAuthAuthorizationServerProvider[AuthorizationCode, RefreshToken, AccessToken]
):
    def __init__(self) -> None:
        self.clients = {
            DEMO_CLIENT_ID: OAuthClientInformationFull(
                client_id=DEMO_CLIENT_ID,
                client_secret=DEMO_CLIENT_SECRET,
                redirect_uris=None,
                grant_types=[JWT_BEARER_GRANT_TYPE],
                token_endpoint_auth_method="client_secret_post",
            )
        }
        self.access_tokens: dict[str, AccessToken] = {}
        self.seen_jtis: dict[str, int] = {}

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        return self.clients.get(client_id)

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        raise NotImplementedError("EMA clients are pre-registered confidential clients")

    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        raise NotImplementedError("The EMA lab does not expose an interactive authorization flow")

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        return None

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        raise NotImplementedError

    async def load_refresh_token(self, client: OAuthClientInformationFull, refresh_token: str) -> RefreshToken | None:
        return None

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: RefreshToken, scopes: list[str]
    ) -> OAuthToken:
        raise NotImplementedError

    async def load_access_token(self, token: str) -> AccessToken | None:
        access = self.access_tokens.get(token)
        if access is None or (access.expires_at is not None and access.expires_at <= int(time.time())):
            return None
        return access

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        if isinstance(token, AccessToken):
            self.access_tokens.pop(token.token, None)

    def _mint_access_token(self, *, client_id: str, subject: str, resource: str, scopes: list[str]) -> str:
        token = f"mcp_{secrets.token_urlsafe(32)}"
        self.access_tokens[token] = AccessToken(
            token=token,
            client_id=client_id,
            subject=subject,
            resource=resource,
            scopes=scopes,
            expires_at=int(time.time()) + 300,
            claims={"iss": ISSUER},
        )
        return token

    async def exchange_identity_assertion(
        self, client: OAuthClientInformationFull, params: IdentityAssertionParams
    ) -> OAuthToken:
        try:
            header = jwt.get_unverified_header(params.assertion)
            claims = jwt.decode(
                params.assertion,
                IDP_SIGNING_KEY,
                algorithms=["HS256"],
                issuer=IDP_ISSUER,
                audience=ISSUER,
                options={
                    "require": [
                        "iss",
                        "sub",
                        "aud",
                        "exp",
                        "iat",
                        "jti",
                        "client_id",
                        "resource",
                        "scope",
                    ]
                },
            )
        except jwt.InvalidTokenError as error:
            raise TokenError("invalid_grant", "the ID-JAG did not verify") from error

        if header.get("typ") != "oauth-id-jag+jwt":
            raise TokenError("invalid_grant", "the assertion is not an ID-JAG")
        if claims["client_id"] != client.client_id:
            raise TokenError("invalid_grant", "the ID-JAG was issued to a different client")
        if claims["resource"] != MCP_URL:
            raise TokenError("invalid_target", "the ID-JAG names a different MCP resource")

        assertion_scopes = claims["scope"].split()
        if not assertion_scopes or any(scope != DEMO_SCOPE for scope in assertion_scopes):
            raise TokenError("invalid_scope", "the ID-JAG contains an unapproved scope")
        if params.scopes and not set(params.scopes).issubset(assertion_scopes):
            raise TokenError("invalid_scope", "the request asks for scope not present in the ID-JAG")
        granted_scopes = params.scopes or assertion_scopes

        now = int(time.time())
        self.seen_jtis = {jti: exp for jti, exp in self.seen_jtis.items() if exp > now}
        if claims["jti"] in self.seen_jtis:
            raise TokenError("invalid_grant", "the ID-JAG has already been used")
        self.seen_jtis[claims["jti"]] = claims["exp"]

        access_token = self._mint_access_token(
            client_id=claims["client_id"],
            subject=claims["sub"],
            resource=claims["resource"],
            scopes=granted_scopes,
        )
        return OAuthToken(
            access_token=access_token,
            token_type="Bearer",
            expires_in=300,
            scope=" ".join(granted_scopes),
        )


def build_app() -> Starlette:
    provider = IdentityAssertionAuthorizationServer()
    settings = AuthSettings(
        issuer_url=AnyHttpUrl(ISSUER),
        resource_server_url=AnyHttpUrl(MCP_URL),
        required_scopes=[DEMO_SCOPE],
        client_registration_options=ClientRegistrationOptions(
            enabled=False,
            valid_scopes=[DEMO_SCOPE],
            default_scopes=[DEMO_SCOPE],
        ),
        identity_assertion_enabled=True,
    )
    mcp = MCPServer("ema-id-jag-reference", auth=settings, auth_server_provider=provider)

    @mcp.tool(description="Return the user, client, and scopes carried through the EMA exchange.")
    def whoami() -> dict[str, object]:
        token = get_access_token()
        if token is None or token.subject is None:
            raise RuntimeError("authenticated access token was not available")
        return {
            "subject": token.subject,
            "client_id": token.client_id,
            "scopes": token.scopes,
            "resource": token.resource,
        }

    app = mcp.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    app.state.authorization_server = provider
    return app

