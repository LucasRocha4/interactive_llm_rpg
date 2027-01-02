import json

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from .models import Campaign
from .models.catalogos import carregar_catalogo, registros_por_id


class RegisterForm(UserCreationForm):
    email = forms.EmailField(label='E-mail')

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ('email',)

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if get_user_model().objects.filter(email__iexact=email).exists():
            raise ValidationError('Não foi possível criar a conta com esses dados.')
        return email


class EmailAuthenticationForm(AuthenticationForm):
    def clean(self):
        email = self.cleaned_data.get('username')
        if email:
            self.cleaned_data['username'] = email.strip().lower()
        return super().clean()


class CharacterForm(forms.Form):
    campanha = forms.ModelChoiceField(
        label='Campanha existente', queryset=Campaign.objects.none(), required=False,
        empty_label='Criar uma nova campanha',
    )
    nome_campanha = forms.CharField(
        label='Nome da nova campanha', max_length=120, required=False,
    )
    nome = forms.CharField(label='Nome do macaco', max_length=100)
    pelagem_id = forms.ChoiceField(label='Pelagem')
    oficio_id = forms.ChoiceField(label='Ofício')
    defeito_id = forms.ChoiceField(label='Defeito')
    kit = forms.CharField(
        label='Kit inicial', required=False, widget=forms.Select,
        help_text='Escolha um kit da coluna do ofício. Ofícios com itens fixos não precisam de kit.',
    )
    arma_favorita_id = forms.ChoiceField(
        label='Arma favorita', required=False,
        choices=[('', 'Escolha uma arma do kit inicial')],
        help_text='Ataques sem arma indicada usam esta arma. Se ela não estiver equipada, outra arma equipada será usada.',
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['campanha'].queryset = Campaign.objects.filter(
            dono=user, ativa=True, personagens__isnull=True,
        )
        for campo, catalogo in (
            ('pelagem_id', 'pelagens'), ('oficio_id', 'oficios'), ('defeito_id', 'defeitos'),
        ):
            self.fields[campo].choices = [('', 'Selecione uma opção')] + [
                (item['id'], item['nome']) for item in carregar_catalogo(catalogo)
            ]
        self.fields['oficio_id'].widget.attrs['data-kit-oficios'] = json.dumps({
            oficio['id']: {
                'coluna': oficio['equipamento_inicial'].get('coluna'),
                'fixo': 'itens' in oficio['equipamento_inicial'],
                'armas': list(dict.fromkeys(
                    item['equipamento_id']
                    for item in oficio['equipamento_inicial'].get('itens', [])
                    if registros_por_id('equipamentos').get(item['equipamento_id'], {}).get('categoria') == 'arma'
                )),
            }
            for oficio in carregar_catalogo('oficios')
        })
        kits = carregar_catalogo('kits')
        catalogo_itens = registros_por_id('equipamentos')
        self.fields['kit'].widget.choices = [('', 'Selecione um kit')] + [
            (kit['id'], f"{kit['coluna'].capitalize()} — {kit['texto_original']}")
            for kit in kits
        ]
        self.fields['kit'].widget.attrs.update({
            'data-kit-colunas': json.dumps({kit['id']: kit['coluna'] for kit in kits}),
            'data-kit-armas': json.dumps({
                kit['id']: list(dict.fromkeys(
                    item['equipamento_id'] for item in kit['itens']
                    if catalogo_itens.get(item['equipamento_id'], {}).get('categoria') == 'arma'
                ))
                for kit in kits
            }),
            'disabled': True,
        })
        self.fields['arma_favorita_id'].choices += [
            (item['id'], item['nome'])
            for item in carregar_catalogo('equipamentos')
            if item['categoria'] == 'arma'
        ]

    def clean(self):
        dados = super().clean()
        campanha = dados.get('campanha')
        nome_campanha = dados.get('nome_campanha')
        if campanha and nome_campanha:
            self.add_error('nome_campanha', 'Escolha uma campanha existente ou informe um novo nome, não ambos.')
        elif not campanha and not nome_campanha and 'campanha' not in self.errors:
            self.add_error('nome_campanha', 'Informe o nome da nova campanha ou escolha uma existente.')

        oficio = registros_por_id('oficios').get(dados.get('oficio_id'))
        if oficio and 'coluna' in oficio['equipamento_inicial']:
            kit = registros_por_id('kits').get(dados.get('kit'))
            if not kit or kit['coluna'] != oficio['equipamento_inicial']['coluna']:
                self.add_error('kit', 'Escolha um kit da coluna correspondente ao ofício.')
        if oficio and 'kit' not in self.errors:
            equipamentos, _ = self._itens_iniciais_para(
                dados.get('oficio_id'), dados.get('kit'),
            )
            armas = {
                item_id for item_id in equipamentos
                if registros_por_id('equipamentos')[item_id]['categoria'] == 'arma'
            }
            favorita = dados.get('arma_favorita_id')
            if favorita and favorita not in armas:
                self.add_error('arma_favorita_id', 'Escolha uma arma que faça parte do kit inicial.')
        return dados

    @staticmethod
    def _itens_iniciais_para(oficio_id, kit_id):
        oficio = registros_por_id('oficios')[oficio_id]
        inicial = oficio['equipamento_inicial']
        itens = inicial['itens'] if 'itens' in inicial else registros_por_id('kits')[kit_id]['itens']
        catalogo = registros_por_id('equipamentos')
        equipamentos = []
        inventario = {}
        for item in itens:
            item_id = item['equipamento_id']
            quantidade = item['quantidade']
            if item_id == 'saco_com_pedras':
                item_id, quantidade = 'pedra', quantidade * 10
            if catalogo[item_id]['categoria'] in ('arma', 'protecao'):
                equipamentos.extend([item_id] * quantidade)
            else:
                inventario[item_id] = inventario.get(item_id, 0) + quantidade
        return equipamentos, inventario

    def itens_iniciais(self):
        return self._itens_iniciais_para(
            self.cleaned_data['oficio_id'], self.cleaned_data['kit'],
        )


class NomePersonagemForm(forms.Form):
    nome = forms.CharField(label='Nome do macaco', max_length=100)
