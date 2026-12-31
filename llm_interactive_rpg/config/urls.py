"""
URL configuration for llm_interactive_rpg project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from functools import partial
from re import escape

from django.conf import settings
from django.contrib import admin
from django.contrib.staticfiles.views import serve as serve_static
from django.urls import path, include, re_path
from django.views import defaults
from app import views
from app.auth import EmailLoginView, login_blocked
from app.forms import EmailAuthenticationForm
import config.admin  # noqa: F401 — registra os modelos no painel administrativo

handler404 = partial(defaults.page_not_found, template_name='error/404.html')
handler500 = partial(defaults.server_error, template_name='error/500.html')

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', views.home, name='home'),
    path('hub/', views.hub, name='hub'),
    path('campanhas/', views.campanhas, name='campanhas'),
    path('campanhas/<int:pk>/ficha/', views.ficha_personagem, name='ficha_personagem'),
    path('campanhas/<int:pk>/excluir/', views.excluir_campanha, name='excluir_campanha'),
    path('fichas/nova/', views.nova_ficha, name='nova_ficha'),
    path('jogo/', views.jogo_demo, name='jogo_demo'),
    path('jogo/<int:pk>/', views.jogo_campanha, name='jogo_campanha'),
    path('jogo/iniciar/', views.iniciar_jogo, name='iniciar_jogo'),
    path('jogo/campanha/turno/', views.turno_campanha, name='turno_campanha'),
    path('jogo/turno/', views.turno_demo, name='turno_demo'),
    path('teste-500/', views.teste_500, name='teste_500'),
    path('contas/login/', EmailLoginView.as_view(
        template_name='accounts/login.html',
        authentication_form=EmailAuthenticationForm,
    ), name='login'),
    path('contas/bloqueado/', login_blocked, name='login_blocked'),
    path('contas/cadastro/', views.register, name='register'),
    path('contas/', include('django.contrib.auth.urls')),
]

if settings.SERVE_STATIC_DEV:
    urlpatterns += [
        re_path(
            rf'^{escape(settings.STATIC_URL.lstrip("/"))}(?P<path>.*)$',
            serve_static,
            {'insecure': True},
        ),
    ]
