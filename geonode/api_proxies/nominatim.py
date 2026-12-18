import os

from django.conf import settings

from .base import ApiProxy


class NominatimProxy(ApiProxy):
    """Nominatim proxy using its public, anonymous endpoint."""

    def __init__(self, **kwargs):
        super().__init__(
            authentication_url=None,
            url_pattern=kwargs.pop(
                "url_pattern",
                "https://nominatim.openstreetmap.org/{endpoint}",
            ),
            rate_limits=kwargs.pop(
                "rate_limits",
                {"max_request": 1, "max_cost": 60},
            ),
            user_agent=kwargs.pop(
                "user_agent",
                getattr(
                    settings,
                    "NOMINATIM_USER_AGENT",
                    os.getenv(
                        "NOMINATIM_USER_AGENT",
                        getattr(settings, "GEONODE_USER_AGENT", "GeoNode"),
                    ),
                ),
            ),
            **kwargs,
        )
