# Connectivity search backend

[![CircleCI](https://img.shields.io/circleci/build/github/greenelab/connectivity-search-backend/main?label=CI%20Build&logo=circleci&style=for-the-badge)](https://circleci.com/gh/greenelab/connectivity-search-backend)

This Django application powers the [Hetionet connectivity search API](https://search-api.het.io/v1/).
The API serves public reads without browser credentials. Node searches use
PostgreSQL. Path queries also need a matching Hetionet Neo4j graph.

## Local development

Use Python 3.12 and [PostgreSQL 14 or newer](https://docs.djangoproject.com/en/5.2/ref/databases/#postgresql-notes)
with `pg_trgm`. CI uses PostgreSQL 16. From this directory, create an isolated environment.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes --only-binary=:all: -r requirements.txt
python -m pip check
umask 077
cp -n dj_hetmech/secrets-template.yml dj_hetmech/secrets.yml
```

Alternatively, `conda env create -f environment.yml` and
`conda activate hetmech-backend` include extra development tools.
For notebooks, install Jupyter in that environment and run
`python manage.py shell_plus --notebook` with debug mode enabled.

Edit the private [configuration](dj_hetmech/secrets-template.yml).
For local work set `DEBUG: true`, remove the production `ALLOWED_HOSTS` entry
to use the loopback defaults, and supply your development database settings.
An ephemeral Django key is generated if none is set in debug mode.
To use a different file, set `CONNECTIVITY_CONFIG` to its absolute path.

- For an existing database, use a read-only account. Remote PostgreSQL uses
  `verify-full` with system roots or the CA file in `db.sslrootcert`.
  Confirm the version and certificate chain with the operator before using
  a shared server such as `search-db.het.io`.
- The default graph URI is `bolt+s://neo4j.het.io:7687`. A local graph or
  local end of a trusted tunnel can use `bolt://127.0.0.1:7687`.
  Verify the graph and PostgreSQL snapshot use the same internal node IDs.
- Run `python manage.py check` and `python manage.py runserver`.
  Visit <http://localhost:8000/v1/>. See the [deployment guide](deployment/README.md)
  for the public service.

## Tests and dependencies

Run `python manage.py test` using a **disposable local** PostgreSQL cluster.
Django needs permission to create a test database. Enable `pg_trgm` in that
cluster's `template1` first so the new test database inherits it.
The [CI job](.circleci/config.yml) shows the setup. Tests supply offline graph
responses and require no production data or credentials.

Edit `requirements.in` to update dependencies. Regenerate and review the hash
lock, install it in a fresh environment, run the tests and audit the pins.

```sh
uv pip compile --python-version 3.12 --only-binary=:all: --generate-hashes requirements.in -o requirements.txt
pip-audit --require-hashes -r requirements.txt
```

## Populating a new database

Only run imports with a separate writer role against an empty, isolated
database. Install `pg_trgm` in that database. Use a writable working copy
for downloads. The [import command](dj_hetmech_app/management/commands/populate_database.py)
needs network access to its data sources and a matching graph.

```sh
python manage.py migrate --run-syncdb
python manage.py populate_database --help
python manage.py populate_database --max-metapath-length=3 --reduced-metapaths --batch-size=12000
python manage.py database_info
```

For the full dataset, an alternative is to restore a verified
`connectivity-search-pg_dump.sql.gz` into a separate empty database.
The [historical Zenodo release](https://doi.org/10.5281/zenodo.3978766)
is about 5 GB. Check the [later dump changes](https://github.com/greenelab/connectivity-search-backend/pull/79)
and verify schema, IDs and data provenance before use. Treat SQL dumps as
executable input. Do not restore an untrusted dump or overwrite a running service.
