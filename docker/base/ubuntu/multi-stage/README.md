# GeoNode base image: multi-stage, one Dockerfile for every Ubuntu release

A multi-stage alternative to the single-stage `docker/base/ubuntu/<release>/Dockerfile`. One `Dockerfile`
builds the base image of every supported Ubuntu LTS release; a directory per release holds what changes
from one release to the other. The final image has no compilers, headers or packaging tools, keeps the
same paths as the single-stage images, and checks itself with a smoke test at the end of the build.

| `UBUNTU_RELEASE` (directory) | Ubuntu | Python | GeoNode | `EXTRA_BUILD_PACKAGES` | `POSTGRESQL_CLIENT_VERSION` |
|---|---|---|---|---|---|
| `26` (default) | 26.04 | 3.14 | master | `libopenblas-dev libcrypt-dev` (default): numpy 1.26 has no wheel for Python 3.14; `crypt.h` for uWSGI | `18` (default) |
| `24` | 24.04 | 3.12 | 5.0.x | `libmemcached-dev` (pylibmc) | `15` |

GeoNode pins the GDAL Python bindings to the `libgdal` of the Ubuntu release, so each release pairs with
one GeoNode line.

## Layout

| Path | Purpose |
|---|---|
| `Dockerfile` | The multi-stage build, shared by every release |
| `<release>/requirements.txt` | Python packages compiled into the virtualenv: the packages pinned by the matching GeoNode line that have no wheel for the Python of that release, plus `invoke` and `sherlock` |
| `get-runtime-packages` | Lists the Ubuntu packages that provide the shared libraries of the virtualenv binaries (`ldd` + `dpkg -S`); `--help` shows the usage |
| `smoke-test` | Checks a built image; installed as `/usr/local/bin/geonode-base-smoke-test` |
| `geonode-tests` | Runs the GeoNode CI test suite on a GeoNode image built on top of a base image |

GDAL is not listed in `requirements.txt`: the Dockerfile installs `GDAL==$(gdal-config --version)`, after
numpy, so the bindings match the system `libgdal` and include `gdal_array`.

## Stages and targets

```
build ──(virtualenv + list of runtime libraries)──► runtime ──► devel   = runtime + compilers and -dev packages
                                                       └──────► release = runtime  (last stage: default target)
```

| Stage | Content |
|---|---|
| `build` | Checks that the `ubuntu` image is of release `UBUNTU_RELEASE`, installs the compilers and `-dev` packages, builds `/usr/src/venv` from `<release>/requirements.txt` plus the GDAL bindings, and lists the Ubuntu packages that provide the libraries the virtualenv links to |
| `runtime` | The virtualenv, those runtime libraries, and the tools GeoNode uses: `gdal-bin`, `postgresql-client`, `gettext`, `cron`, `git`, `curl`, `wget`, `zip`/`unzip`, `libmagic1`. Ends with the smoke test |
| `devel` | `runtime` plus the build packages of `build`, for projects that compile packages without wheels. Ends with the smoke test |
| `release` | `runtime` (the last stage, so a plain `docker build` produces it) |

The paths are those of the single-stage images (`/usr/src/venv` first in the `PATH`,
`/usr/local/bin/invoke`, `/usr/src/geonode`), so the GeoNode and geonode-project Dockerfiles work
unchanged. The image keeps the root user and defines no `ENTRYPOINT`.

## Building

From the root of the repository. Docker and Podman take the same commands; BuildKit is not required. The
defaults build Ubuntu 26.04; for 24.04 pass its three values. The tags below are only a suggestion: they
carry the Ubuntu release and the PostgreSQL client major version.

```bash
# Ubuntu 26.04 (GeoNode master), PostgreSQL client 18: the defaults
docker build --target release -t geonode/geonode-base:ubuntu-26.04-pg18 docker/base/ubuntu/multi-stage
docker build --target devel -t geonode/geonode-base:ubuntu-26.04-pg18-devel docker/base/ubuntu/multi-stage

# Ubuntu 24.04 (GeoNode 5.0.x), PostgreSQL client 15
docker build --target release --build-arg UBUNTU_RELEASE=24 \
  --build-arg EXTRA_BUILD_PACKAGES="libmemcached-dev" --build-arg POSTGRESQL_CLIENT_VERSION=15 \
  -t geonode/geonode-base:ubuntu-24.04-pg15 docker/base/ubuntu/multi-stage

# Both architectures under one tag
docker buildx build --platform linux/amd64,linux/arm64 --target release \
  -t geonode/geonode-base:ubuntu-26.04-pg18 --push docker/base/ubuntu/multi-stage
```

| Build argument | Default | Effect |
|---|---|---|
| `UBUNTU_RELEASE` | `26` | Release directory whose `requirements.txt` is used |
| `UBUNTU_IMAGE_TAG` | `<UBUNTU_RELEASE>.04` | Tag of the `ubuntu` image, e.g. to pin a dated build (`noble-20260101`). The build fails if the image is not Ubuntu `<UBUNTU_RELEASE>.x` |
| `EXTRA_BUILD_PACKAGES` | `libopenblas-dev libcrypt-dev` | Build packages the release needs for its `requirements.txt` (see the table above). Empty: a warning |
| `POSTGRESQL_CLIENT_VERSION` | `18` | Major version of `postgresql-client`; must be a number |
| `BUILD_PACKAGES` | compilers and common `-dev` packages | Installed in `build` and `devel` |

### PostgreSQL client

GeoNode's backup and restore (`geonode.br`) uses the `pg_dump` and `pg_restore` of the image, so the client
must have the **same major version as the database**: `pg_dump` refuses to dump a newer server, and a dump
made by a newer `pg_dump` may not restore into an older one. Build one image per client version and put it
in the tag.

The client comes from the PostgreSQL apt repository (PGDG) of the Ubuntu release itself
(`${VERSION_CODENAME}-pgdg`), pinned at priority 100, so PGDG only provides what Ubuntu lacks; otherwise its
newer GDAL/PROJ/GEOS would replace the `libgdal` the bindings were built against. `libpq5` and `libpq-dev`
are the exception (priority 600): `postgresql-client-NN` needs `libpq5 (>= NN)`, which the Ubuntu one may
not satisfy. `libpq.so.5` keeps its ABI across versions ([PGDG FAQ](https://wiki.postgresql.org/wiki/Apt/FAQ)).

## System Python GDAL bindings

GeoNode runs in the virtualenv, which has its own GDAL bindings and GDAL Python utilities (`gdal_calc.py`,
`gdal2tiles.py`...). The `runtime` stage therefore installs `gdal-bin` without `python3-gdal`, which would
add a second set of bindings and, on 26.04, a second numpy:

- `gdal-bin` hard-depends on `python3-gdal` (and on 24.04 on the system numpy) at exact versions. A local
  placeholder package, `geonode-base-no-system-python-gdal`, built with `dpkg-deb`, `Provides` them at those
  versions. It has no `Conflicts`, so `apt-get install python3-gdal` still works in a derived image, and
  `apt-get check` stays clean.
- `/etc/dpkg/dpkg.cfg.d/geonode-no-system-gdal-scripts` keeps dpkg from installing the `/usr/bin/*.py`
  copies shipped by `gdal-bin`, which would fail without `python3-gdal` when called by full path or from
  cron. Scheduled jobs should call `/usr/src/venv/bin/gdal_calc.py` or set `PATH` in the crontab.

A derived image that needs the system bindings can restore both:

```dockerfile
RUN rm /etc/dpkg/dpkg.cfg.d/geonode-no-system-gdal-scripts && \
    apt-get update -y && \
    apt-get install -y --no-install-recommends --reinstall gdal-bin python3-gdal && \
    rm -rf /var/lib/apt/lists/*
# then check the rest of the image with: geonode-base-smoke-test --no-system
```

## Smoke test

`smoke-test` runs at the end of the `runtime` and `devel` stages, so no broken image gets tagged, and stays
in the image for derived images:

```bash
docker run --rm geonode/geonode-base:ubuntu-26.04-pg18 geonode-base-smoke-test
```

It prints one `ok`/`FAIL` line per check and exits with 1 on any failure:

- every package of `/etc/geonode-base/requirements.txt` matches its pin and imports (uWSGI: the `uwsgi`
  binary reports the same version);
- the GDAL bindings match `libgdal`, `gdal_array` round-trips a numpy array, PROJ answers, `ogr2ogr` and
  `gdal_translate` run;
- `psycopg2` is linked to `libpq`, and `pg_dump` has the major version of the build;
- `libmagic` is present (loaded by `python-magic` with `ctypes`), `/usr/local/bin/invoke` runs, `pip check`
  is clean;
- there are no system Python GDAL bindings and no `*.py` in `/usr/bin` (`--no-system` skips this group).

## Using it

Replace the `FROM` of the root `Dockerfile` (or of a geonode-project `Dockerfile`) with the image of the
matching release. The `release` image has no compiler, so every Python package installed on top of it
must have a wheel for the Python of the release and the target architecture, or be pure Python. This holds
for every dependency of the matching GeoNode line once `requirements.txt` is in place. **Packages without
a wheel, such as `python-ldap` (geonode-contribs LDAP app), need the `devel` image** or a build stage of
their own. Unlike the single-stage images, `release` does not ship `vim`, `geoip-bin`, `python3-ldap`,
`python3-psycopg2`, `python3-lxml` or the system `uwsgi`.

## Testing a base image: `geonode-tests`

`geonode-tests` runs the GeoNode test suite, group by group, as the GeoNode CI does, on a GeoNode image
built from this repository on top of the base image under test:

```bash
./docker/base/ubuntu/multi-stage/geonode-tests --ref master --base geonode/geonode-base:ubuntu-26.04-pg18
./docker/base/ubuntu/multi-stage/geonode-tests --ref 5.0.x --base geonode/geonode-base:ubuntu-24.04-pg15
```

For the given ref it exports the source with `git archive`, builds the root `Dockerfile` with its `FROM`
replaced by the base, reads the test groups from `.github/workflows/tests.yml` and the stack start from
`run-test-suite.yml`, and runs each group on a fresh stack, which is then removed with its volumes. On
purpose it drops `--failfast` (`-f` keeps it), published ports and the Codecov upload. Service images that
only exist for amd64 run emulated on arm64 hosts; `--service-image SERVICE=IMAGE` replaces one.

See `geonode-tests --help` for every option. Logs and `summary.txt` go to
`~/.cache/geonode-base-tests/logs/<date-time>/`; the exit status is 0 only if every group passes.
Requirements: bash 4.3+, git, and Docker or Podman with compose.

## Adding or updating a release

- **New GeoNode pins:** update `<release>/requirements.txt` when GeoNode changes them (`setup.cfg` on
  5.0.x, `pyproject.toml` on master), listing the pinned packages that have no wheel for the Python of the
  release on linux/amd64 and linux/arm64. Keep `numpy` before GDAL.
- **New Ubuntu LTS release:** add a directory named after its year (`28/`) with its `requirements.txt`, add
  a row to the first table, and build with `--build-arg UBUNTU_RELEASE=28`.
- **Runtime libraries** are found by `ldd`. Libraries loaded with `ctypes` are invisible to it and must be
  added to `runtime` by hand; today that is only `libmagic1`.
- **Security updates:** every stage runs `apt-get upgrade`, so a rebuild picks up the Ubuntu fixes.
