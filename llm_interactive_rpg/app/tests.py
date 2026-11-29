from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.test import Client, TestCase, override_settings
from django.urls import reverse


@override_settings(ALLOWED_HOSTS=['testserver'])
class FrontendTests(TestCase):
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
                      'app/js/index_modelo_2.js', 'app/js/hub.js'):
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
