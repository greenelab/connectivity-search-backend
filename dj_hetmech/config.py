"""Validate runtime settings before serving requests."""
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key


def flag(config, name):
    value = config.get(name, False)
    if not isinstance(value, bool):
        raise ImproperlyConfigured(f"{name} must be a YAML boolean")
    return value


def django_settings(config, environ):
    debug = flag(config, "DEBUG")
    key = environ.get("CONNECTIVITY_SECRET_KEY", config.get("SECRET_KEY"))
    if debug:
        key = key or get_random_secret_key()
    elif (not isinstance(key, str) or len(key) < 50 or len(set(key)) < 5
          or key.startswith("django-insecure-")):
        raise ImproperlyConfigured("Set a private, randomly generated SECRET_KEY")

    hosts = config.get("ALLOWED_HOSTS", ["localhost", "127.0.0.1"] if debug else ["search-api.het.io"])
    if not isinstance(hosts, list) or not hosts or any(
        not isinstance(h, str) or not h.strip() or "*" in h or h.startswith(".")
        for h in hosts
    ):
        raise ImproperlyConfigured("Use an explicit list of allowed hosts")
    return debug, key, hosts


def graph_uri(config):
    uri = config.get("NEO4J_URI", "bolt+s://neo4j.het.io:7687")
    parsed = urlsplit(uri)
    local = parsed.hostname in ("localhost", "127.0.0.1", "::1")
    if (not parsed.hostname or parsed.username is not None or parsed.password is not None
            or parsed.path or parsed.query or parsed.fragment
            or not (parsed.scheme == "bolt+s" or (local and parsed.scheme == "bolt"))):
        raise ImproperlyConfigured("Use verified bolt+s for a remote graph or bolt on loopback")
    return uri


def database_options(db):
    # A local import may legitimately take longer. Use a separate migration role.
    options = {"connect_timeout": 5}
    host = db["host"]
    if host and not host.startswith("/") and host not in ("localhost", "127.0.0.1", "::1"):
        options.update(sslmode="verify-full", sslrootcert=db.get("sslrootcert", "system"))
    return options
