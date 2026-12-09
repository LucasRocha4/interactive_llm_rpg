import logging
import os
import sys

from django.core.checks import Error, register
from django.core.exceptions import ImproperlyConfigured


LOGGER = logging.getLogger("config.startup")
CONNECT_TIMEOUT_SECONDS = 3
_startup_database_verified = False

if not logging.getLogger().handlers:
    logging.basicConfig(level=logging.INFO)


def validate_required_environment(environment=None):
    """Validates required secret and PostgreSQL settings without exposing values."""
    environment = os.environ if environment is None else environment
    missing = []
    if not environment.get("DJANGO_SECRET_KEY", "").strip():
        missing.append("DJANGO_SECRET_KEY")

    if environment.get("POSTGRES_HOST", "").strip():
        for variable in (
            "POSTGRES_DB",
            "POSTGRES_USER",
            "POSTGRES_PASSWORD",
        ):
            if not environment.get(variable, "").strip():
                missing.append(variable)
    elif not environment.get("DATABASE_URL", "").strip():
        missing.append("POSTGRES_HOST ou DATABASE_URL")

    if missing:
        message = "Variáveis de ambiente obrigatórias ausentes: " + ", ".join(missing)
        LOGGER.critical(message)
        raise ImproperlyConfigured(message)

    LOGGER.info("Variáveis de ambiente obrigatórias configuradas.")


def check_database_connection(connection=None):
    """Opens a short-lived PostgreSQL connection with a bounded timeout."""
    if connection is None:
        from django.db import connections

        connection = connections["default"]

    raw_connection = None
    try:
        parameters = connection.get_connection_params()
        parameters["connect_timeout"] = CONNECT_TIMEOUT_SECONDS
        raw_connection = connection.get_new_connection(parameters)
        raw_connection.close()
        LOGGER.info("Conexão com PostgreSQL verificada.")
    except Exception as error:
        LOGGER.critical(
            "Falha ao conectar ao PostgreSQL (erro %s).",
            type(error).__name__,
        )
        raise ImproperlyConfigured(
            f"Não foi possível conectar ao PostgreSQL em até {CONNECT_TIMEOUT_SECONDS} segundos."
        ) from None


def run_startup_checks():
    global _startup_database_verified
    validate_required_environment()
    check_database_connection()
    _startup_database_verified = True


@register()
def postgres_startup_check(app_configs, **kwargs):
    """Makes `manage.py check` and Django's startup checks verify PostgreSQL."""
    if len(sys.argv) > 1 and sys.argv[1] == "test":
        return []
    if _startup_database_verified:
        return []
    try:
        check_database_connection()
    except ImproperlyConfigured as error:
        return [Error(str(error), id="config.E001")]
    return []
