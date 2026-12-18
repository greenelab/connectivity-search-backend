#!/usr/bin/env bash
# Preflight a staged, already installed release. No provisioning or restarts.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ $EUID == 0 || ! -r "${CONNECTIVITY_CONFIG:-}" || "$CONNECTIVITY_CONFIG" != /* ]]; then
    echo 'Run as the service user with an absolute CONNECTIVITY_CONFIG file.' >&2
    exit 2
fi
if [[ -w "$CONNECTIVITY_CONFIG" || -w . || -w .venv ]]; then
    echo 'Make configuration, code and the virtual environment read-only to this user.' >&2
    exit 2
fi
export PYTHONDONTWRITEBYTECODE=1
.venv/bin/python -m pip check
.venv/bin/python manage.py check --deploy
.venv/bin/python - <<'PY'
import os
import django
from django.conf import settings
from django.db import connection

os.environ["DJANGO_SETTINGS_MODULE"] = "dj_hetmech.settings"
django.setup()
if settings.DEBUG or settings.SECURE_PROXY_SSL_HEADER != ("HTTP_X_FORWARDED_PROTO", "https"):
    raise SystemExit("Expected production settings behind the supplied HTTPS proxy.")
with connection.cursor() as cursor:
    cursor.execute("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm')")
    if not cursor.fetchone()[0]:
        raise SystemExit("pg_trgm is missing.")
from dj_hetmech_app.models import DegreeGroupedPermutation, Metanode, Metapath, Node, PathCount
for model in (Metanode, Node, Metapath, DegreeGroupedPermutation, PathCount):
    if not model.objects.exists():
        raise SystemExit(f"Missing connectivity data in {model._meta.db_table}.")
print("Relational data present. Verify graph queries separately in staging.")
PY
