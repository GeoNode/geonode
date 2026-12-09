import os

from django.conf import settings

from .base import ApiProxy, ApiProxyConfigurationError


class GraphHopperProxy(ApiProxy):
    """GraphHopper proxy. The API key is supplied server-side via settings."""

    def __init__(self, **kwargs):
        api_key = kwargs.pop(
            "api_key",
            getattr(
                settings,
                "GRAPHHOPPER_API_KEY",
                os.getenv("GRAPHHOPPER_API_KEY"),
            ),
        )
        if not api_key:
            raise ApiProxyConfigurationError("GraphHopper API key is not configured")
        super().__init__(
            authentication_url=None,
            api_key=api_key,
            url_pattern=kwargs.pop(
                "url_pattern",
                "https://graphhopper.com/api/1/{endpoint}",
            ),
            rate_limits=kwargs.pop(
                "rate_limits",
                {"max_request": 5, "max_cost": 300},
            ),
            **kwargs,
        )
