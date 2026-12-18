"""Shared HTTP request configuration for GeoNode outbound requests."""

from __future__ import annotations

import os
from typing import Any


def _as_bool(value: str | None, default: bool = True) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def get_requests_verify() -> bool | str:
    ca_bundle = os.getenv("REQUESTS_CA_BUNDLE") or os.getenv("SSL_CERT_FILE")
    if ca_bundle:
        return ca_bundle
    return _as_bool(os.getenv("REQUESTS_SSL_VERIFY"), default=True)


def get_requests_proxies() -> dict[str, str]:
    http_proxy = (
        os.getenv("HTTP_PROXY_URL")
        or os.getenv("HTTP_PROXY")
        or os.getenv("http_proxy")
    )
    https_proxy = (
        os.getenv("HTTPS_PROXY_URL")
        or os.getenv("HTTPS_PROXY")
        or os.getenv("https_proxy")
        or http_proxy
    )
    proxies: dict[str, str] = {}
    if http_proxy:
        proxies["http"] = http_proxy
    if https_proxy:
        proxies["https"] = https_proxy
    return proxies


def requests_kwargs() -> dict[str, Any]:
    kwargs: dict[str, Any] = {"verify": get_requests_verify()}
    proxies = get_requests_proxies()
    if proxies:
        kwargs["proxies"] = proxies
    return kwargs
