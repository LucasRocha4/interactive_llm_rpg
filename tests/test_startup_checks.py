import unittest
from unittest.mock import Mock, patch

from django.core.exceptions import ImproperlyConfigured
from django.db import OperationalError

from config.startup_checks import (
    CONNECT_TIMEOUT_SECONDS,
    check_database_connection,
    postgres_startup_check,
    validate_required_environment,
)


class TestStartupChecks(unittest.TestCase):
    def test_lista_variaveis_obrigatorias_ausentes_sem_expor_valores(self):
        environment = {"POSTGRES_HOST": "db", "POSTGRES_DB": "rpg"}
        with self.assertLogs("config.startup", level="CRITICAL") as logs:
            with self.assertRaises(ImproperlyConfigured) as error:
                validate_required_environment(environment)

        self.assertIn("DJANGO_SECRET_KEY", str(error.exception))
        self.assertIn("POSTGRES_PASSWORD", str(error.exception))
        self.assertNotIn("secret-value", "\n".join(logs.output))

    def test_aceita_database_url_e_registra_configuracao(self):
        environment = {
            "DJANGO_SECRET_KEY": "secret-value",
            "DATABASE_URL": "postgresql://user:password@host/db",
        }
        with self.assertLogs("config.startup", level="INFO") as logs:
            validate_required_environment(environment)

        self.assertIn("configuradas", "\n".join(logs.output))
        self.assertNotIn("secret-value", "\n".join(logs.output))
        self.assertNotIn(environment["DATABASE_URL"], "\n".join(logs.output))

    def test_conexao_postgres_falha_sem_registrar_mensagem_sensivel(self):
        connection = Mock()
        connection.get_connection_params.return_value = {"password": "secret-value"}
        connection.get_new_connection.side_effect = OperationalError(
            "password=secret-value postgresql://user:secret-value@host/db"
        )

        with self.assertLogs("config.startup", level="CRITICAL") as logs:
            with self.assertRaises(ImproperlyConfigured):
                check_database_connection(connection)

        self.assertIn("OperationalError", "\n".join(logs.output))
        self.assertNotIn("secret-value", "\n".join(logs.output))
        self.assertNotIn("postgresql://", "\n".join(logs.output))
        connection.get_new_connection.assert_called_once_with(
            {"password": "secret-value", "connect_timeout": CONNECT_TIMEOUT_SECONDS}
        )

    def test_conexao_postgres_bem_sucedida_fecha_conexao_e_registra_info(self):
        connection = Mock()
        raw_connection = Mock()
        connection.get_connection_params.return_value = {"password": "secret-value"}
        connection.get_new_connection.return_value = raw_connection

        with self.assertLogs("config.startup", level="INFO") as logs:
            check_database_connection(connection)

        connection.get_new_connection.assert_called_once_with(
            {"password": "secret-value", "connect_timeout": CONNECT_TIMEOUT_SECONDS}
        )
        raw_connection.close.assert_called_once_with()
        self.assertIn("Conexão com PostgreSQL verificada", "\n".join(logs.output))
        self.assertNotIn("secret-value", "\n".join(logs.output))

    def test_check_do_django_reporta_falha_com_mock(self):
        with (
            patch("config.startup_checks.sys.argv", ["manage.py", "check"]),
            patch("config.startup_checks._startup_database_verified", False),
            patch(
                "config.startup_checks.check_database_connection",
                side_effect=ImproperlyConfigured("PostgreSQL indisponível"),
            ) as database_check,
        ):
            errors = postgres_startup_check(None)

        database_check.assert_called_once_with()
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].id, "config.E001")
