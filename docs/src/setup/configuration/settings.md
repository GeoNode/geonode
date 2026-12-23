# Settings

Here’s a list of settings available in GeoNode and their default values.  This includes settings for some external applications that
GeoNode depends on.

For most of them, default values are good. Those should be changed only for advanced configurations in production or heavily hardened systems.

The most common ones can be set through ``environment`` variables to avoid touching the ``settings.py`` file at all.
This is a good practice and also the preferred one to configure GeoNode (and Django apps in general).
Whenever you need to change them, set the environment variable accordingly (where it is available) instead of overriding it through the ``local_settings``.


## A

**ACCESS_TOKEN_EXPIRE_SECONDS**

- Default: ``86400``
- Env: ``ACCESS_TOKEN_EXPIRE_SECONDS``

When a user logs into GeoNode, if no ``ACCESS_TOKEN`` exists, a new one will be created with a default expiration time of ``ACCESS_TOKEN_EXPIRE_SECONDS`` seconds (1 day by default).

**ACCOUNT_ADAPTER**

- Default: ``geonode.people.adapters.LocalAccountAdapter``

Custom GeoNode People (Users) Account Adapter.

**ACCOUNT_APPROVAL_REQUIRED**

- Default: ``False``
- Env: ``ACCOUNT_APPROVAL_REQUIRED``

If ``ACCOUNT_APPROVAL_REQUIRED`` equals ``True``, newly registered users must be activated by a superuser through the Admin gui, before they can access GeoNode.

**ACCOUNT_CONFIRM_EMAIL_ON_GET**

- Default: ``True``

This is a [django-allauth setting](https://django-allauth.readthedocs.io/en/latest/configuration.html#configuration)
It allows specifying the HTTP method used when confirming e-mail addresses.

**ACCOUNT_EMAIL_REQUIRED**

- Default: ``True``

This is deprecated.
Use ``ACCOUNT_SIGNUP_FIELDS`` instead.
It controls whether the user is required to provide an e-mail address upon registration.

**ACCOUNT_EMAIL_VERIFICATION**

- Default: ``optional``

This is a [django-allauth setting](https://django-allauth.readthedocs.io/en/latest/configuration.html#configuration)

**ACCOUNT_LOGIN_METHODS**

:   - Default ``{'email', 'username'}``
    - Env: ``ACCOUNT_LOGIN_METHODS``

This is a [django-allauth setting](https://docs.allauth.org/en/dev/account/configuration.html)
which controls which identifiers users can use to log in.

**ACCOUNT_LOGIN_REDIRECT_URL**


- Default: ``SITEURL``
- Env: ``LOGIN_REDIRECT_URL``

This is a [django-user-accounts setting](https://django-user-accounts.readthedocs.io/en/latest/settings.html)
It allows specifying the default redirect URL after a successful login.

**ACCOUNT_LOGOUT_REDIRECT_URL**


- Default: ``SITEURL``
- Env: ``LOGOUT_REDIRECT_URL``

This is a [django-user-accounts setting](https://django-user-accounts.readthedocs.io/en/latest/settings.html)
It allows specifying the default redirect URL after a successful logout.

**ACCOUNT_NOTIFY_ON_PASSWORD_CHANGE**


- Default: ``True``
- Env: ``ACCOUNT_NOTIFY_ON_PASSWORD_CHANGE``

This is a [django-user-accounts setting](https://django-user-accounts.readthedocs.io/en/latest/settings.html)

**ACCOUNT_OPEN_SIGNUP**


- Default: ``True``
- Env: ``ACCOUNT_OPEN_SIGNUP``

This is a [django-user-accounts setting](https://django-user-accounts.readthedocs.io/en/latest/settings.html)
Whether or not people are allowed to self-register to GeoNode or not.

**ACCOUNT_SIGNUP_FIELDS**

:   - Default ``['email*', 'username*', 'password1*', 'password2*']``
    - Env: ``ACCOUNT_SIGNUP_FIELDS``

This is a [django-allauth setting](https://docs.allauth.org/en/dev/account/configuration.html)
which controls which fields are shown during signup. Fields marked with ``*`` are required.

**ACCOUNT_SIGNUP_FORM_CLASS**


- Default: ``geonode.people.forms.AllauthReCaptchaSignupForm``
- Env: ``ACCOUNT_SIGNUP_FORM_CLASS``

Enabled only when the `recaptcha_enabled` option is `True`.

**ACTSTREAM_SETTINGS**


- Default:

```python
{
    'FETCH_RELATIONS': True,
    'USE_PREFETCH': False,
    'USE_JSONFIELD': True,
    'GFK_FETCH_DEPTH': 1,
}
```

Actstream Settings.


**ADDITIONAL_DATASET_FILE_TYPES**


External application can define additional supported file type other than the default one declared in the `SUPPORTED_DATASET_FILE_TYPES` .

The variable should be declared in this way in `settings.py` (or via application hook):


```python
ADDITIONAL_DATASET_FILE_TYPES=[
    {
    "id": "dummy_type",
    "label": "Dummy Type",
    "format": "dummy",
    "ext": ["dummy"]
    },
]
```

Please rely on geonode.tests.test_utils.TestSupportedTypes for an example

**ADMIN_IP_WHITELIST**


- Default: ``[]``

When this list is popuplated with a list of IPs or IP ranges (e.g. 192.168.1.0/24) requests from and admin user will be allowe only from IPs matching with the list.

**ADMIN_MODERATE_UPLOADS**


- Default: ``False``

When this variable is set to ``True``, every uploaded resource must be approved before becoming visible to the public users.

Until a resource is in ``PENDING APPROVAL`` state, only the superusers, owner and group members can access it, unless specific edit permissions have been set for other users or groups.

A ``Group Manager`` *can* approve the resource, but he cannot publish it whenever the setting ``RESOURCE_PUBLISHING`` is set to ``True``.
Otherwise, if ``RESOURCE_PUBLISHING`` is set to ``False``, the resource becomes accessible as soon as it is approved.

**ADMINS_ONLY_NOTICE_TYPES**


- Default: ``['monitoring_alert',]``

A list of notification labels that standard users should not either see or set.

Such notifications will be hidden from the notify settings page and automatically set to false for non-superusers.


**ADVANCED_EDIT_EXCLUDE_FIELD**

- Default: ``[]``

A list of element (item name) to exclude from the Advanced Edit page.

Example:

``ADVANCED_EDIT_EXCLUDE_FIELD=['title', 'keywords', 'tkeywords']``


**AGON_RATINGS_CATEGORY_CHOICES**


- Default:

```python
{
    "maps.Map": {
        "map": "How good is this map?"
    },
    "layers.Layer": {
        "layer": "How good is this layer?"
    },
    "documents.Document": {
        "document": "How good is this document?"
    }
}
```

**ALLOWED_DOCUMENT_TYPES**


- Default:

```python
['doc', 'docx', 'gif', 'jpg', 'jpeg', 'ods', 'odt', 'odp', 'pdf', 'png',
'ppt', 'pptx', 'rar', 'sld', 'tif', 'tiff', 'txt', 'xls', 'xlsx', 'xml',
'zip', 'gz', 'qml']
```

A list of acceptable file extensions that can be uploaded to the Documents app.

**ANONYMOUS_USER_ID**


- Default: ``-1``
- Env: ``ANONYMOUS_USER_ID``

The id of an anonymous user. This is an django-guardian setting.

**API_INCLUDE_REGIONS_COUNT**


- Default: ``False``
- Env: ``API_INCLUDE_REGIONS_COUNT``

If set to ``True``, a counter with the total number of available regions will be added to the API JSON Serializer.

**API_LIMIT_PER_PAGE**


- Default: ``200``
- Env: ``API_LIMIT_PER_PAGE``

The Number of items returned by the APIs 0 equals no limit. Different from ``CLIENT_RESULTS_LIMIT``, affecting the number of items per page in the resource list.

**API_LOCKDOWN**


- Default: ``True``
- Env: ``API_LOCKDOWN``

If this is set to ``True`` users must be authenticated to get search results when search for for users, groups, categories, regions, tags etc.
Filtering search results of Resourcebase-objects like Layers, Maps or Documents by one of the above types does not work.
Attention: If API_LOCKDOWN is set to ``False`` all details can be accessed by anonymous users.

**ASYNC_SIGNALS**


- Default: ``False``
- Env: ``ASYNC_SIGNALS``

If ``True``, GeoNode uses Redis (configured through the ``BROKER_URL`` environment variable) as the Celery message broker.
In this case Redis is also used as the backend for the ``default``, ``resources`` and ``services`` caches (see ``CACHES``).

**AUTH_EXEMPT_URLS**


- Default:

```python
(r'^/?$',
'/gs/*',
'/static/*',
'/o/*',
'/api/o/*',
'/api/roles',
'/api/adminRole',
'/api/users',
'/api/layers',)
```

A tuple of URL patterns that the user can visit without being authenticated.
This setting has no effect if ``LOCKDOWN_GEONODE`` is not True.  For example,
``AUTH_EXEMPT_URLS = ('/maps',)`` will allow unauthenticated users to
browse maps.

**AUTO_ASSIGN_REGISTERED_MEMBERS_TO_CONTRIBUTORS**


- Default: ``True``
- Env: ``AUTO_ASSIGN_REGISTERED_MEMBERS_TO_CONTRIBUTORS``

Assign **new** registered users to the contributors group. If set to `False` new registered members will not obtain automatic permissions to create and edit resources.

**AUTO_ASSIGN_REGISTERED_MEMBERS_TO_REGISTERED_MEMBERS_GROUP_NAME**


- Default: ``True``
- Env: ``AUTO_ASSIGN_REGISTERED_MEMBERS_TO_REGISTERED_MEMBERS_GROUP_NAME``

Auto assign users to a default ``REGISTERED_MEMBERS_GROUP_NAME`` private group after ``AUTO_ASSIGN_REGISTERED_MEMBERS_TO_REGISTERED_MEMBERS_GROUP_AT``.

**AUTO_ASSIGN_REGISTERED_MEMBERS_TO_REGISTERED_MEMBERS_GROUP_AT**


- Default: ``activation``
- Env: ``AUTO_ASSIGN_REGISTERED_MEMBERS_TO_REGISTERED_MEMBERS_GROUP_AT``
- Options: `"registration" | "activation" | "login"`

Auto assign users to a default `REGISTERED_MEMBERS_GROUP_NAME` private group after `"registration"`, `"activation"`, or `"login"`.

Notice that whenever ``ACCOUNT_EMAIL_VERIFICATION == True`` and ``ACCOUNT_APPROVAL_REQUIRED == False``, users will be able to register and they became ``active`` already, even if they won't be able to login until the email has been verified.


**AUTO_ASSIGN_RESOURCE_CREATOR_GROUPS_PERMISSIONS**

- Default: ``False``
- Env: ``AUTO_ASSIGN_RESOURCE_CREATOR_GROUPS_PERMISSIONS``

When this setting is enabled, GeoNode automatically assigns permissions to all groups that the resource creator belongs to when a new resource is created.

The permission level assigned to those groups is defined by ``RESOURCE_CREATOR_GROUPS_PERMISSIONS``.

This setting is applied only during resource creation.

**AUTO_ASSIGN_RESOURCE_OWNERSHIP_TO_ADMIN**

- Default: ``False``
- Env: ``AUTO_ASSIGN_RESOURCE_OWNERSHIP_TO_ADMIN``

When this setting is enabled, GeoNode automatically assigns ownership of newly created resources to an administrator instead of keeping the uploader as the resource owner.

The administrator user is defined by ``RESOURCE_OWNERSHIP_ADMIN_USERNAME``.

This setting is applied only during resource creation. The original uploader keeps ``manage`` permissions on the resource.

**AUTO_GENERATE_AVATAR_SIZES**


- Default: ``20, 30, 32, 40, 50, 65, 70, 80, 100, 140, 200, 240``

An iterable of integers representing the sizes of avatars to generate on upload. This can save rendering time later on if you pre-generate the resized versions.

**AVATAR_GRAVATAR_SSL**


- Default: ``False``
- Env: ``AVATAR_GRAVATAR_SSL``
- Options: `True | False`

Force SSL when loading fallback image from gravatar.com.

**AVATAR_DEFAULT_URL**


- Default: ``/geonode/img/avatar.png``
- Env: ``AVATAR_GRAVATAR_SSL``
- Options: `"filepath to image"`

Allows you to set a custom fallback image in case a user has not uploaded a profile image.
Needs `AVATAR_PROVIDERS` to be set correctly.

**AVATAR_PROVIDERS**


- Default:

```python
'avatar.providers.PrimaryAvatarProvider','avatar.providers.GravatarAvatarProvider','avatar.providers.DefaultAvatarProvider'
```

- Env: ``AVATAR_PROVIDERS``
- Options: `Avatar provider object`


This setting configures in which order gravatar images are loaded. A common use case is the use of a local image over a fallback image loaded from gravatar.com.
To do so you would change the order like:

```python
'avatar.providers.PrimaryAvatarProvider','avatar.providers.DefaultAvatarProvider','avatar.providers.GravatarAvatarProvider'
```

`DefaultAvatarProvider` before `GravatarAvatarProvider`.


## B

**BING_API_KEY**


- Default: ``None``
- Env: ``BING_API_KEY``

This property allows to enable a Bing Aerial background.

If using ``mapstore`` client library, make sure the ``MAPSTORE_BASELAYERS`` include the following:

```python
if BING_API_KEY:
    BASEMAP = {
    "type": "bing",
    "title": "Bing Aerial",
    "name": "AerialWithLabels",
    "source": "bing",
    "group": "background",
    "apiKey": "{{apiKey}}",
    "visibility": False
}
DEFAULT_MS2_BACKGROUNDS = [BASEMAP,] + DEFAULT_MS2_BACKGROUNDS
```

## C

**CACHES**


- Default:

```python
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "TIMEOUT": 600,
        "OPTIONS": {"MAX_ENTRIES": 10000},
    },
    "resources": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "TIMEOUT": 600,
        "OPTIONS": {"MAX_ENTRIES": 10000},
    },
    "services": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "TIMEOUT": 600,
        "OPTIONS": {"MAX_ENTRIES": 10000},
    },
}
```

A dictionary containing the settings for all caches to be used with Django.
This is a [Django setting](https://docs.djangoproject.com/en/5.2/ref/settings/#std:setting-CACHES)

By default, all caches use the Django local-memory backend, which is suitable only for development or single-process deployments.

When ``ASYNC_SIGNALS`` is ``True``, GeoNode stores its caches in Redis through [django-redis](https://github.com/jazzband/django-redis).

```python
CACHES["default"] = {
    "BACKEND": "django_redis.cache.RedisCache",
    "LOCATION": REDIS_CACHE_URL,
    "TIMEOUT": 300,
    "OPTIONS": {
        "CLIENT_CLASS": "django_redis.client.DefaultClient",
    },
}
CACHES["services"] = CACHES["default"].copy() | {"TIMEOUT": SERVICE_CACHE_EXPIRATION_TIME}
CACHES["resources"] = CACHES["default"].copy()
```


**CACHE_BUSTING_STATIC_ENABLED**


:   - Default ``False``
    - Env: ``CACHE_BUSTING_STATIC_ENABLED``

This is a [Django Compressed Manifet storage provided by WhiteNoise](http://whitenoise.evans.io/en/stable/django.html#add-compression-and-caching-support)
A boolean allowing you to enable the ``WhiteNoise CompressedManifestStaticFilesStorage storage``. This works only on a production system.

!!! Warning
    This works only if `DEBUG = False`


**CASCADE_WORKSPACE**


:   - Default ``geonode``
    - Env: ``CASCADE_WORKSPACE``


**CATALOGUE**


A dict with the following keys:

 ENGINE: The CSW backend (default is ``geonode.catalogue.backends.pycsw_local``)
 URL: The FULLY QUALIFIED base URL to the CSW instance for this GeoNode
 USERNAME: login credentials (if required)
 PASSWORD: login credentials (if required)

pycsw is the default CSW enabled in GeoNode. pycsw configuration directives
are managed in the PYCSW entry.

**CATALOGUE_METADATA_TEMPLATE**


- Default: ``catalogue/full_metadata.xml``

A string with the catalogue xml file needed for the metadata.

**CATALOGUE_METADATA_XSL**


- Default: ``'/static/metadataxsl/metadata.xsl```

A string pointing to the XSL used to transform the metadata XML into human readable HTML.

**CLIENT_RESULTS_LIMIT**


- Default: ``5``
- Env: ``CLIENT_RESULTS_LIMIT``

The Number of results per page listed in the GeoNode search pages. Different from ``API_LIMIT_PER_PAGE``, affecting the number of items returned by the APIs.

**CORS_ALLOW_ALL_ORIGINS**


- Default: ``False``
- Env: ``CORS_ALLOW_ALL_ORIGINS``

If set to true `Access-Control-Allow-Origin: *` header is set for any response. A safer option (not managed through env vars at the moment) is `CORS_ALLOWED_ORIGINS`, where a list of hosts can be configured, o `CORS_ALLOWED_ORIGIN_REGEXES`, where the list can contain regexes.
Notice that the Nginx in front of GeoNode always includes `Access-Control-Allow-Credentials true`. This must also taken into account when CORS is enabled. 

**CREATE_LAYER**


- Default: ``False``
- Env: ``CREATE_LAYER``

Enable the creaation of a new empty layer.

**CUSTOM_METADATA_SCHEMA**


- Default: ``{}``

If present, will extend the available metadata schema used for store
new value for each resource. By default override the existing one.
The expected schema is the same as the default

## D

**DATA_UPLOAD_MAX_NUMBER_FIELDS**


- Default: ``100000``

Maximum value of parsed attributes.


**DATASET_DOWNLOAD_HANDLERS**


- Default: ``[]``

Additional download handlers that provides a link to download the resource

**DEBUG**


- Default: ``False``
- Env: ``DEBUG``

One of the main features of debug mode is the display of detailed error pages. If your app raises an exception when DEBUG is True, Django will display a detailed traceback, including a lot of metadata about your environment, such as all the currently defined Django settings (from settings.py).
This is a [Django Setting](https://docs.djangoproject.com/en/3.2/ref/settings/#debug)

**DEFAULT_ANONYMOUS_PERMISSIONS**

:   - Default ``download``
    - Env: ``DEFAULT_ANONYMOUS_PERMISSIONS``

Defines the default compact permission level assigned to anonymous users when a new resource is created.

Supported values are:

- ``view``
- ``download``
- ``none``

If this setting is configured, GeoNode ignores the deprecated
``DEFAULT_ANONYMOUS_VIEW_PERMISSION`` and ``DEFAULT_ANONYMOUS_DOWNLOAD_PERMISSION``
settings, and logs a warning when they are also provided.

If this setting is not configured and legacy settings are provided, GeoNode maps
legacy values using this precedence:

- ``DEFAULT_ANONYMOUS_DOWNLOAD_PERMISSION=True`` -> ``download``
- ``DEFAULT_ANONYMOUS_VIEW_PERMISSION=True`` (while download is not true) -> ``view``
- otherwise -> ``none``

Example:

```python
DEFAULT_ANONYMOUS_PERMISSIONS = "download"
```

If an unsupported value is configured, GeoNode logs a warning and falls back to ``none``.

**DEFAULT_REGISTERED_MEMBERS_PERMISSIONS**

:   - Default ``download``
    - Env: ``DEFAULT_REGISTERED_MEMBERS_PERMISSIONS``

Defines the default compact permission level assigned to the registered members group when a new resource is created.

Supported values are:

- ``view``
- ``download``
- ``edit``
- ``manage``
- ``none``

When set to ``none``, no default permissions are assigned to the registered members group.

Example:

```python
DEFAULT_REGISTERED_MEMBERS_PERMISSIONS = "edit"
```

If an unsupported value is configured, GeoNode logs a warning and falls back to ``none``.

**DEFAULT_ANONYMOUS_DOWNLOAD_PERMISSION**

:   - Default:  ``None``
    - Env: ``DEFAULT_ANONYMOUS_DOWNLOAD_PERMISSION``

Deprecated. Use ``DEFAULT_ANONYMOUS_PERMISSIONS`` instead.

Whether uploaded resources should be downloadable by anonymous users by default.

This legacy setting is used only when ``DEFAULT_ANONYMOUS_PERMISSIONS`` is not configured.
When ``DEFAULT_ANONYMOUS_DOWNLOAD_PERMISSION`` is ``True``, GeoNode maps the anonymous
default compact permission to ``download``.


**DEFAULT_ANONYMOUS_VIEW_PERMISSION**

:   - Default:  ``None``
    - Env: ``DEFAULT_ANONYMOUS_VIEW_PERMISSION``

Deprecated. Use ``DEFAULT_ANONYMOUS_PERMISSIONS`` instead.

Whether uploaded resources should be visible to anonymous users by default.

This legacy setting is used only when ``DEFAULT_ANONYMOUS_PERMISSIONS`` is not configured. When ``DEFAULT_ANONYMOUS_DOWNLOAD_PERMISSION`` is ``False`` and ``DEFAULT_ANONYMOUS_VIEW_PERMISSION`` is ``True``, GeoNode treats the anonymous default compact permission as ``view``.



**DEFAULT_DATASET_DOWNLOAD_HANDLER**


- Default: ``geonode.layers.download_handler.DatasetDownloadHandler``

from GeoNode 4.2.x has bee introduced with this issue #11296 and later improved with this issue #11421 
the concept of Download Handler and ofc GeoNode provides a default implementation of it
which process the download via WPS

**DEFAULT_EXTRA_METADATA_SCHEMA**


- Default:

```json
{
  Optional("id"): int,
  "filter_header": object,
  "field_name": object,
  "field_label": object,
  "field_value": object
}
```

Define the default metadata schema used for add to the resource extra metadata without modify the actual model.
This schema is used as validation for the input metadata provided by the user

- `id`: (optional int): the identifier of the metadata. Optional for creation, required in Upgrade phase
- `filter_header`: (required object): Can be any type, is used to generate the facet filter header. Is also an identifier.
- `field_name`: (required object): name of the metadata field
- `field_label`: (required object): verbose string of the name. Is used as a label in the facet filters.
- `field_value`: (required object): metadata values

An example of metadata that can be ingested is the follow:

```json
[
    {
    "filter_header": "Bike Brand",
    "field_name": "name",
    "field_label": "Bike Name",
    "field_value": "KTM",
    },
    {
    "filter_header": "Bike Brand",
    "field_name": "name",
    "field_label": "Bike Name",
    "field_value": "Bianchi",
    }
]
```


**DEFAULT_LAYER_FORMAT**


- Default: ``image/vnd.jpeg-png``
- Env: ``DEFAULT_LAYER_FORMAT``

The default format for requested tile images.


**DEFAULT_MAP_CENTER**


- Default: ``(0, 0)``
- Env: ``DEFAULT_MAP_CENTER_X`` ``DEFAULT_MAP_CENTER_Y``

A 2-tuple with the latitude/longitude coordinates of the center-point to use
in newly created maps.

**DEFAULT_MAP_CRS**


- Default: ``EPSG:3857``
- Env: ``DEFAULT_MAP_CRS``

The default map projection.

**DEFAULT_MAP_ZOOM**


- Default: ``0``
- Env: ``DEFAULT_MAP_ZOOM``

The zoom-level to use in newly created maps.  This works like the OpenLayers
zoom level setting; 0 is at the world extent and each additional level cuts
the viewport in half in each direction.

**DEFAULT_MAX_PARALLEL_UPLOADS_PER_USER**


- Default: ``5``

When uploading datasets,
this value limits the number os parallel uploads.

The parallelism limit is set during installation using the value of this variable.
After installation, only an user with administrative rights can change it.
These limits can be changed in the admin panel or through the API.



**DEFAULT_MAX_UPLOAD_SIZE**


- Default: ``104857600`` (100 MB in bytes)

When uploading datasets or uploading documents,
the total size of the uploaded files is verified.

The size limits are set during installation using the value of this variable.
After installation, only an user with administrative rights can change it.
These limits can be changed in the admin panel or through the API.


**DEFAULT_SEARCH_SIZE**


:   - Default ``10``
    - Env: ``DEFAULT_SEARCH_SIZE``

An integer that specifies the default search size when using ``geonode.search`` for querying data.

**DEFAULT_WORKSPACE**


:   - Default ``geonode``
    - Env: ``DEFAULT_WORKSPACE``

The standard GeoServer workspace.

**DISPLAY_WMS_LINKS**


:   - Default ``True``
    - Env: ``DISPLAY_WMS_LINKS``

If set to False direct WMS link to GeoServer is hidden.

**DISPLAY_ORIGINAL_DATASET_LINK**


- Default: ``True``
- Env: ``DISPLAY_ORIGINAL_DATASET_LINK``

If set to False original dataset download is hidden.

**DOWNLOAD_FORMATS_METADATA**

Specifies which metadata formats are available for users to download.

- Default:

```python
DOWNLOAD_FORMATS_METADATA = [
    'Atom', 'DIF', 'Dublin Core', 'ebRIM', 'FGDC', 'ISO',
]
```

**DOWNLOAD_FORMATS_VECTOR**

Specifies which formats for vector data are available for users to download.

- Default:

```python
DOWNLOAD_FORMATS_VECTOR = [
    'JPEG', 'PDF', 'PNG', 'Zipped Shapefile', 'GML 2.0', 'GML 3.1.1', 'CSV',
    'Excel', 'GeoJSON', 'KML', 'View in Google Earth', 'Tiles',
]
```

**DOWNLOAD_FORMATS_RASTER**

Specifies which formats for raster data are available for users to download.

- Default:

```python
DOWNLOAD_FORMATS_RASTER = [
    'JPEG', 'PDF', 'PNG', 'Tiles',
]
```

## E

**EMAIL_ENABLE**

- Default: ``False``

Options:

- EMAIL_BACKEND - Default:  ``django.core.mail.backends.smtp.EmailBackend``
- EMAIL_HOST - Default:  ``localhost``
- EMAIL_PORT - Default:  ``25``
- EMAIL_HOST_USER -  Default:  ``''``
- EMAIL_HOST_PASSWORD - Default:  ``''``
- EMAIL_USE_TLS - Default:  ``False``
- EMAIL_USE_SSL - Default:  ``False``
- DEFAULT_FROM_EMAIL - Default:  ``GeoNode <no-reply@geonode.org>``

To send email through Microsoft 365 via the Microsoft Graph ``sendMail`` API
instead of SMTP, set ``EMAIL_BACKEND`` to
``geonode.email_backends.ms_graph_backend.MicrosoftGraphEmailBackend`` and
configure:

- EMAIL_MS_GRAPH_TENANT_ID - Azure AD tenant (directory) ID
- EMAIL_MS_GRAPH_CLIENT_ID - App registration client ID
- EMAIL_MS_GRAPH_CLIENT_SECRET - App registration client secret value
- EMAIL_MS_GRAPH_FROM - Bare email address of the sender mailbox; falls back to ``DEFAULT_FROM_EMAIL``

The configured ``EMAIL_MS_GRAPH_FROM`` is always used as the sender
regardless of any per-message ``from_email``. The display name shown to
recipients comes from the mailbox's Azure AD configuration.

**EPSG_CODE_MATCHES**


- Default:

```python
{
    'EPSG:4326': '(4326) WGS 84',
    'EPSG:900913': '(900913) Google Maps Global Mercator',
    'EPSG:3857': '(3857) WGS 84 / Pseudo-Mercator',
    'EPSG:3785': '(3785 DEPRECATED) Popular Visualization CRS / Mercator',
    'EPSG:32647': '(32647) WGS 84 / UTM zone 47N',
    'EPSG:32736': '(32736) WGS 84 / UTM zone 36S'
}
```

Supported projections human readable descriptions associated to their EPSG Codes.
This list will be presented to the user during the upload process whenever GeoNode won't be able to recognize a suitable projection.
Those codes should be aligned to the `UPLOADER` ones and available in GeoServer also.

**EXTRA_METADATA_SCHEMA**


:   - Default:
    ```python
    EXTRA_METADATA_SCHEMA = {**{
    "map": os.getenv('MAP_EXTRA_METADATA_SCHEMA', DEFAULT_EXTRA_METADATA_SCHEMA),
    "layer": os.getenv('DATASET_EXTRA_METADATA_SCHEMA', DEFAULT_EXTRA_METADATA_SCHEMA),
    "document": os.getenv('DOCUMENT_EXTRA_METADATA_SCHEMA', DEFAULT_EXTRA_METADATA_SCHEMA),
    "geoapp": os.getenv('GEOAPP_EXTRA_METADATA_SCHEMA', DEFAULT_EXTRA_METADATA_SCHEMA)
    }, **CUSTOM_METADATA_SCHEMA}
    ```
Variable used to actually get the expected metadata schema for each resource_type.
In this way, each resource type can have a different metadata schema

## F

**FREETEXT_KEYWORDS_READONLY**


:   - Default ``False``
    - Env: ``FREETEXT_KEYWORDS_READONLY``

Make Free-Text Keywords writable from users. Or read-only when set to False.


**FACET_PROVIDERS**


:   - Default ``pre filled list of providers``
    - Env: ``FACET_PROVIDERS``

Contains the list of the providers available to perform an serve the facets. 
In case the user wants remove a facets, is enough to remove the path 
of the proider from the list


## G

**GEOSERVER_ADMIN_USER**


:   - Default ``admin``
    - Env: ``GEOSERVER_ADMIN_PASSWORD``

The geoserver admin username.

**GEOSERVER_ADMIN_PASSWORD**


:   - Default ``geoserver``
    - Env: ``GEOSERVER_ADMIN_USER``

The GeoServer admin password.

**GEOSERVER_LOCATION**


:   - Default ``http://localhost:8080/geoserver/``
    - Env: ``GEOSERVER_LOCATION``

Url under which GeoServer is available.

**GEOSERVER_PUBLIC_HOST**


:   - Default ``SITE_HOST_NAME`` (Variable)
    - Env: ``GEOSERVER_PUBLIC_HOST``

Public hostname under which GeoServer is available.

**GEOSERVER_PUBLIC_LOCATION**


:   - Default ``SITE_HOST_NAME`` (Variable)
    - Env: ``GEOSERVER_PUBLIC_LOCATION``

Public location under which GeoServer is available.

**GEOSERVER_PUBLIC_PORT**


:   - Default ``8080 (Variable)``
    - Env: ``GEOSERVER_PUBLIC_PORT``


Public Port under which GeoServer is available.

**GEOSERVER_WEB_UI_LOCATION**


:   - Default ``GEOSERVER_PUBLIC_LOCATION (Variable)``
    - Env: ``GEOSERVER_WEB_UI_LOCATION``

Public location under which GeoServer is available.

**GROUP_PRIVATE_RESOURCES**


:   - Default ``False``
    - Env: ``GROUP_PRIVATE_RESOURCES``

If this option is enabled, Resources belonging to a Group won't be visible by others

## I

**IMPORTER HANDLERS**


:   - Default ``pre filled list of handlers``
    - Env: ``IMPORTER_HANDLERS``

Contains the list of the handlers available to perform an import of a resource. 
In case the user wants to drop the support during the import phase, is enough to
remove the path of the Handler from the list

**IMPORTER HOOK SUBSCRIBERS**


:   - Default ``[]``
    - Env: ``IMPORTER_HOOK_SUBSCRIBERS``

List of the dotted paths of the classes subscribing to the importer lifecycle events (`started`, `completed`, `partially_failed`, `failed`). Each class must subclass `geonode.upload.hooks.BaseImporterSubscriber` and is registered at startup. See [Importer hooks](../../development/importer_hooks.md).

## L

**LOCKDOWN_GEONODE**


:   - Default ``False``
    - Env: ``LOCKDOWN_GEONODE``

By default, the GeoNode application allows visitors to view most pages without being authenticated. If this is set to ``True``
users must be authenticated before accessing URL routes not included in ``AUTH_EXEMPT_URLS``.

**LOGIN_URL**


:   - Default ``{}account/login/'.format(SITEURL)``
    - Env: ``LOGIN_URL``

The URL where requests are redirected for login.


**LOGOUT_URL**


:   - Default ``{}account/login/'.format(SITEURL)``
    - Env: ``LOGOUT_URL``

The URL where requests are redirected for logout.

## M

**MAPSTORE_BASELAYERS**


:   - Default

```python
[
    {
        "type": "osm",
        "title": "Open Street Map",
        "name": "mapnik",
        "source": "osm",
        "group": "background",
        "visibility": True
    }, 
    {
        "type": "tileprovider",
        "title": "OpenTopoMap",
        "provider": "OpenTopoMap",
        "name": "OpenTopoMap",
        "source": "OpenTopoMap",
        "group": "background",
        "visibility": False
    }, 
    {
        "type": "wms",
        "title": "Sentinel-2 cloudless - https://s2maps.eu",
        "format": "image/jpeg",
        "id": "s2cloudless",
        "name": "s2cloudless:s2cloudless",
        "url": "https://maps.geo-solutions.it/geoserver/wms",
        "group": "background",
        "thumbURL": "%sstatic/mapstorestyle/img/s2cloudless-s2cloudless.png" % SITEURL,
        "visibility": False
    }, 
    {
        "source": "ol",
        "group": "background",
        "id": "none",
        "name": "empty",
        "title": "Empty Background",
        "type": "empty",
        "visibility": False,
        "args": ["Empty Background", {"visibility": False}]
    }
]
```

Allows to specify which backgrounds MapStore should use. The parameter ``visibility`` for a layer, specifies which one is the default one.

A sample configuration using the Bing background without OpenStreetMap, could be the following one:

```python
[
    {
        "type": "bing",
        "title": "Bing Aerial",
        "name": "AerialWithLabels",
        "source": "bing",
        "group": "background",
        "apiKey": "{{apiKey}}",
        "visibility": True
    }, 
    {
        "type": "tileprovider",
        "title": "OpenTopoMap",
        "provider": "OpenTopoMap",
        "name": "OpenTopoMap",
        "source": "OpenTopoMap",
        "group": "background",
        "visibility": False
    },
    {
        "type": "wms",
        "title": "Sentinel-2 cloudless - https://s2maps.eu",
        "format": "image/jpeg",
        "id": "s2cloudless",
        "name": "s2cloudless:s2cloudless",
        "url": "https://maps.geo-solutions.it/geoserver/wms",
        "group": "background",
        "thumbURL": "%sstatic/mapstorestyle/img/s2cloudless-s2cloudless.png" % SITEURL,
        "visibility": False
    },
    {
        "source": "ol",
        "group": "background",
        "id": "none",
        "name": "empty",
        "title": "Empty Background",
        "type": "empty",
        "visibility": False,
        "args": ["Empty Background", {"visibility": False}]
    }
]
```
!!! Warning
    To use a Bing background, you need to correctly set and provide a valid `BING_API_KEY`.

**MAX_DOCUMENT_SIZE**


- Default: ``2``
- Env: ``MAX_DOCUMENT_SIZE``

Allowed size for documents in MB.

**METADATA_PARSERS**

It is possible to define multiple XML parsers for ingesting XML during layer upload.

The variable should be declared in this way inside the `settings.py`:

`METADATA_PARSERS = ['list', 'of', 'parsing', 'functions']`

If you want to always use the default metadata parser and after use your own, the variable must be set with first value as `__DEFAULT__`
Example:

`METADATA_PARSERS = ['__DEFAULT__', 'custom_parsing_function]`

If not set, the system will use the `__DEFAULT__` parser.

The custom parsing function must be accept in input 6 parameter that are:

- `exml` (xmlfile)
- `uuid` (str)
- `vals` (dict)
- `regions` (list)
- `keywords` (list)
- `custom` (dict)

If you want to use your parser after the default one, here is how the variable are populated:

- `exml`: the XML file to parse
- `uuid`: the UUID of the layer
- `vals`: Dictionary of information that belong to ResourceBase
- `regions`: List of regions extracted from the XML
- `keywords`: List of dict of keywords already divided between free-text and thesarus
- `custom`: Custom varible

!!! Note
    the keywords must be in a specific format, since later this dict, will be ingested by the `KeywordHandler` which will assign the keywords/thesaurus to the layer.

```python
{
"keywords": [list_of_keyword_extracted],
"thesaurus": {"date": None, "datetype": None, "title": None}, # thesaurus informations
"type": theme,  #extracted theme if present
}
```
Here is an example of expected parser function

```python
def custom_parsing_function(exml, uuid, vals, regions, keywords, custom):
# Place here your code
return uuid, vals, regions, keywords, custom
```
For more information, please rely to `TestCustomMetadataParser` which contain a smoke test to explain the functionality


**METADATA_STORERS**

:   Is possible to define multiple Layer storer during the layer upload.

The variable should be declared in this way:

`METADATA_STORERS = ['custom_storer_function']`

NOTE: By default the Layer is always saved with the default behaviour.

The custom storer function must be accept 2 input parameter that are:

- `layer` (layer model instance)
- `custom` (dict)

Here is how the variable are populated by default:

- `layer`: (layer model instance) that we wanto to change
- `custom`: custom dict populated by the parser

Here is an example of expected storer function

```python
def custom_storer_function(layer, custom):
# do something here
pass
```

For more information, please rely to `TestMetadataStorers` which contain a smoke test to explain the functionality


**METADATA_TRACK_CHANGES**

- Default: ``False``
- Env: ``METADATA_TRACK_CHANGES``

When this setting is enabled, every metadata save is compared with the state preceding it, and the
difference is recorded along with the user who requested it.

Computing the difference means reading the metadata of the resource once more, which is why the
tracking is opt-in.

The user is the one declared by the code performing the change:

```python
from geonode.metadata.tracking.operation import metadata_tracker

with metadata_tracker(user):
    resource_manager.update(...)
```

Whatever happens inside the block, however many saves it takes, is recorded as a single change.
Changes performed outside of any such block are still recorded, one per save, under the user
configured by ``METADATA_TRACK_DEFAULTUSER``, and a warning naming the caller is logged.

**METADATA_TRACK_DEFAULTUSER**

- Default: ``admin``
- Env: ``METADATA_TRACK_DEFAULTUSER``

Changes performed by code that does not declare who requested them are recorded under this user.

The configured user must exist, otherwise those changes can not be recorded at all.


**MISSING_THUMBNAIL**


:   Default:  ``geonode/img/missing_thumb.png``

The path to an image used as thumbnail placeholder.


**MODIFY_TOPICCATEGORY**


:   Default:  ``False``

Metadata Topic Categories list should not be modified, as it is strictly defined
by ISO (See: http://www.isotc211.org/2005/resources/Codelist/gmxCodelists.xml
and check the <CodeListDictionary gml:id="MD_MD_TopicCategoryCode"> element).

Some customization is still possible changing the is_choice and the GeoNode
description fields.

In case it is necessary to add/delete/update categories, it is
possible to set the MODIFY_TOPICCATEGORY setting to True.

## N

**NOTIFICATION_ENABLED**


:   - Default ``True``
    - Env: ``NOTIFICATION_ENABLED``

Enable or disable the notification system.

## P

**PROXY_ALLOWED_HOSTS**


:   Default:  `()` (Empty tuple)

A tuple of strings representing the host/domain names that GeoNode can proxy requests to. This is a security measure
to prevent an attacker from using the GeoNode proxy to render malicious code or access internal sites.

Values in this tuple can be fully qualified names (e.g. 'www.geonode.org'), in which case they will be matched against
the request’s Host header exactly (case-insensitive, not including port). A value beginning with a period can be used
as a subdomain wildcard: `.geonode.org` will match `geonode.org`, `www.geonode.org`, and any other subdomain of
geonode.org. A value of '*' will match anything and is not recommended for production deployments.


**PROXY_URL**


:   Default: ``/proxy/?url=``

The URL to a proxy that will be used when making client-side requests in GeoNode.  By default, the
internal GeoNode proxy is used but administrators may favor using their own, less restrictive proxies.


**PYCSW**


:   A dict with pycsw's configuration with two possible keys CONFIGURATION and FILTER.

`CONFIGURATION`: Of note are the sections ``metadata:main`` to set CSW server metadata and ``metadata:inspire``
to set INSPIRE options.  Setting ``metadata:inspire['enabled']`` to ``true``
will enable INSPIRE support.   Server level configurations can be overridden
in the ``server`` section.  See http://docs.pycsw.org/en/latest/configuration.html
for full pycsw configuration details.

`FILTER`: Optional settings in order to add a filter to the CSW filtering.
The filter follow the django orm structure and must be a `ResourceBase` field/related field.
By default CSW will filter only for `layer` resource_type

Example of PYCSW configuration.
```python
PYCSW: {
    'CONFIGURATION': {...},
    'FILTER': {'resource_type__in':['layer'] }
}
```

## R

**RECAPTCHA_ENABLED**

:   - Default ``False``
    - Env: ``RECAPTCHA_ENABLED``

Allows enabling reCaptcha field on signup form.
Valid Captcha Public and Private keys will be needed as specified here https://pypi.org/project/django-recaptcha/#installation

You will need to generate a keys pair for ``reCaptcha v2`` for your domain from https://www.google.com/recaptcha/admin/create


**RECAPTCHA_PUBLIC_KEY**

:   - Default ``geonode_RECAPTCHA_PUBLIC_KEY``
    - Env: ``RECAPTCHA_PUBLIC_KEY``

You will need to generate a keys pair for ``reCaptcha v2`` for your domain from https://www.google.com/recaptcha/admin/create

**RECAPTCHA_PRIVATE_KEY**


:   - Default ``geonode_RECAPTCHA_PRIVATE_KEY``
    - Env: ``RECAPTCHA_PRIVATE_KEY``

You will need to generate a keys pair for ``reCaptcha v2`` for your domain from https://www.google.com/recaptcha/admin/create


**REDIS_LOCK_EXPIRE**

:   - Default ``3600``
    - Env: ``REDIS_LOCK_EXPIRE``

Expiration time, in seconds, of the Redis based locks used to prevent concurrent executions of the same asynchronous task.
The locks are stored in the Redis database ``3`` of the broker defined by ``BROKER_URL`` (e.g. ``redis://localhost:6379/3``).

**REDIS_LOCK_TIMEOUT**

:   - Default ``10``
    - Env: ``REDIS_LOCK_TIMEOUT``

Time, in seconds, to wait while trying to acquire a Redis based lock.

**REGISTERED_MEMBERS_GROUP_NAME**

:   - Default ``registered-members``
    - Env: ``REGISTERED_MEMBERS_GROUP_NAME``

Used by ``AUTO_ASSIGN_REGISTERED_MEMBERS_TO_REGISTERED_MEMBERS_GROUP_NAME`` settings.

**REGISTERED_MEMBERS_GROUP_TITLE**


:   - Default ``Registered Members``
    - Env: ``REGISTERED_MEMBERS_GROUP_TITLE``

Used by ``AUTO_ASSIGN_REGISTERED_MEMBERS_TO_REGISTERED_MEMBERS_GROUP_NAME`` settings.

**REGISTRATION_OPEN**


:   Default:  ``False``

A boolean that specifies whether users can self-register for an account on your site.

**RESOURCE_CLONE_INCOMING_LINKS**

:   - Default ``False``
    - Env: ``RESOURCE_CLONE_INCOMING_LINKS``

When a resource is cloned, its clone is always related to the same resources its source is related to.
The resources that are related *to the source* are left untouched by default.

When this setting is ``True``, those resources get related to the clone as well, but only the ones whose
metadata can be edited by the user who is cloning (``change_resourcebase_metadata`` permission).

The links set from the metadata editor (``metadata_schema`` relation type) follow the same rule.

**RESOURCE_PUBLISHING**


:   Default:  ``False``

By default, the GeoNode application allows GeoNode staff members to
publish/unpublish resources.
By default, resources are published when created. When this setting is set to
True the staff members will be able to unpublish a resource (and eventually
publish it back).

**RESOURCE_CREATOR_GROUPS_PERMISSIONS**

:   - Default ``view``
    - Env: ``RESOURCE_CREATOR_GROUPS_PERMISSIONS``

Defines the compact permission level assigned to the groups of the resource creator when ``AUTO_ASSIGN_RESOURCE_CREATOR_GROUPS_PERMISSIONS`` is enabled.

Supported values are:

- ``view``
- ``download``
- ``edit``
- ``manage``

Example:

```python
AUTO_ASSIGN_RESOURCE_CREATOR_GROUPS_PERMISSIONS = True
RESOURCE_CREATOR_GROUPS_PERMISSIONS = "download"
```

If an unsupported value is configured, GeoNode logs a warning and falls back to ``view``.

**RESOURCE_OWNERSHIP_ADMIN_USERNAME**

:   - Default ``admin``
    - Env: ``RESOURCE_OWNERSHIP_ADMIN_USERNAME``

Defines the username of the administrator that should become the owner of newly created resources when ``AUTO_ASSIGN_RESOURCE_OWNERSHIP_TO_ADMIN`` is enabled.

The configured user must exist and must be a superuser.

Example:

```python
AUTO_ASSIGN_RESOURCE_OWNERSHIP_TO_ADMIN = True
RESOURCE_OWNERSHIP_ADMIN_USERNAME = "admin"
```

With this configuration, when a user creates a resource, GeoNode assigns the resource ownership to the configured administrator and grants ``manage`` permissions to the original uploader.

If ``RESOURCE_OWNERSHIP_ADMIN_USERNAME`` is not set, GeoNode defaults to ``admin``.


## S

**SAFE_URL_TRUSTED_HOSTS**


:   - Default: ``[]``
    - Env: ``SAFE_URL_TRUSTED_HOSTS``

A list of trusted hosts that bypass GeoNode's URL safety validation. The most common use case is allowing connections to remote services hosted on private networks (e.g. corporate intranet, VPN). Hosts resolving to loopback, link-local, multicast or reserved IP addresses, as well as hosts not resolvable via public DNS, are also blocked by default and can be allowed through this setting.

Hosts must be specified in ``domain:port`` format. Standard ports (``80`` for HTTP, ``443`` for HTTPS) are inferred automatically from the URL scheme, so they must still be listed explicitly in this setting.

Example:

```python
SAFE_URL_TRUSTED_HOSTS = ['internal.geoserver.example.com:8443', 'internal.geoserver.example.com:443']
```

!!! warning
    Only add hosts you fully trust.

**SEARCH_FILTERS**


:   - Default;
        - `TEXT_ENABLED`: `True`,
        - `TYPE_ENABLED`: `True`,
        - `CATEGORIES_ENABLED`: `True`,
        - `OWNERS_ENABLED`: `True`,
        - `KEYWORDS_ENABLED`: `True`,
        - `H_KEYWORDS_ENABLED`: `True`,
        - `T_KEYWORDS_ENABLED`: `True`,
        - `DATE_ENABLED`: `True`,
        - `REGION_ENABLED`: `True`,
        - `EXTENT_ENABLED`: `True`,

Enabled Search Filters for filtering resources.


**SERVICES_TYPE_MODULES**

:   It's possible to define multiple Service Types Modules for custom service type with it's own Handler.

The variable should be declared in this way in `settings.py`:

`SERVICES_TYPE_MODULES = [ 'path.to.module1','path.to.module2', ... ]`

Default service types are already included

Inside each module in the list we need to define a variable:

```python
"services_type" = {
    "<key_of_service_type>": {
    "OWS": True/False,
    "handler": "<path.to.Handler>",
    "label": "<label to show in remote service page>",
    "management_view": "<path.to.view>"
}
}
```

the `key_of_service_type` is just an identifier to assign at the service type.
`OWS` is True if the service type is an OGC Service Compliant.
The `handler` key must contain the path to the class who will provide all methods to manage the service type
The `label` is what is shown in the service form when adding a new service.
The `management_view`, if exists, must contain the path to the method where the management page is opened.

**SERVICE_UPDATE_INTERVAL**


:   - Default ``0``

The Interval services are updated.

**SHOW_PROFILE_EMAIL**


:   Default:  ``False``

A boolean which specifies whether to display the email in the user’s profile.

**SITE_HOST_NAME**


:   - Default ``localhost``
    - Env: ``SITE_HOST_NAME``

The hostname used for GeoNode.

**SITE_HOST_PORT**


:   - Default ``8000``
    - Env: ``SITE_HOST_PORT``

The Site hostport.

**SITEURL**


:   Default:  ``'http://localhost:8000/'``

A base URL for use in creating absolute links to Django views and generating links in metadata.

**SIZE_RESTRICTED_FILE_UPLOAD_ELEGIBLE_URL_NAMES**


:   Default:  ``'("data_upload", "uploads-upload", "document_upload",)'``

Rappresent the list of the urls basename that are under file_size restriction

**SOCIALACCOUNT_AUTO_SIGNUP**


:   Default:  ``True``

Attempt to bypass the signup form by using fields (e.g. username, email) retrieved from the social account provider.
This is a [Django-allauth setting](https://django-allauth.readthedocs.io/en/latest/configuration.html)


**SOCIALACCOUNT_WITH_GEONODE_LOCAL_SINGUP**


:   Default:  ``True``

Variable which controls displaying local account registration form. By default form is visible


**SEARCH_RESOURCES_EXTENDED**


:   Default:  ``True``

This will extend search with additinoal properties. By default its on and search engine will check resource title or purpose or abstract.
When set to False just title lookup is performed.

**SUPPORTED_DATASET_FILE_TYPES**


:   - Default:
    ```python
    SUPPORTED_DATASET_FILE_TYPES = [
        {
            "id": "shp",
            "label": "ESRI Shapefile",
            "format": "vector",
            "ext": ["shp"],
            "requires": ["shp", "prj", "dbf", "shx"],
            "optional": ["xml", "sld"]
        },
        {
            "id": "tiff",
            "label": "GeoTIFF",
            "format": "raster",
            "ext": ["tiff", "tif"],
            "mimeType": ["image/tiff"],
            "optional": ["xml", "sld"]
        },
        {
            "id": "csv",
            "label": "Comma Separated Value (CSV)",
            "format": "vector",
            "ext": ["csv"],
            "mimeType": ["text/csv"],
            "optional": ["xml", "sld"]
        },
        {
            "id": "zip",
            "label": "Zip Archive",
            "format": "archive",
            "ext": ["zip"],
            "mimeType": ["application/zip"],
            "optional": ["xml", "sld"]
        },
        {
            "id": "xml",
            "label": "XML Metadata File",
            "format": "metadata",
            "ext": ["xml"],
            "mimeType": ["application/json"],
            "needsFiles": ["shp", "prj", "dbf", "shx", "csv", "tiff", "zip", "sld"]
        },
        {
            "id": "sld",
            "label": "Styled Layer Descriptor (SLD)",
            "format": "metadata",
            "ext": ["sld"],
            "mimeType": ["application/json"],
            "needsFiles": ["shp", "prj", "dbf", "shx", "csv", "tiff", "zip", "xml"]
        }
    ]
    ```

Rappresent the list of the supported file type in geonode that can be ingested by the platform

For example. the following configuration is needed to add the GeoJSON as supported file:

```python
{
"id": "geojson",
"label": "GeoJSON",
"format": "metadata",
"ext": ["geojson"],
"mimeType": ["application/json"]
}
 ```

## T

**THEME_ACCOUNT_CONTACT_EMAIL**


:   Default:  ``'admin@example.com'``

This email address is added to the bottom of the password reset page in case users have trouble unlocking their account.

**THESAURI**


Default = ``[]``

A list of Keywords thesauri settings:
For example `THESAURI = [{'name':'inspire_themes', 'required':True, 'filter':True}, {'name':'inspire_concepts', 'filter':True}, ]`


## U

**USER_DELETION_RULES**

:   - Default ``["geonode.people.utils.user_has_resources"]``
    - Env: ``USER_DELETION_RULES``

List of callables that will be called the deletion of a user account is requested.
The deletion will fail if any of the callables return ``False``. 
New rules can be added, as a string path to the callable, as long as they take as parameter
the user object and return a boolean.


**UUID HANDLER**

Is possible to define an own uuidhandler for the Layer.

To start using your own handler, is needed to add the following configuration:

`LAYER_UUID_HANDLER = "mymodule.myfile.MyObject"`

The Object must accept as `init` the `instance` of the layer and have a method named `create_uuid()`

here is an example:

```python
class MyObject():
    def __init__(self, instance):
        self.instance = instance
    def create_uuid(self):
    # here your code
    pass
```

## X

**X_FRAME_OPTIONS**

:   Default:  ``'ALLOW-FROM %s' % SITEURL``

This is a [Django setting](https://docs.djangoproject.com/en/3.2/ref/clickjacking/#setting-x-frame-options-for-all-responses)


**XLSX_UPLOAD_ENABLED**

:   Default:  `False`

 Enable or not the upload of XLSX / XLS files