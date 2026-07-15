from fastapi.testclient import TestClient
from mcp.server.transport_security import TransportSecuritySettings

from ema_app_service.app import _transport_security, app


def test_public_health_endpoint() -> None:
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_transport_security_defaults_to_localhost(monkeypatch) -> None:
    monkeypatch.delenv("WEBSITE_HOSTNAME", raising=False)
    assert _transport_security() is None


def test_transport_security_allows_only_app_service_hostname(monkeypatch) -> None:
    monkeypatch.setenv("WEBSITE_HOSTNAME", "app-example.azurewebsites.net")

    settings = _transport_security()

    assert isinstance(settings, TransportSecuritySettings)
    assert settings.allowed_hosts == [
        "app-example.azurewebsites.net",
        "app-example.azurewebsites.net:*",
    ]
    assert settings.allowed_origins == ["https://app-example.azurewebsites.net"]
