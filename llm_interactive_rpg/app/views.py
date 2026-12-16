import logging
import uuid

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError, transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from .forms import CharacterForm, RegisterForm
from .models import Campaign, Character
from .models.catalogos import registros_por_id


LOGGER = logging.getLogger(__name__)


def home(request):
    return render(request, 'app/home.html')


@login_required
def hub(request):
    return render(request, 'app/hub.html')


@login_required
def campanhas(request):
    campanhas_usuario = list(
        Campaign.objects.filter(dono=request.user)
        .prefetch_related('personagens').order_by('-criada_em', '-pk')
    )
    oficios = registros_por_id('oficios')
    for campanha in campanhas_usuario:
        campanha.ficha = next(iter(campanha.personagens.all()), None)
        if campanha.ficha:
            campanha.nome_oficio = oficios[campanha.ficha.oficio_id]['nome']
    return render(request, 'app/campanhas.html', {
        'campanhas': campanhas_usuario,
        'total': len(campanhas_usuario),
        'limite': Campaign.LIMITE_POR_USUARIO,
        'pode_criar': len(campanhas_usuario) < Campaign.LIMITE_POR_USUARIO,
    })


@login_required
@require_http_methods(['GET', 'POST'])
def excluir_campanha(request, pk):
    campanha = get_object_or_404(Campaign, pk=pk, dono=request.user)
    if request.method == 'POST':
        campanha.delete()
        messages.success(request, 'Campanha excluída com sucesso.')
        return redirect('campanhas')
    return render(request, 'app/excluir_campanha.html', {'campanha': campanha})


@login_required
def nova_ficha(request):
    form = CharacterForm(
        request.POST if request.method == 'POST' else None, user=request.user,
        initial={'campanha': request.GET.get('campanha')},
    )
    if request.method == 'POST' and form.is_valid():
        campanha = form.cleaned_data['campanha']
        try:
            with transaction.atomic():
                if campanha:
                    campanha = Campaign.objects.select_for_update().filter(
                        pk=campanha.pk, dono=request.user, ativa=True,
                    ).first()
                    if campanha is None or campanha.personagens.exists():
                        form.add_error('campanha', 'Esta campanha não está mais disponível.')
                else:
                    usuarios = get_user_model().objects
                    dono = usuarios.select_for_update().get(pk=request.user.pk)
                    if Campaign.objects.filter(dono=dono).count() >= Campaign.LIMITE_POR_USUARIO:
                        form.add_error(
                            'nome_campanha',
                            f'Limite de {Campaign.LIMITE_POR_USUARIO} campanhas atingido. Exclua uma campanha para criar outra.',
                        )
                    else:
                        campanha = Campaign.objects.create(
                            dono=dono, nome=form.cleaned_data['nome_campanha'],
                        )
                if not form.errors:
                    equipamentos, inventario = form.itens_iniciais()
                    Character.objects.create(
                        campanha=campanha, nome=form.cleaned_data['nome'],
                        pelagem_id=form.cleaned_data['pelagem_id'],
                        oficio_id=form.cleaned_data['oficio_id'],
                        defeito_id=form.cleaned_data['defeito_id'],
                        equipamentos=equipamentos, inventario=inventario,
                    )
        except ValidationError as erro:
            if hasattr(erro, 'error_dict'):
                for campo, erros in erro.error_dict.items():
                    form.add_error(campo if campo in form.fields else None, erros)
            else:
                form.add_error(None, erro)
        except IntegrityError:
            if campanha and Character.objects.filter(campanha=campanha).exists():
                form.add_error('campanha', 'Esta campanha já possui uma ficha.')
            else:
                raise
        except OperationalError as erro:
            sqlstate = getattr(erro.__cause__, 'sqlstate', None)
            if sqlstate not in {'40001', '40P01', '55P03'}:
                raise
            LOGGER.warning('Banco de dados ocupado ao criar ficha; tente novamente.')
            return render(request, 'app/banco_ocupado.html', status=503)
        if not form.errors:
            messages.success(request, 'Ficha criada com sucesso!')
            return redirect('campanhas')
    return render(request, 'app/nova_ficha.html', {'form': form})


@login_required
def jogo_demo(request):
    return render(request, 'app/jogo.html', {
        'ultimo_turno': request.session.get('jogo_demo', {}).get('ultimo_turno'),
    })


@login_required
@require_POST
def turno_demo(request):
    from .main import personagem_simulado
    from .motor.regras_engine import MotorRegras
    from .pipeline.motor_bridge import despachar_para_motor, montar_pedido_motor
    from .pipeline.narrador_ia import narrar_resultado
    from .pipeline.parser_ia import criar_cena_atual, interpretar_acao

    texto = request.POST.get('acao', '').strip()
    if not texto or len(texto) > 500:
        return JsonResponse({'erro': 'Descreva sua ação em até 500 caracteres.'}, status=400)

    motor = MotorRegras()
    estado = request.session.get('jogo_demo')
    if estado is None:
        personagem = personagem_simulado(motor)
        cena = criar_cena_atual(personagem)
    else:
        personagem, cena = estado['personagem'], estado['cena']

    try:
        intent = interpretar_acao(texto, personagem, cena)
    except Exception:
        LOGGER.exception('Falha ao interpretar ação da demonstração.')
        return JsonResponse({'erro': 'Não foi possível interpretar sua ação. Tente novamente.'}, status=503)

    pedido = montar_pedido_motor(intent, uuid.uuid4().hex)
    resultado = despachar_para_motor(pedido, personagem, cena, motor)
    narracao = narrar_resultado(texto, resultado)
    rolagens = [
        rolagem['dado_escolhido']
        for rolagem in resultado.rolagens
        if rolagem.get('executada') and rolagem.get('dado_escolhido') is not None
    ]
    resposta = {'rolagens': rolagens, 'narracao': narracao}
    request.session['jogo_demo'] = {
        'personagem': resultado.estado_atualizado['personagem'],
        'cena': resultado.estado_atualizado['cena'],
        'ultimo_turno': resposta,
    }
    return JsonResponse(resposta)


def register(request):
    form = RegisterForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Conta criada. Entre para continuar.')
        return redirect('login')
    return render(request, 'accounts/register.html', {'form': form})


def teste_500(request):
    raise RuntimeError('Erro 500 temporário para validar a página personalizada.')
