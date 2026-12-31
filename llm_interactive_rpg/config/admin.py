from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from app.models import Campaign, Character, Item, NPC, User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    ordering = ("email",)
    list_display = ("email", "is_staff", "is_active")
    search_fields = ("email",)
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Informações pessoais", {"fields": ("first_name", "last_name")}),
        ("Permissões", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Datas", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "password1", "password2", "is_staff", "is_superuser")}),
    )


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ("nome", "dono", "local_atual", "ativa", "criada_em")
    list_filter = ("ativa",)
    search_fields = ("nome", "descricao")
    readonly_fields = ("criada_em",)


@admin.register(Character)
class CharacterAdmin(admin.ModelAdmin):
    list_display = ("nome", "campanha", "nivel", "oficio_id", "pelagem_id", "defesa")
    list_filter = ("campanha", "nivel", "oficio_id", "pelagem_id")
    search_fields = ("nome", "campanha__nome")


@admin.register(NPC)
class NPCAdmin(admin.ModelAdmin):
    list_display = ("nome", "campanha", "local", "ativo")
    list_filter = ("campanha", "ativo")
    search_fields = ("nome", "campanha__nome", "descricao")


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ("id", "nome", "categoria", "dano", "protecao", "arremessavel")
    list_filter = ("categoria", "a_distancia", "arremessavel")
    search_fields = ("id", "nome")
