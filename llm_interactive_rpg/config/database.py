from collections.abc import Mapping
from urllib.parse import parse_qsl, unquote, urlsplit

from django.core.exceptions import ImproperlyConfigured


def database_settings(
    database_url: str | None,
    environment: Mapping[str, str] | None = None,
) -> dict:
    """Converte variáveis de ambiente em configuração PostgreSQL."""
    environment = environment or {}

    if environment.get("POSTGRES_HOST"):
        return {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": environment.get("POSTGRES_DB", "rpg"),
            "USER": environment.get("POSTGRES_USER", "rpg"),
            "PASSWORD": environment.get("POSTGRES_PASSWORD", ""),
            "HOST": environment["POSTGRES_HOST"],
            "PORT": environment.get("POSTGRES_PORT", "5432"),
        }

    if not database_url:
        raise ImproperlyConfigured(
            "Configure PostgreSQL com POSTGRES_HOST ou DATABASE_URL."
        )

    parsed = urlsplit(database_url)
    if parsed.scheme not in {"postgres", "postgresql"} or not parsed.path.strip("/"):
        raise ImproperlyConfigured(
            "DATABASE_URL deve usar postgresql://usuario:senha@host/banco."
        )

    configuracao = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(parsed.path.lstrip("/")),
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname or "",
        "PORT": str(parsed.port or ""),
    }
    opcoes = dict(parse_qsl(parsed.query, keep_blank_values=True))
    if opcoes:
        configuracao["OPTIONS"] = opcoes
    return configuracao
