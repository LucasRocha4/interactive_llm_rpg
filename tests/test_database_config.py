import unittest

from django.core.exceptions import ImproperlyConfigured

from llm_interactive_rpg.config.database import database_settings


class TestDatabaseSettings(unittest.TestCase):
    def test_postgresql_e_configuravel_por_url(self):
        configuracao = database_settings(
            "postgresql://usuario:senha@servidor:5433/rpg?sslmode=require",
        )

        self.assertEqual(configuracao["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(configuracao["NAME"], "rpg")
        self.assertEqual(configuracao["USER"], "usuario")
        self.assertEqual(configuracao["OPTIONS"], {"sslmode": "require"})

    def test_postgresql_usa_variaveis_do_compose(self):
        configuracao = database_settings(None, {
            "POSTGRES_HOST": "db",
            "POSTGRES_PORT": "5432",
            "POSTGRES_DB": "rpg",
            "POSTGRES_USER": "rpg",
            "POSTGRES_PASSWORD": "senha",
        })

        self.assertEqual(configuracao["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(configuracao["HOST"], "db")
        self.assertEqual(configuracao["NAME"], "rpg")
        self.assertEqual(configuracao["USER"], "rpg")

    def test_nao_configurado_nao_retorna_sqlite(self):
        with self.assertRaises(ImproperlyConfigured):
            database_settings(None)

    def test_sqlite_nao_e_mais_aceito(self):
        with self.assertRaises(ImproperlyConfigured):
            database_settings("sqlite:///db.sqlite3")
