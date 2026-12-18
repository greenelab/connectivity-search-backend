"""Handle unavailable data services without returning queries or connection details."""
import logging

from django.db import OperationalError
from neo4j.exceptions import DriverError, Neo4jError
from rest_framework.response import Response
from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is not None:
        return response
    if isinstance(exc, (OperationalError, DriverError, Neo4jError)):
        logging.getLogger(__name__).warning("Data service unavailable (%s)", type(exc).__name__)
        return Response({"detail": "Data service unavailable."}, status=503)
    return None
