import json
import logging

from django.http import JsonResponse
from django.views.decorators.http import require_http_methods

from geonode.api_proxies import (
    ApiProxyError,
    ApiProxyConfigurationError,
    GraphHopperProxy,
    NominatimProxy,
)

logger = logging.getLogger(__name__)


def _parameters(request):
    if request.method == "POST":
        try:
            parameters = json.loads(request.body or "{}")
        except json.JSONDecodeError as exc:
            raise ApiProxyError("request body must be valid JSON") from exc
    else:
        parameters = request.GET.dict()
    if not isinstance(parameters, dict):
        raise ApiProxyError("request parameters must be a JSON object")
    return parameters


def _proxy_response(request, proxy, default_endpoint):
    parameters = _parameters(request)
    endpoint = parameters.pop("endpoint", default_endpoint)
    method = parameters.pop("method", request.method)
    asynchronous = str(parameters.pop("async", "false")).lower() == "true"
    job_id = parameters.pop("job_id", None)
    if job_id:
        return JsonResponse(proxy.status(job_id))
    return JsonResponse(
        proxy.call(
            endpoint,
            parameters,
            method=method,
            asynchronous=asynchronous,
        ),
        safe=False,
    )


@require_http_methods(["GET", "POST"])
def graphhopper_endpoint(request):
    try:
        return _proxy_response(request, GraphHopperProxy(), "geocode")
    except ApiProxyConfigurationError as exc:
        return JsonResponse({"error": str(exc)}, status=503)
    except (ApiProxyError, ValueError) as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    except Exception:
        logger.exception("GraphHopper proxy request failed")
        return JsonResponse({"error": "upstream API request failed"}, status=502)


@require_http_methods(["GET", "POST"])
def nominatim_endpoint(request):
    try:
        return _proxy_response(request, NominatimProxy(), "search")
    except (ApiProxyError, ValueError) as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    except Exception:
        logger.exception("Nominatim proxy request failed")
        return JsonResponse({"error": "upstream API request failed"}, status=502)
