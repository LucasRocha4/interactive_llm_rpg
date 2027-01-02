from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from app.models import Campaign, Character


class TestIlhasReact(TestCase):
    def test_home_expoe_cenarios_e_raizes_das_ilhas(self):
        resposta = self.client.get(reverse('home'))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'id="tetragon-bg-root"')
        self.assertContains(resposta, 'id="tetragon-intro-carousel-root"')
        self.assertContains(resposta, 'id="tetragon-cenarios"')
        for cenario in ('auria', 'vesper', 'obsidiana'):
            self.assertContains(resposta, f'"id": "{cenario}"')

    def test_jogo_mantem_contrato_e_ilhas(self):
        usuario = get_user_model().objects.create_user(email='ilhas@example.com')
        campanha = Campaign.objects.create(dono=usuario, nome='Ilhas')
        Character.objects.create(
            campanha=campanha, nome='Bongo', pelagem_id='marrom',
            oficio_id='lutador', defeito_id='cheiro_de_pantano',
        )
        self.client.force_login(usuario)
        resposta = self.client.get(reverse('jogo_campanha', args=[campanha.pk]))
        self.assertContains(resposta, 'id="tetragon-dice-root"')
        self.assertContains(resposta, 'id="tetragon-intro-carousel-root"')
        self.assertContains(resposta, 'data-url-acao="/jogo/campanha/turno/"')
        self.assertContains(resposta, 'id="btnRolar"')
        self.assertContains(resposta, 'id="cartoes"')  # fallback legado continua no HTML

    def test_pagina_funciona_sem_build_do_vite(self):
        from unittest import mock
        with mock.patch('app.templatetags.vite._manifest', return_value=None):
            resposta = self.client.get(reverse('home'))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'data-ilhas="false"')
        self.assertNotContains(resposta, '/static/dist/')
