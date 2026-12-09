import os
from unittest import TestCase, skipUnless

from .graphhopper import GraphHopperProxy


class GraphHopperProxyTests(TestCase):
    @skipUnless(
        os.getenv("GRAPHHOPPER_API_KEY"),
        "requires GRAPHHOPPER_API_KEY",
    )
    def test_geocode_returns_live_graphhopper_result(self):
        proxy = GraphHopperProxy(timeout=10)

        result = proxy.call("geocode", {"q": "Paris"})

        self.assertTrue(result["results"])
        self.assertIn("hits", result["results"][0])
        self.assertTrue(result["results"][0]["hits"])
