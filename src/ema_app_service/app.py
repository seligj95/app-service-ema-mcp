from __future__ import annotations

import contextlib
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from .auth_context import principal_from_headers
from .telemetry import configure_telemetry

logger = configure_telemetry()
mcp = MCPServer("app-service-entra-governed-mcp")


def _transport_security() -> TransportSecuritySettings | None:
    hostname = os.getenv("WEBSITE_HOSTNAME")
    if not hostname:
        return None
    return TransportSecuritySettings(
        allowed_hosts=[hostname, f"{hostname}:*"],
        allowed_origins=[f"https://{hostname}"],
    )


@mcp.tool(description="Return the Microsoft Entra principal App Service Authentication validated.")
def whoami(ctx: Context) -> dict[str, object]:
    principal = principal_from_headers(ctx.headers or {})
    logger.info(
        "Authenticated MCP tool call",
        extra={
            "custom_dimensions": {
                "tool": "whoami",
                "tenant_id": principal.tenant_id,
                "client_id": principal.client_id,
                "subject": principal.subject,
            }
        },
    )
    return principal.as_dict()


@mcp.tool(description="Explain which authorization path protects this deployed MCP server.")
def authorization_model() -> dict[str, object]:
    return {
        "deployed_path": "Microsoft Entra OAuth access token validated by App Service Authentication",
        "protected_resource_metadata": True,
        "ema_id_jag": False,
        "why": (
            "The deployed path demonstrates Entra governance available today. "
            "The separate local EMA lab demonstrates the specification's ID-JAG exchange."
        ),
    }


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with contextlib.AsyncExitStack() as stack:
        await stack.enter_async_context(mcp.session_manager.run())
        yield


app = FastAPI(title="App Service EMA MCP reference", lifespan=lifespan)


@app.get("/", include_in_schema=False)
async def index() -> dict[str, str]:
    return {
        "name": "App Service EMA MCP reference",
        "mcp_endpoint": "/mcp",
        "authorization": "Microsoft Entra ID via App Service Authentication",
    }


@app.get("/health", include_in_schema=False)
async def health() -> dict[str, str]:
    return {"status": "ok"}


app.mount(
    "/",
    mcp.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        transport_security=_transport_security(),
    ),
)
