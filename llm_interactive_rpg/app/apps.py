import sys

from django.apps import AppConfig


class RPGConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "app"

    def ready(self):
        from . import signals  # noqa: F401
        from config.startup_checks import run_startup_checks

        # `check` runs the registered Django system check; tests set up their
        # own database after app loading, so their checks use isolated mocks.
        if len(sys.argv) > 1 and sys.argv[1] in {"check", "test"}:
            return
        run_startup_checks()
