import os
import subprocess
import sys

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.contrib.staticfiles.views import serve
from django.core import checks
from django.test import Client, RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse


class DevelopmentStaticTests(SimpleTestCase):
    def test_static_serving_is_opt_in_with_debug_disabled(self):
        script = """
import django
django.setup()
from django.test import Client

client = Client(raise_request_exception=False)
for url in ('/contas/login/', '/contas/cadastro/'):
    response = client.get(url)
    assert response.status_code == 200
    assert b'/static/app/css/auth.css' in response.content

for url, text, status in (
    ('/rota-inexistente/', 'O que você procura não está aqui', 404),
    ('/teste-500/', 'O mestre da masmorra tropeçou', 500),
):
    response = client.get(url)
    assert response.status_code == status
    assert text in response.content.decode()

for url in (
    '/static/app/css/auth.css', '/static/app/css/paleta_1.css',
    '/static/error/css/404.css', '/static/error/js/404.js',
    '/static/error/css/500.css', '/static/error/js/500.js',
):
    response = client.get(url)
    assert response.status_code == expected_status, (url, response.status_code)
    if expected_status == 200:
        assert b''.join(response.streaming_content)
        response.close()
"""
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                environment = {
                    **os.environ,
                    'DJANGO_SETTINGS_MODULE': 'config.settings',
                    'DJANGO_SECRET_KEY': 'test-only-key',
                    'DJANGO_DEBUG': 'False',
                    'DJANGO_SERVE_STATIC_DEV': str(enabled),
                    'DJANGO_ALLOWED_HOSTS': 'testserver',
                }
                result = subprocess.run(
                    [sys.executable, '-c', f'expected_status = {200 if enabled else 404}\n{script}'],
                    cwd=settings.BASE_DIR,
                    env=environment,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(result.returncode, 0, result.stderr)


@override_settings(ALLOWED_HOSTS=['testserver'])
class FrontendTests(TestCase):
    @override_settings(DEBUG=False)
    def test_custom_error_pages_and_static_assets(self):
        response = self.client.get('/rota-inexistente/')
        self.assertContains(response, 'O que você procura não está aqui', status_code=404)
        self.assertContains(response, '/rota-inexistente/', status_code=404)
        self.assertContains(response, '/static/error/css/404.css', status_code=404)
        self.assertContains(response, '/static/error/js/404.js', status_code=404)

        client = Client(raise_request_exception=False)
        response = client.get(reverse('teste_500'))
        self.assertContains(response, 'O mestre da masmorra tropeçou', status_code=500)
        self.assertContains(response, '/static/error/css/500.css', status_code=500)
        self.assertContains(response, '/static/error/js/500.js', status_code=500)

        for asset in ('error/css/404.css', 'error/js/404.js',
                      'error/css/500.css', 'error/js/500.js'):
            with self.subTest(asset=asset):
                self.assertEqual(
                    finders.find(asset),
                    str(settings.BASE_DIR / 'app' / 'static' / asset),
                )
                response = serve(RequestFactory().get(f'/static/{asset}'), asset, insecure=True)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(b''.join(response.streaming_content))
                response.close()

    def test_staticfiles_configuration_has_no_missing_directories(self):
        self.assertNotIn('staticfiles.W004', [issue.id for issue in checks.run_checks()])

    def test_public_pages_and_static_assets(self):
        response = self.client.get(reverse('home'))
        self.assertContains(response, reverse('login'))
        self.assertContains(response, reverse('register'))
        self.assertContains(response, '/static/app/js/index_modelo_2.js')

        for name in ('login', 'register'):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, '/static/app/css/auth.css')
            self.assertContains(response, 'csrfmiddlewaretoken')

        for asset in ('app/css/auth.css', 'app/css/paleta_1.css',
                      'app/css/conf.css', 'app/css/hub.css',
                      'app/css/dado.css', 'app/css/jogo.css',
                      'app/js/index_modelo_2.js', 'app/js/hub.js',
                      'app/js/dado.js', 'app/js/dado3d.js', 'app/js/iniciar_dado3d.js'):
            self.assertIsNotNone(finders.find(asset), asset)

    def test_registration_validates_and_saves_email_and_password(self):
        url = reverse('register')
        data = {
            'username': 'aventureiro',
            'email': 'aventureiro@example.com',
            'password1': 'UmaSenhaSegura123!',
            'password2': 'diferente',
        }
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors)
        self.assertFalse(get_user_model().objects.filter(username='aventureiro').exists())

        data['password2'] = data['password1']
        response = self.client.post(url, data)
        self.assertRedirects(response, reverse('login'))
        user = get_user_model().objects.get(username='aventureiro')
        self.assertEqual(user.email, data['email'])
        self.assertTrue(user.check_password(data['password1']))

        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 200)
        self.assertIn('username', response.context['form'].errors)

    def test_login_next_hub_and_logout(self):
        user = get_user_model().objects.create_user(
            username='jogador', password='SenhaSegura123!',
        )
        hub = reverse('hub')
        login = reverse('login')
        self.assertRedirects(self.client.get(hub), f'{login}?next={hub}')
        response = self.client.get(login, {'next': hub})
        self.assertContains(response, f'name="next" value="{hub}"')

        response = self.client.post(login, {
            'username': user.username, 'password': 'incorreta', 'next': hub,
        })
        self.assertContains(response, 'Usuário ou senha inválidos')

        response = self.client.post(login, {
            'username': user.username, 'password': 'SenhaSegura123!', 'next': hub,
        })
        self.assertRedirects(response, hub)
        response = self.client.get(hub)
        self.assertContains(response, user.username)
        self.assertContains(response, '/static/app/js/hub.js')
        self.assertContains(response, 'ainda estão em desenvolvimento')
        self.assertRedirects(self.client.post(reverse('logout')), login)
        self.assertRedirects(self.client.get(hub), f'{login}?next={hub}')

    def test_login_rejects_external_next_and_forms_require_csrf(self):
        get_user_model().objects.create_user(
            username='jogador', password='SenhaSegura123!',
        )
        response = self.client.post(reverse('login'), {
            'username': 'jogador',
            'password': 'SenhaSegura123!',
            'next': 'https://example.com/',
        })
        self.assertRedirects(response, reverse('home'))

        client = Client(enforce_csrf_checks=True)
        for name in ('login', 'register'):
            self.assertEqual(client.post(reverse(name), {}).status_code, 403)

    def test_home_order_and_demo_navigation(self):
        response = self.client.get(reverse('home'))
        html = response.content.decode()
        self.assertLess(html.index('id="cena"'), html.index('class="hero"'))
        self.assertLess(html.index('class="hero"'), html.index('class="destaques'))
        self.assertLess(html.index('class="destaques'), html.index('class="como-jogar'))
        self.assertLess(html.index('class="como-jogar'), html.index('class="chamada'))
        self.assertNotContains(response, 'id="dadoGrande"')
        self.assertNotContains(response, 'amigos')
        self.assertContains(response, f'"paginaCadastro": "{reverse("register")}"')

        user = get_user_model().objects.create_user(username='jogador', password='Senha123!')
        self.client.force_login(user)
        self.assertContains(self.client.get(reverse('home')), f'"paginaCadastro": "{reverse("hub")}"')
        self.assertContains(self.client.get(reverse('hub')), reverse('jogo_demo'))
        html = self.client.get(reverse('jogo_demo')).content.decode()
        self.assertLess(html.index('id="dadoGrande"'), html.index('class="cena"'))
        self.assertEqual(html.count('id="efeitosDestino"'), 1)

    def test_demo_requires_authentication_and_csrf(self):
        self.assertRedirects(
            self.client.get(reverse('jogo_demo')),
            f'{reverse("login")}?next={reverse("jogo_demo")}',
        )
        user = get_user_model().objects.create_user(username='jogador', password='Senha123!')
        client = Client(enforce_csrf_checks=True)
        client.force_login(user)
        self.assertEqual(client.post(reverse('turno_demo'), {'acao': 'atacar'}).status_code, 403)
        self.assertEqual(client.get(reverse('turno_demo')).status_code, 405)
        self.assertEqual(self.client.post(reverse('turno_demo'), {'acao': 'atacar'}).status_code, 302)

    def test_demo_uses_engine_roll_for_narration_and_session(self):
        from .pipeline.schemas import IntentJogador

        user = get_user_model().objects.create_user(username='jogador', password='Senha123!')
        self.client.force_login(user)
        intent = IntentJogador(
            intencao='atacar', acao_id='golpear', equipamento_id='machado_de_pedra',
            alvo={'tipo': 'inimigo', 'id': 'rato_01'},
        )
        with (
            patch('app.pipeline.parser_ia.interpretar_acao', return_value=intent),
            patch('app.motor.regras_engine.random.Random.randint', return_value=20),
            patch('app.pipeline.narrador_ia.narrar_resultado', return_value='Um golpe certeiro.') as narrador,
        ):
            response = self.client.post(reverse('turno_demo'), {'acao': 'atacar o rato'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'rolagens': [20], 'narracao': 'Um golpe certeiro.'})
        resultado = narrador.call_args.args[1]
        self.assertEqual(resultado.rolagens[0]['dado_escolhido'], 20)
        self.assertEqual(self.client.session['jogo_demo']['cena'], resultado.estado_atualizado['cena'])
        pagina = self.client.get(reverse('jogo_demo'))
        self.assertContains(pagina, 'Um golpe certeiro.')
        self.assertContains(pagina, '"rolagens": [20]')

    def test_demo_no_roll_validation_and_parser_failure(self):
        from .pipeline.schemas import IntentJogador

        user = get_user_model().objects.create_user(username='jogador', password='Senha123!')
        self.client.force_login(user)
        for texto in (' ', 'x' * 501):
            self.assertEqual(self.client.post(reverse('turno_demo'), {'acao': texto}).status_code, 400)
        self.assertNotIn('jogo_demo', self.client.session)

        intent = IntentJogador(
            intencao='outro', alvo={'tipo': 'nenhum'},
            perguntas_pendentes=['O que deseja fazer?'],
        )
        with (
            patch('app.pipeline.parser_ia.interpretar_acao', return_value=intent),
            patch('app.pipeline.narrador_ia.narrar_resultado', return_value='O que deseja fazer?'),
        ):
            response = self.client.post(reverse('turno_demo'), {'acao': 'fazer algo'})
        self.assertEqual(response.json()['rolagens'], [])
        estado = self.client.session['jogo_demo']
        with patch('app.pipeline.parser_ia.interpretar_acao', side_effect=RuntimeError('falha')):
            with self.assertLogs('app.views', level='ERROR'):
                response = self.client.post(reverse('turno_demo'), {'acao': 'fazer algo'})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.client.session['jogo_demo'], estado)

        outro = Client()
        outro.force_login(get_user_model().objects.create_user(username='outro', password='Senha123!'))
        self.assertNotIn('jogo_demo', outro.session)
from unittest.mock import patch
