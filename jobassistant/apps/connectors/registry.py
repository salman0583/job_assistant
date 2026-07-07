"""
Connector registry. To add a new job source:
  1. Create a class in services/ that subclasses BaseJobConnector.
  2. Import and add it to CONNECTOR_REGISTRY below.
No changes are needed anywhere else (scheduler, DB, matching engine, email).
"""
from apps.connectors.services.arbeitnow import ArbeitnowConnector
from apps.connectors.services.remoteok import RemoteOKConnector
from apps.connectors.services.remotive import RemotiveConnector
from apps.connectors.services.adzuna import AdzunaConnector
from apps.connectors.services.jooble import JoobleConnector
from apps.connectors.services.greenhouse import GreenhouseConnector
from apps.connectors.services.lever import LeverConnector
from apps.connectors.services.rss_connector import RSSConnector

CONNECTOR_REGISTRY = [
    RemotiveConnector,
    RemoteOKConnector,
    ArbeitnowConnector,
    GreenhouseConnector,  # free, official, career-page-backed — auto-skips if no board tokens configured
    LeverConnector,       # same, for Lever-hosted career pages
    AdzunaConnector,      # auto-skips if ADZUNA_APP_ID / ADZUNA_APP_KEY are not configured
    JoobleConnector,      # auto-skips if JOOBLE_API_KEY is not configured
    RSSConnector,         # generic — configure feed URLs via RSS_FEED_URLS env var
]


def get_enabled_connectors():
    """Instantiates every registered connector whose JobSource row is enabled."""
    instances = []
    for connector_cls in CONNECTOR_REGISTRY:
        instance = connector_cls()
        if instance.source.is_enabled:
            instances.append(instance)
    return instances
