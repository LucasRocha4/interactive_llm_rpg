import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.contrib.staticfiles import finders
from django.contrib.staticfiles.views import serve
from django.core import checks
from django.core.exceptions import ValidationError
from django.db import OperationalError, close_old_connections
from django.test import (
    Client, RequestFactory, SimpleTestCase, TestCase, TransactionTestCase,
    override_settings, skipUnlessDBFeature,
)
from django.urls import reverse

from . import views
from .auth import _failure_key
from .models import Campaign, Character, Item, NPC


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
class FrontendTests(TransactionTestCase):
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
            'email': 'AVENTUREIRO@Example.COM',
            'password1': 'UmaSenhaSegura123!',
            'password2': 'diferente',
        }
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors)
        self.assertFalse(get_user_model().objects.filter(email='aventureiro@example.com').exists())

        data['password2'] = data['password1']
        response = self.client.post(url, data)
        self.assertRedirects(response, reverse('login'))
        user = get_user_model().objects.get(email='aventureiro@example.com')
        self.assertEqual(user.email, 'aventureiro@example.com')
        self.assertTrue(user.check_password(data['password1']))

        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 200)
        self.assertIn('email', response.context['form'].errors)
        self.assertNotContains(response, 'already exists')

    def test_email_is_the_only_identifier_and_is_normalized(self):
        user = get_user_model().objects.create_user(
            email='  Person@Example.COM  ', password='UmaSenhaSegura123!'
        )
        self.assertEqual(user.email, 'person@example.com')
        self.assertIsNone(user.username)
        self.assertTrue(user.password.startswith('argon2$'))

    def test_login_next_hub_and_logout(self):
        user = get_user_model().objects.create_user(
            email='Jogador@Example.com', password='SenhaSegura123!',
        )
        hub = reverse('hub')
        login = reverse('login')
        self.assertRedirects(self.client.get(hub), f'{login}?next={hub}')
        response = self.client.get(login, {'next': hub})
        self.assertContains(response, f'name="next" value="{hub}"')

        response = self.client.post(login, {
            'username': user.email, 'password': 'incorreta', 'next': hub,
        })
        self.assertContains(response, 'Usuário ou senha inválidos')

        response = self.client.post(login, {
            'username': user.email.upper(), 'password': 'SenhaSegura123!', 'next': hub,
        })
        self.assertRedirects(response, hub)
        response = self.client.get(hub)
        self.assertContains(response, user.email)
        self.assertContains(response, '/static/app/js/hub.js')
        self.assertContains(response, 'ainda estão em desenvolvimento')
        self.assertRedirects(self.client.post(reverse('logout')), login)
        self.assertRedirects(self.client.get(hub), f'{login}?next={hub}')

    def test_login_rejects_external_next_and_forms_require_csrf(self):
        get_user_model().objects.create_user(
            email='jogador@example.com', password='SenhaSegura123!',
        )
        response = self.client.post(reverse('login'), {
            'username': 'jogador@example.com',
            'password': 'SenhaSegura123!',
            'next': 'https://example.com/',
        })
        self.assertRedirects(response, reverse('home'))

        client = Client(enforce_csrf_checks=True)
        for name in ('login', 'register'):
            self.assertEqual(client.post(reverse(name), {}).status_code, 403)

    def test_login_temporarily_blocks_repeated_failures(self):
        cache.clear()
        url = reverse('login')
        data = {'username': 'alvo@example.com', 'password': 'senha-incorreta'}
        with self.settings(LOGIN_RATE_LIMIT_ATTEMPTS=5):
            for _ in range(5):
                self.assertEqual(self.client.post(url, data).status_code, 200)
            response = self.client.post(url, data)
        self.assertEqual(response.status_code, 429)
        self.assertIn('Retry-After', response)
        cache.clear()

    def test_login_limit_uses_settings_configuration(self):
        cache.clear()
        with self.settings(
            LOGIN_RATE_LIMIT_ATTEMPTS=1,
            LOGIN_RATE_LIMIT_BLOCK_SECONDS=75,
        ):
            data = {'username': 'alvo@example.com', 'password': 'senha-incorreta'}
            self.assertEqual(self.client.post(reverse('login'), data).status_code, 200)
            response = self.client.post(reverse('login'), data)
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response['Retry-After'], '75')
        cache.clear()

    def test_mensagem_de_falha_nao_revela_se_email_existe(self):
        cache.clear()
        get_user_model().objects.create_user(
            email='conhecido@example.com', password='SenhaSegura123!',
        )
        headers = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
        respostas = []
        for email in ('conhecido@example.com', 'inexistente@example.com'):
            response = self.client.post(reverse('login'), {
                'username': email, 'password': 'senha-incorreta',
            }, **headers)
            respostas.append(response.json()['detail'])
            cache.clear()
        self.assertEqual(respostas[0], respostas[1])
        self.assertEqual(respostas[0], 'Usuário ou senha inválidos. Tente novamente.')

    def test_captcha_e_exigido_depois_da_terceira_falha(self):
        cache.clear()
        dados = {'username': 'alvo@example.com', 'password': 'senha-incorreta'}
        headers = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
        with self.settings(LOGIN_RATE_LIMIT_ATTEMPTS=20):
            for indice in range(3):
                response = self.client.post(reverse('login'), dados, **headers)
                resultado = response.json()
                self.assertEqual(resultado['captcha_required'], indice == 2)
            response = self.client.post(reverse('login'), dados, **headers)
        self.assertTrue(response.json()['captcha_required'])
        self.assertEqual(
            response.json()['detail'],
            'Usuário ou senha inválidos. Tente novamente.',
        )
        cache.clear()

    def test_login_correto_reseta_contador_de_falhas(self):
        cache.clear()
        usuario = get_user_model().objects.create_user(
            email='jogador@example.com', password='SenhaSegura123!',
        )
        dados = {'username': usuario.email, 'password': 'senha-incorreta'}
        headers = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
        with self.settings(LOGIN_RATE_LIMIT_ATTEMPTS=20):
            for _ in range(3):
                self.client.post(reverse('login'), dados, **headers)
            request = RequestFactory().post(reverse('login'), dados)
            request.META['REMOTE_ADDR'] = '127.0.0.1'
            key = _failure_key(request)
            self.assertEqual(cache.get(key), 3)
            with patch('app.auth._verify_turnstile', return_value=True):
                response = self.client.post(reverse('login'), {
                    'username': usuario.email,
                    'password': 'SenhaSegura123!',
                    'cf-turnstile-response': 'token-de-teste',
                }, **headers)
            self.assertEqual(response.status_code, 302)
            self.assertIsNone(cache.get(key))
        cache.clear()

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

        user = get_user_model().objects.create_user(email='jogador@example.com', password='Senha123!')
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
        user = get_user_model().objects.create_user(email='jogador@example.com', password='Senha123!')
        client = Client(enforce_csrf_checks=True)
        client.force_login(user)
        self.assertEqual(client.post(reverse('turno_demo'), {'acao': 'atacar'}).status_code, 403)
        self.assertEqual(client.get(reverse('turno_demo')).status_code, 405)
        self.assertEqual(self.client.post(reverse('turno_demo'), {'acao': 'atacar'}).status_code, 302)

    def test_demo_uses_engine_roll_for_narration_and_session(self):
        from .pipeline.schemas import IntentJogador

        user = get_user_model().objects.create_user(email='jogador@example.com', password='Senha123!')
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
        resultado = narrador.call_args.args[0]
        self.assertEqual(resultado.rolagens[0]['dado_escolhido'], 20)
        self.assertEqual(self.client.session['jogo_demo']['cena'], resultado.estado_atualizado['cena'])
        pagina = self.client.get(reverse('jogo_demo'))
        self.assertContains(pagina, 'Um golpe certeiro.')
        self.assertContains(pagina, '"rolagens": [20]')

    def test_demo_no_roll_validation_and_parser_failure(self):
        from .pipeline.schemas import IntentJogador

        user = get_user_model().objects.create_user(email='jogador@example.com', password='Senha123!')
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
        outro.force_login(get_user_model().objects.create_user(email='outro@example.com', password='Senha123!'))
        self.assertNotIn('jogo_demo', outro.session)


@override_settings(ALLOWED_HOSTS=['testserver'])
class CriacaoFichaTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(email='jogador@example.com')
        self.client.force_login(self.user)
        self.url = reverse('nova_ficha')
        self.dados = {
            'nome_campanha': 'A Clareira',
            'nome': 'Bongo',
            'pelagem_id': 'marrom',
            'oficio_id': 'atirador',
            'defeito_id': 'cheiro_de_pantano',
            'kit': 'atirador_1',
        }

    def test_cria_ficha_e_campanha_com_valores_calculados(self):
        dados = {
            **self.dados, 'atributos': '{"garra": 99}',
            'coracoes': '{"atual": 99}', 'equipamentos': 'machado_de_pedra',
            'inventario': '{"pedra": 999}', 'tecnicas_disponiveis': 'inventada',
        }
        response = self.client.post(self.url, dados, follow=True)
        self.assertRedirects(response, reverse('hub'))
        self.assertContains(response, 'Ficha criada com sucesso!')
        ficha = Character.objects.get(campanha__dono=self.user)
        self.assertEqual(ficha.campanha.nome, 'A Clareira')
        self.assertEqual(ficha.atributos, {'garra': 2, 'manha': 2, 'pulo': 3, 'acaso': 1})
        self.assertEqual(ficha.equipamentos, ['estilingue'])
        self.assertEqual(ficha.inventario, {'pedra': 10})
        self.assertEqual(ficha.coracoes, {'atual': 6, 'maximo': 6})
        self.assertEqual(ficha.infeccao, {'atual': 0, 'maximo': 5})
        self.assertTrue(ficha.tecnicas_disponiveis)

    def test_kit_de_outra_coluna_nao_cria_campanha(self):
        for kit in ('pesado_1', '', 'inexistente'):
            with self.subTest(kit=kit):
                response = self.client.post(self.url, {**self.dados, 'kit': kit})
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'Escolha um kit da coluna correspondente')
                self.assertFalse(Campaign.objects.filter(dono=self.user).exists())

    def test_campanha_de_outro_usuario_e_recusada(self):
        outro = get_user_model().objects.create_user(email='outro@example.com')
        campanha = Campaign.objects.create(dono=outro, nome='Alheia')
        response = self.client.post(self.url, {
            **self.dados, 'nome_campanha': '', 'campanha': campanha.pk,
        })
        self.assertFormError(response.context['form'], 'campanha', 'Faça uma escolha válida. Sua escolha não é uma das disponíveis.')
        self.assertFalse(Character.objects.filter(campanha=campanha).exists())
        self.assertFalse(Campaign.objects.filter(dono=self.user).exists())

    def test_itens_fixos_sem_kit_ou_com_kit_ignorado(self):
        for oficio, kit, equipamento, inventario in (
            ('curandeiro', '', 'cajado_de_galho', {'banana_curativa': 3}),
            ('macaco_sabio', 'invalido', 'cajado', {'banana_mistica': 8}),
        ):
            with self.subTest(oficio=oficio):
                response = self.client.post(self.url, {
                    **self.dados, 'oficio_id': oficio, 'kit': kit,
                })
                self.assertRedirects(response, reverse('hub'))
                ficha = Character.objects.get(campanha__dono=self.user, oficio_id=oficio)
                self.assertEqual(ficha.equipamentos, [equipamento])
                self.assertEqual(ficha.inventario, inventario)

    def test_municao_e_protecao_no_kit(self):
        response = self.client.post(self.url, {**self.dados, 'kit': 'atirador_4'})
        self.assertRedirects(response, reverse('hub'))
        ficha = Character.objects.get(campanha__dono=self.user)
        self.assertEqual(ficha.equipamentos, ['estilingue', 'escudo_de_tampa'])
        self.assertEqual(ficha.inventario, {'pedra': 6})

        response = self.client.post(self.url, {**self.dados, 'kit': 'atirador_3'})
        self.assertRedirects(response, reverse('hub'))
        ficha = Character.objects.get(campanha__dono=self.user, inventario={'coco': 3})
        self.assertEqual(ficha.equipamentos, ['estilingue'])

    def test_campanhas_disponiveis_e_existente(self):
        disponivel = Campaign.objects.create(dono=self.user, nome='Disponível')
        inativa = Campaign.objects.create(dono=self.user, nome='Inativa', ativa=False)
        ocupada = Campaign.objects.create(dono=self.user, nome='Ocupada')
        Character.objects.create(
            campanha=ocupada, nome='Outro', pelagem_id='marrom',
            oficio_id='lutador', defeito_id='rosto_marcado',
        )
        response = self.client.get(self.url)
        self.assertContains(response, 'csrfmiddlewaretoken')
        self.assertEqual(list(response.context['form'].fields['campanha'].queryset), [disponivel])
        for campanha in (inativa, ocupada):
            response = self.client.post(self.url, {
                **self.dados, 'nome_campanha': '', 'campanha': campanha.pk,
            })
            self.assertIn('campanha', response.context['form'].errors)
        response = self.client.post(self.url, {
            **self.dados, 'nome_campanha': '', 'campanha': disponivel.pk,
            'oficio_id': 'lutador', 'kit': 'pesado_5', 'defeito_id': 'mutacao_da_praga',
        })
        self.assertRedirects(response, reverse('hub'))
        ficha = Character.objects.get(campanha=disponivel)
        self.assertEqual(ficha.equipamentos, ['espada_enferrujada', 'espada_enferrujada', 'armadura_de_sucata'])
        self.assertEqual(ficha.infeccao, {'atual': 1, 'maximo': 5})

    def test_erro_do_modelo_reverte_campanha(self):
        with patch.object(Character, 'save', side_effect=ValidationError({'nome': 'Nome inválido.'})):
            response = self.client.post(self.url, self.dados)
        self.assertFormError(response.context['form'], 'nome', 'Nome inválido.')
        self.assertFalse(Campaign.objects.filter(dono=self.user).exists())

    def test_conflito_de_transacao_postgresql_exibe_erro_sem_criar_campanha(self):
        causa = RuntimeError('deadlock detected')
        causa.sqlstate = '40P01'

        def falhar(*args, **kwargs):
            raise OperationalError('deadlock detected') from causa

        with patch.object(Campaign.objects, 'create', side_effect=falhar):
            with self.assertLogs('app.views', level='WARNING'):
                response = self.client.post(self.url, self.dados)
        self.assertContains(response, 'O banco de dados está ocupado', status_code=503)
        self.assertContains(response, self.url, status_code=503)
        self.assertFalse(Campaign.objects.filter(dono=self.user).exists())

    def test_campanha_ou_nome_obrigatorio_e_exclusivo(self):
        campanha = Campaign.objects.create(dono=self.user, nome='Existente')
        for dados in (
            {**self.dados, 'nome_campanha': ''},
            {**self.dados, 'campanha': campanha.pk},
        ):
            response = self.client.post(self.url, dados)
            self.assertIn('nome_campanha', response.context['form'].errors)
        self.assertFalse(Character.objects.filter(campanha=campanha).exists())

    def test_acesso_autenticacao_csrf_e_link_hub(self):
        self.assertContains(self.client.get(reverse('hub')), self.url)
        client = Client(enforce_csrf_checks=True)
        self.assertRedirects(client.get(self.url), f'{reverse("login")}?next={self.url}')
        client.force_login(self.user)
        self.assertEqual(client.post(self.url, self.dados).status_code, 403)


@override_settings(ALLOWED_HOSTS=['testserver'])
class CampanhasTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(email='jogador@example.com')
        self.outro = get_user_model().objects.create_user(email='outro@example.com')
        self.client.force_login(self.user)
        self.url = reverse('campanhas')
        self.dados = {
            'nome_campanha': 'Nova jornada',
            'nome': 'Bongo',
            'pelagem_id': 'marrom',
            'oficio_id': 'atirador',
            'defeito_id': 'cheiro_de_pantano',
            'kit': 'atirador_1',
        }

    def criar_campanhas(self, quantidade):
        return [
            Campaign.objects.create(dono=self.user, nome=f'Campanha {i}', ativa=i != 0)
            for i in range(quantidade)
        ]

    def test_lista_somente_campanhas_proprias_e_dados_da_ficha(self):
        propria = Campaign.objects.create(dono=self.user, nome='Clareira')
        Campaign.objects.create(dono=self.outro, nome='Segredo alheio')
        Character.objects.create(
            campanha=propria, nome='Bongo', pelagem_id='marrom',
            oficio_id='lutador', defeito_id='rosto_marcado',
        )
        response = self.client.get(self.url)
        for texto in ('1 de 3 campanhas', 'Clareira', 'Ativa', 'Bongo', 'Lutador', 'nível 1'):
            self.assertContains(response, texto)
        self.assertContains(response, propria.criada_em.strftime('%d/%m/%Y'))
        self.assertNotContains(response, 'Segredo alheio')
        self.assertContains(response, reverse('nova_ficha'))
        hub = self.client.get(reverse('hub'))
        self.assertContains(hub, f'<a class="btn btn-secundario" href="{self.url}">Continuar Jogo</a>', html=True)
        self.assertNotContains(hub, '>Minhas campanhas</a>')

    def test_lista_vazia_e_link_para_campanha_sem_ficha(self):
        response = self.client.get(self.url)
        self.assertContains(response, '0 de 3 campanhas')
        self.assertContains(response, 'Você ainda não possui campanhas.')
        self.assertContains(response, reverse('nova_ficha'))
        campanha = Campaign.objects.create(dono=self.user, nome='Sem personagem')
        response = self.client.get(self.url)
        self.assertContains(response, 'Sem ficha')
        link = f'{reverse("nova_ficha")}?campanha={campanha.pk}'
        self.assertContains(response, link)
        response = self.client.get(link)
        self.assertEqual(str(response.context['form']['campanha'].value()), str(campanha.pk))

    def test_lista_nao_permite_iniciar_campanha_sem_ficha_ou_inativa(self):
        sem_ficha = Campaign.objects.create(dono=self.user, nome='Sem ficha')
        inativa = Campaign.objects.create(dono=self.user, nome='Inativa', ativa=False)
        disponivel = Campaign.objects.create(dono=self.user, nome='Pronta')
        Character.objects.create(
            campanha=inativa, nome='Bongo', pelagem_id='marrom',
            oficio_id='lutador', defeito_id='rosto_marcado',
        )
        Character.objects.create(
            campanha=disponivel, nome='Bongo', pelagem_id='marrom',
            oficio_id='lutador', defeito_id='rosto_marcado',
        )

        response = self.client.get(self.url)

        self.assertContains(
            response,
            f'<a class="acao-principal campanha-iniciar" href="{reverse("jogo_campanha", args=[disponivel.pk])}">Começar jogo</a>',
            html=True,
        )
        self.assertNotContains(response, reverse('jogo_campanha', args=[sem_ficha.pk]))
        self.assertNotContains(response, reverse('jogo_campanha', args=[inativa.pk]))
        self.assertContains(response, 'Campanha inativa — não é possível iniciar o jogo.')

    def test_limite_inclui_inativas_e_nao_afeta_campanha_existente(self):
        campanhas = self.criar_campanhas(3)
        response = self.client.get(self.url)
        self.assertContains(response, '3 de 3 campanhas')
        self.assertContains(response, 'Inativa')
        self.assertContains(response, 'disabled')
        self.assertContains(response, 'é preciso excluir uma')
        response = self.client.post(reverse('nova_ficha'), self.dados)
        self.assertContains(response, 'Limite de 3 campanhas atingido')
        self.assertEqual(Campaign.objects.filter(dono=self.user).count(), 3)
        response = self.client.post(reverse('nova_ficha'), {
            **self.dados, 'nome_campanha': '', 'campanha': campanhas[1].pk,
        })
        self.assertRedirects(response, reverse('hub'))
        self.assertTrue(Character.objects.filter(campanha=campanhas[1]).exists())

    def test_acima_do_limite_preserva_campanhas_e_recusa_nova(self):
        self.criar_campanhas(4)
        response = self.client.get(self.url)
        self.assertContains(response, '4 de 3 campanhas')
        self.assertContains(response, 'disabled')
        response = self.client.post(reverse('nova_ficha'), self.dados)
        self.assertContains(response, 'Limite de 3 campanhas atingido')
        self.assertEqual(Campaign.objects.filter(dono=self.user).count(), 4)

    def test_exclusao_e_criacao_apos_liberar_vaga(self):
        campanha = self.criar_campanhas(3)[0]
        ficha = Character.objects.create(
            campanha=campanha, nome='Bongo', pelagem_id='marrom',
            oficio_id='lutador', defeito_id='rosto_marcado',
        )
        npc = NPC.objects.create(campanha=campanha, nome='Mila')
        item = Item.objects.get(pk='machado_de_pedra')
        url = reverse('excluir_campanha', args=[campanha.pk])
        response = self.client.get(url)
        self.assertContains(response, 'apagados permanentemente')
        self.assertContains(response, 'NPCs')
        self.assertContains(response, 'csrfmiddlewaretoken')
        self.assertTrue(Campaign.objects.filter(pk=campanha.pk).exists())
        response = self.client.post(url, follow=True)
        self.assertRedirects(response, self.url)
        self.assertContains(response, 'Campanha excluída com sucesso.')
        self.assertFalse(Campaign.objects.filter(pk=campanha.pk).exists())
        self.assertFalse(Character.objects.filter(pk=ficha.pk).exists())
        self.assertFalse(NPC.objects.filter(pk=npc.pk).exists())
        self.assertTrue(Item.objects.filter(pk=item.pk).exists())
        response = self.client.post(reverse('nova_ficha'), self.dados)
        self.assertRedirects(response, reverse('hub'))
        self.assertEqual(Campaign.objects.filter(dono=self.user).count(), 3)

    def test_exclusao_alheia_e_recusada_em_get_e_post(self):
        campanha = Campaign.objects.create(dono=self.outro, nome='Alheia')
        url = reverse('excluir_campanha', args=[campanha.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertTrue(Campaign.objects.filter(pk=campanha.pk).exists())

    def test_autenticacao_e_csrf_na_exclusao(self):
        campanha = Campaign.objects.create(dono=self.user, nome='Segura')
        url = reverse('excluir_campanha', args=[campanha.pk])
        client = Client(enforce_csrf_checks=True)
        self.assertRedirects(client.get(self.url), f'{reverse("login")}?next={self.url}')
        self.assertRedirects(client.get(url), f'{reverse("login")}?next={url}')
        client.force_login(self.user)
        self.assertEqual(client.post(url).status_code, 403)
        self.assertTrue(Campaign.objects.filter(pk=campanha.pk).exists())
        self.assertEqual(client.get(url).status_code, 200)
        token = client.cookies['csrftoken'].value
        self.assertRedirects(client.post(url, {'csrfmiddlewaretoken': token}), self.url)


@override_settings(ALLOWED_HOSTS=['testserver'])
class CampanhasConcorrenciaTests(TransactionTestCase):
    def test_post_com_csrf_persiste_campanha_e_personagem(self):
        user = get_user_model().objects.create_user(email='persistencia@example.com')
        client = Client(enforce_csrf_checks=True)
        client.force_login(user)
        url = reverse('nova_ficha')
        pagina = client.get(url)
        self.assertContains(pagina, '<form method="post"', html=False)
        self.assertContains(pagina, 'csrfmiddlewaretoken')
        self.assertContains(pagina, '<button type="submit">Criar ficha</button>', html=True)
        response = client.post(url, {
            'csrfmiddlewaretoken': client.cookies['csrftoken'].value,
            'nome_campanha': 'Campanha persistida',
            'nome': 'Bongo', 'pelagem_id': 'marrom', 'oficio_id': 'atirador',
            'defeito_id': 'cheiro_de_pantano', 'kit': 'atirador_1',
        })
        self.assertRedirects(response, reverse('hub'))
        close_old_connections()
        campanha = Campaign.objects.get(dono=user, nome='Campanha persistida')
        self.assertTrue(Character.objects.filter(campanha=campanha, nome='Bongo').exists())

    @skipUnlessDBFeature('has_select_for_update')
    def test_criacoes_simultaneas_respeitam_limite(self):
        user = get_user_model().objects.create_user(email='concorrente@example.com')
        for i in range(2):
            Campaign.objects.create(dono=user, nome=f'Existente {i}')
        barreira = Barrier(2)
        dados = {
            'nome_campanha': 'Nova campanha', 'nome': 'Bongo',
            'pelagem_id': 'marrom', 'oficio_id': 'atirador',
            'defeito_id': 'cheiro_de_pantano', 'kit': 'atirador_1',
        }

        def criar():
            close_old_connections()
            try:
                client = Client()
                client.force_login(user)
                barreira.wait(timeout=10)
                response = client.post(reverse('nova_ficha'), dados)
                return response.status_code, response.content.decode()
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            resultados = list(executor.map(lambda _: criar(), range(2)))
        self.assertEqual(sorted(status for status, _ in resultados), [200, 302])
        self.assertTrue(any('Limite de 3 campanhas atingido' in texto for _, texto in resultados))
        self.assertEqual(Campaign.objects.filter(dono=user).count(), 3)
