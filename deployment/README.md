# Deploying the connectivity API

CircleCI tests the requested commit with a disposable database. Deployment
is manual. Retire old production SSH keys, host access and scheduled jobs
in the CI provider and on the host. Check for in-flight or rerunnable jobs
from the previous workflow. Changing repository files alone cannot revoke access.

## Stage a candidate

1. Record the running commit, environment, service manager and proxy configuration.
   Keep a restorable backup of the data, private configuration and prior release.
   Stage a new release on a separate host or path before switching traffic.
2. Confirm the actual PostgreSQL version. Django 5.2
   [requires PostgreSQL 14 or newer](https://docs.djangoproject.com/en/5.2/ref/databases/#postgresql-notes).
   The old development example used 12.4. Test with the deployed schema,
   the `pg_trgm` extension and a read-only login with SELECT on the application
   tables. Remote connections verify the hostname and CA chain. Set
   `db.sslrootcert` for a private CA. Use separate credentials for imports.
   No schema change is intended. Do not migrate or repopulate the live database
   as part of this release.
3. Check that the graph is read-only and matches the relational snapshot,
   including internal Neo4j node IDs. Verify Bolt negotiation, the CA chain
   and the hostname on port 7687 using the pinned driver and a matching
   staging certificate. The default is `bolt+s://neo4j.het.io:7687`.
   An HTTPS check alone cannot validate Bolt. If TLS is unavailable, use
   a verified private tunnel with a loopback endpoint or fix the certificate.
4. Create a dedicated unprivileged `connectivity` service account. As the
   release owner, install the reviewed commit and create a Python 3.12
   virtual environment in the release directory. Keep the release, dependencies
   and configuration read-only to the service account. Grant traversal of
   parent directories. Adjust both example configurations if paths differ.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r requirements.txt
.venv/bin/python -m pip check
```

## Configure and verify

- Place a private copy of [the template](../dj_hetmech/secrets-template.yml)
  at `/etc/connectivity/secrets.yml` with restricted owner and group access.
  Configure a unique randomly generated Django key of at least 50 characters
  through a secret manager as `CONNECTIVITY_SECRET_KEY` or in the protected
  file. Use `DEBUG: false` and the exact public hostname in `ALLOWED_HOSTS`.
  Set `BEHIND_HTTPS_PROXY: true` only with a trusted proxy that replaces the
  forwarded protocol header and a loopback-only backend.
- Review [nginx](connectivity-search-api.conf) and [Supervisor](gunicorn.conf).
  Provision a valid TLS certificate and renewal. Collect static files as a
  release owner with `CONNECTIVITY_CONFIG` set and
  `.venv/bin/python manage.py collectstatic --noinput`. Confirm nginx can
  read the selected `STATIC_ROOT`. Keep port 8001 private.
- As the service account, run the preflight from the release directory.

```sh
CONNECTIVITY_CONFIG=/etc/connectivity/secrets.yml bash deployment/setup.sh
```

The preflight checks Python dependencies, deployment settings, PostgreSQL
and the presence of data. Review all warnings. HSTS applies to this API
host for one hour. Django warnings W005 and W021 are expected pending a
separate decision about subdomains and browser preload. Run `nginx -t`
with the staged configuration and review service logs for request privacy.

## Cutover and rollback

Use the staged Supervisor configuration to start only `hetmech-gunicorn`.
Test HTTPS redirection and the real frontend against staging. Compare node
search, random pairs, reverse metapaths, known paths, missing statistics and
metadata-only responses to an agreed reference. Check public cross-origin
GETs without credentials. The API keeps the existing pagination, the default
of 100 paths, negative limits for all paths and zero for metadata. It sets
no graph transaction timeout override. The example worker and proxy timeouts
leave room for the graph's existing 120-second transaction timeout.

After validation, switch to the reviewed release, apply only the affected
service configuration, reload the validated proxy and repeat the checks.
Verify the running release and monitor latency and errors. On failure,
restore the prior release, environment, static files, private settings and
proxy configuration. Restart only the affected service, validate nginx
before reloading it and rerun the reference checks. Keep production SSH
access out of CI during rollback.
