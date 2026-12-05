import logging
import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .forms import RegisterForm


LOGGER = logging.getLogger(__name__)


def home(request):
    return render(request, 'app/home.html')


@login_required
def hub(request):
    return render(request, 'app/hub.html')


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
