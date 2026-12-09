# API proxies

GraphHopper requires a server-side API key. Set `GRAPHHOPPER_API_KEY` in the
GeoNode `.env` file; do not put the key in source code or client requests.
`NOMINATIM_USER_AGENT` is optional, but should identify the instance and give
a contact address.

Integration in this GeoNode project requires the proxy view routes in
`geonode/urls.py`, the settings in `geonode/settings.py`, and `graphhopper.com`
in `PROXY_ALLOWED_HOSTS`. These are already configured here. After changing
the `.env`, recreate the Django service so it loads the key.

Test the local endpoint:

```bash
curl --noproxy '*' "http://localhost/graphhopper/endpoint?endpoint=geocode&q=Paris"
```

Run the GraphHopper unit test from the GeoNode project root, with the key
available to the Django container:

```bash
docker compose exec django python -m unittest geonode.api_proxies.test_graph -v
```

Run the API proxy unit tests without making external API calls:

```bash
docker compose exec django python manage.py test geonode.api_proxies
```
