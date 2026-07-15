from __future__ import annotations

import logging
import os

LOGGER_NAME = "app_service_ema_mcp"


def configure_telemetry() -> logging.Logger:
    connection_string = os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING")
    if connection_string:
        from azure.identity import ManagedIdentityCredential
        from azure.monitor.opentelemetry import configure_azure_monitor

        configure_azure_monitor(
            connection_string=connection_string,
            credential=ManagedIdentityCredential(),
            logger_name=LOGGER_NAME,
        )
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.INFO)
    return logger
