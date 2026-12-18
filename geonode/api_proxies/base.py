"""Credential-aware API proxy with bounded request orchestration."""

from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin, urlparse

import redis
import requests
from django.conf import settings

from geonode.http_requests import requests_kwargs


class ApiProxyError(RuntimeError):
    pass


class ApiProxyConfigurationError(ApiProxyError):
    pass


class RateLimitError(ApiProxyError):
    pass


@dataclass(frozen=True)
class RateLimitPolicy:
    max_request: int = 1
    max_cost: int = 60

    @classmethod
    def from_dict(cls, value: dict[str, Any] | None) -> "RateLimitPolicy":
        value = value or {}
        return cls(
            max_request=max(1, int(value.get("max_request", 1))),
            max_cost=max(1, int(value.get("max_cost", 60))),
        )


class ApiProxy:
    """Base class for authenticated, anonymous, and API-key APIs."""

    _executor = ThreadPoolExecutor(max_workers=4)
    _job_ttl = 86400
    _rate_limit_redis: redis.Redis | None = None
    _rate_limit_redis_lock = threading.Lock()
    _rate_limit_script = """
local request_window = 1000
local cost_window = 60000
local now_parts = redis.call('TIME')
local now = now_parts[1] * 1000 + math.floor(now_parts[2] / 1000)

redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - request_window)
redis.call('ZREMRANGEBYSCORE', KEYS[2], '-inf', now - cost_window)

local request_count = redis.call('ZCARD', KEYS[1])
local cost_members = redis.call('ZRANGE', KEYS[2], 0, -1)
local used_cost = 0
for _, member in ipairs(cost_members) do
    used_cost = used_cost + tonumber(string.match(member, '^(%d+):'))
end

local request_limit = tonumber(ARGV[1])
local cost_limit = tonumber(ARGV[2])
local cost = tonumber(ARGV[3])
if request_count < request_limit and used_cost + cost <= cost_limit then
    redis.call('ZADD', KEYS[1], now, ARGV[4])
    redis.call('ZADD', KEYS[2], now, cost .. ':' .. ARGV[4])
    redis.call('PEXPIRE', KEYS[1], cost_window + request_window)
    redis.call('PEXPIRE', KEYS[2], cost_window + request_window)
    return {1, 0}
end

local request_wait = 0
if request_count >= request_limit then
    local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
    request_wait = request_window - (now - tonumber(oldest[2]))
end

local cost_wait = 0
if used_cost + cost > cost_limit then
    local oldest = redis.call('ZRANGE', KEYS[2], 0, 0, 'WITHSCORES')
    cost_wait = cost_window - (now - tonumber(oldest[2]))
end

return {0, math.max(1, request_wait, cost_wait)}
"""

    def __init__(
        self,
        authentication_url: str | None,
        username: str | None = None,
        password: str | None = None,
        api_key: str | None = None,
        url_pattern: str = "{endpoint}",
        auth_params: dict[str, Any] | None = None,
        token_field: str = "access_token",
        api_key_name: str = "key",
        rate_limits: dict[str, Any] | None = None,
        timeout: float = 30,
        token_ttl: int = 300,
        user_agent: str | None = None,
    ) -> None:
        self.authentication_url = authentication_url
        self.username = username
        self.password = password
        self.api_key = api_key
        self.url_pattern = url_pattern
        self.auth_params = auth_params or {}
        self.token_field = token_field
        self.api_key_name = api_key_name
        self.policy = RateLimitPolicy.from_dict(rate_limits)
        self.timeout = timeout
        self.token_ttl = token_ttl
        self.user_agent = user_agent
        self._token: str | None = None
        self._token_expires_at = 0.0

    def authenticate(self) -> str | None:
        if not self.authentication_url:
            return None
        payload = dict(self.auth_params)
        if self.username is not None:
            payload.setdefault("username", self.username)
        if self.password is not None:
            payload.setdefault("password", self.password)
        response = requests.post(
            self.authentication_url,
            json=payload,
            timeout=self.timeout,
            **requests_kwargs(),
        )
        response.raise_for_status()
        data = response.json()
        token = data
        for field in self.token_field.split("."):
            token = token[field]
        self._token = str(token)
        self._token_expires_at = time.monotonic() + self.token_ttl
        return self._token

    def get_token(self) -> str | None:
        if self.authentication_url and (not self._token or time.monotonic() >= self._token_expires_at):
            return self.authenticate()
        return self._token

    def _url(self, endpoint: str) -> str:
        if not isinstance(endpoint, str) or not endpoint or urlparse(endpoint).scheme or urlparse(endpoint).netloc:
            raise ApiProxyError("endpoint must be a relative path")
        if "{endpoint}" in self.url_pattern:
            return self.url_pattern.format(endpoint=endpoint.lstrip("/"))
        return urljoin(self.url_pattern.rstrip("/") + "/", endpoint.lstrip("/"))

    def _wait_for_slot(self, cost: int) -> None:
        if not isinstance(cost, int) or isinstance(cost, bool) or cost < 1:
            raise RateLimitError("cost must be a positive integer")
        if cost > self.policy.max_cost:
            raise RateLimitError("cost exceeds the configured maximum cost")

        service = self.url_pattern.rstrip("/")
        policy = f"{service}:{self.policy.max_request}:{self.policy.max_cost}"
        scope = hashlib.sha256(policy.encode("utf-8")).hexdigest()
        request_key = f"geonode:api-proxy:{scope}:requests"
        cost_key = f"geonode:api-proxy:{scope}:cost"

        while True:
            allowed, wait_ms = self._get_rate_limit_redis().eval(
                self._rate_limit_script,
                2,
                request_key,
                cost_key,
                self.policy.max_request,
                self.policy.max_cost,
                cost,
                uuid.uuid4().hex,
            )
            if int(allowed):
                return
            time.sleep(max(0.01, int(wait_ms) / 1000))

    @classmethod
    def _get_rate_limit_redis(cls) -> redis.Redis:
        if cls._rate_limit_redis is None:
            with cls._rate_limit_redis_lock:
                if cls._rate_limit_redis is None:
                    redis_url = getattr(settings, "REDIS_CACHE_URL", None) or settings.REDIS_SIGNALS_BROKER_URL
                    cls._rate_limit_redis = redis.Redis.from_url(
                        redis_url,
                        decode_responses=True,
                    )
        return cls._rate_limit_redis

    def _job_key(self, job_id: str) -> str:
        return f"geonode:api-proxy:jobs:{job_id}"

    def _get_job(self, job_id: str) -> dict[str, Any] | None:
        serialized = self._get_rate_limit_redis().get(self._job_key(job_id))
        return json.loads(serialized) if serialized else None

    def _set_job(self, job_id: str, job: dict[str, Any]) -> None:
        self._get_rate_limit_redis().set(
            self._job_key(job_id),
            json.dumps(job),
            ex=self._job_ttl,
        )

    def _request(
        self,
        endpoint: str,
        parameters: dict[str, Any],
        method: str,
        cost: int,
    ) -> Any:
        self._wait_for_slot(cost)
        headers = {"Accept": "application/json"}
        if self.user_agent:
            headers["User-Agent"] = self.user_agent
        token = self.get_token()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        params = dict(parameters)
        if self.api_key:
            params[self.api_key_name] = self.api_key
        for attempt in range(2):
            response = requests.request(
                method.upper(),
                self._url(endpoint),
                params=params if method.upper() == "GET" else None,
                json=params if method.upper() == "POST" else None,
                headers=headers,
                timeout=self.timeout,
                **requests_kwargs(),
            )
            if response.status_code != 401 or not self.authentication_url or attempt:
                break
            self._token = None
            self.authenticate()
            headers["Authorization"] = f"Bearer {self._token}"
        response.raise_for_status()
        data = response.json()
        return data if isinstance(data, dict) else {"results": data}

    def _batches(
        self,
        parameters: dict[str, Any],
        cost: int,
    ) -> list[dict[str, Any]]:
        list_parameters = [name for name, value in parameters.items() if isinstance(value, list)]
        if not list_parameters:
            return [parameters]
        lengths = {len(parameters[name]) for name in list_parameters}
        if len(lengths) > 1:
            raise ApiProxyError("all list-valued parameters must have the same length for automatic batching")
        values_count = lengths.pop()
        size = max(1, self.policy.max_cost // max(1, cost))
        return [
            dict(
                parameters,
                **{name: parameters[name][i : i + size] for name in list_parameters},
            )
            for i in range(0, values_count, size)
        ]

    def _estimated_remaining_seconds(self, remaining_requests: int) -> float:
        if remaining_requests <= 0:
            return 0.0
        return self.timeout + (remaining_requests - 1) * self.timeout

    def call(
        self,
        endpoint: str,
        parameters: dict[str, Any] | None = None,
        method: str = "GET",
        cost: int = 1,
        asynchronous: bool = False,
    ) -> dict[str, Any]:
        if not isinstance(method, str) or method.upper() not in {"GET", "POST"}:
            raise ApiProxyError("method must be GET or POST")
        if parameters is not None and not isinstance(parameters, dict):
            raise ApiProxyError("parameters must be an object")
        if not isinstance(cost, int) or isinstance(cost, bool) or cost < 1:
            raise RateLimitError("cost must be a positive integer")
        if cost > self.policy.max_cost:
            raise RateLimitError("cost exceeds the configured maximum cost")
        batches = self._batches(parameters or {}, cost)
        job_id = None

        def run() -> dict[str, Any]:
            results = []
            for index, batch in enumerate(batches):
                if job_id:
                    job = self._get_job(job_id)
                    if job:
                        job["remaining"] = len(batches) - index
                        self._set_job(job_id, job)
                results.append(self._request(endpoint, batch, method, cost))
            return {"results": results}

        if not asynchronous:
            return run()
        job_id = uuid.uuid4().hex
        self._set_job(
            job_id,
            {"status": "pending", "remaining": len(batches), "result": None},
        )

        def worker() -> None:
            job = self._get_job(job_id) or {}
            job.update(status="running")
            self._set_job(job_id, job)
            try:
                job = self._get_job(job_id) or {}
                job.update(result=run(), status="complete")
                self._set_job(job_id, job)
            except Exception as exc:
                job = self._get_job(job_id) or {}
                job.update(status="failed", error=str(exc))
                self._set_job(job_id, job)
            finally:
                job = self._get_job(job_id)
                if job:
                    job["remaining"] = 0
                    self._set_job(job_id, job)

        self._executor.submit(worker)
        return {
            "job_id": job_id,
            "status": "pending",
            "estimated_seconds": self._estimated_remaining_seconds(len(batches)),
        }

    def status(self, job_id: str) -> dict[str, Any]:
        job = self._get_job(job_id)
        if not job:
            raise ApiProxyError("unknown job")
        result = dict(job)
        if result["status"] in {"pending", "running"}:
            result["estimated_seconds"] = self._estimated_remaining_seconds(result["remaining"])
        return result
