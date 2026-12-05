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
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path, include
from app import views

urlpatterns = [
    path('guilu/', admin.site.urls),
    path('', views.home, name='home'),
    path('hub/', views.hub, name='hub'),
    path('jogo/', views.jogo_demo, name='jogo_demo'),
    path('jogo/turno/', views.turno_demo, name='turno_demo'),
    path('teste-500/', views.teste_500, name='teste_500'),
    path('contas/login/', auth_views.LoginView.as_view(
        template_name='accounts/login.html',
    ), name='login'),
    path('contas/cadastro/', views.register, name='register'),
    path('contas/', include('django.contrib.auth.urls')),
]
