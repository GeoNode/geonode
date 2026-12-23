import json
import threading
import time
import uuid
from unittest.mock import Mock, patch

from django.test import RequestFactory, SimpleTestCase, override_settings

from geonode.api_proxy import graphhopper_endpoint, nominatim_endpoint
from geonode.api_proxies.base import ApiProxy, ApiProxyError, RateLimitError


class ApiProxyTests(SimpleTestCase):
    def setUp(self):
        self.url_pattern = f"https://proxy-test-{uuid.uuid4().hex}.example/{{endpoint}}"
        self.proxy = ApiProxy(
            authentication_url=None,
            url_pattern=self.url_pattern,
            rate_limits={"max_request": 5, "max_cost": 10},
        )

    @patch("geonode.api_proxies.base.requests.request")
    def test_get_uses_server_api_key_and_returns_json(self, request):
        response = Mock(status_code=200)
        response.json.return_value = {"hits": []}
        request.return_value = response
        self.proxy._wait_for_slot = Mock()
        self.proxy.api_key = "server-key"

        result = self.proxy.call(
            "geocode",
            {"q": "Paris", "key": "client-key"},
        )

        self.assertEqual(result, {"results": [{"hits": []}]})
        self.assertEqual(request.call_args.args[:2], ("GET", self.url_pattern.format(endpoint="geocode")))
        self.assertEqual(request.call_args.kwargs["params"]["key"], "server-key")

    def test_rejects_absolute_endpoint_urls(self):
        with self.assertRaisesRegex(ApiProxyError, "relative path"):
            self.proxy._url("https://example.com/geocode")

    def test_rejects_cost_above_policy_without_waiting(self):
        self.proxy._get_rate_limit_redis = Mock()

        with self.assertRaisesRegex(RateLimitError, "maximum cost"):
            self.proxy._wait_for_slot(11)

        self.proxy._get_rate_limit_redis.assert_not_called()

    @patch("geonode.api_proxies.base.time.sleep")
    def test_rate_limit_is_shared_between_proxy_instances(self, sleep):
        redis_client = Mock()
        redis_client.eval.side_effect = [(1, 0), (0, 20), (1, 0)]
        first = self.proxy
        second = ApiProxy(
            authentication_url=None,
            url_pattern=self.url_pattern,
            rate_limits={"max_request": 5, "max_cost": 10},
        )
        first._get_rate_limit_redis = Mock(return_value=redis_client)
        second._get_rate_limit_redis = Mock(return_value=redis_client)

        first._wait_for_slot(1)
        second._wait_for_slot(1)

        self.assertEqual(redis_client.eval.call_count, 3)
        first_keys = redis_client.eval.call_args_list[0].args[2:4]
        second_keys = redis_client.eval.call_args_list[1].args[2:4]
        self.assertEqual(first_keys, second_keys)
        sleep.assert_called_once_with(0.02)

    def test_async_job_can_be_polled_from_another_proxy_instance(self):
        stored_jobs = {}
        redis_client = Mock()
        redis_client.get.side_effect = stored_jobs.get
        redis_client.set.side_effect = lambda key, value, ex: stored_jobs.__setitem__(key, value)
        self.proxy._request = Mock(return_value={"ok": True})

        with patch.object(ApiProxy, "_get_rate_limit_redis", return_value=redis_client):
            submitted = self.proxy.call("lookup", asynchronous=True)
            other_instance = ApiProxy(
                authentication_url=None,
                url_pattern=self.url_pattern,
                rate_limits={"max_request": 5, "max_cost": 10},
            )
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline:
                status = other_instance.status(submitted["job_id"])
                if status["status"] in {"complete", "failed"}:
                    break
                threading.Event().wait(0.01)

        self.assertEqual(status["status"], "complete")
        self.assertEqual(status["result"], {"results": [{"ok": True}]})

    def test_post_rejects_non_object_json(self):
        request = RequestFactory().post(
            "/nominatim/endpoint",
            data=json.dumps(["Paris"]),
            content_type="application/json",
        )

        response = nominatim_endpoint(request)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            json.loads(response.content),
            {"error": "request parameters must be a JSON object"},
        )

    @override_settings(GRAPHHOPPER_API_KEY=None)
    def test_graphhopper_reports_missing_server_key_as_unavailable(self):
        request = RequestFactory().get("/graphhopper/endpoint")

        response = graphhopper_endpoint(request)

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            json.loads(response.content),
            {"error": "GraphHopper API key is not configured"},
        )
