import json
import logging
import uuid

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError, transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods, require_POST

from .forms import CharacterForm, RegisterForm
from .models import Campaign, Character
from .models.catalogos import registros_por_id


LOGGER = logging.getLogger(__name__)
LIMITE_HISTORICO_CAMPANHA = 8


def _json_payload(request):
    if request.content_type and request.content_type.split(';', 1)[0].strip() == 'application/json':
        try:
            payload = json.loads(request.body or b'{}')
        except (TypeError, ValueError, json.JSONDecodeError):
            return None
        return payload if isinstance(payload, dict) else None
    return request.POST


def _estado_campanha(campanha, ficha, cena, narracao=None):
    personagem = ficha.para_estado_motor()
    equipamento = personagem.get('equipamentos', [])
    estado = campanha.estado_jogo
    objetivo = cena.get('objetivo')
    concluido = objetivo in cena.get('fatos', [])
    alvo_objetivo = next((
        inimigo['nome'] for inimigo in cena.get('inimigos', [])
        if f"derrotar:{inimigo['id']}" == objetivo
    ), '')
    resposta = {
        'campanha_id': campanha.pk,
        'narracao': narracao if narracao is not None else (
            estado.get('ultima_narracao') or campanha.abertura or 'A história ainda não começou.'
        ),
        'abertura': campanha.abertura,
        'local_atual': cena.get('local_atual') or campanha.local_atual or 'Clareira do Rio',
        'objetivo': (
            'Desafio concluído. Digite “próxima cena” para seguir.'
            if concluido and objetivo == 'derrotar:rato_01'
            else 'Desafio concluído.' if concluido
            else f'Derrotar {alvo_objetivo}' if alvo_objetivo else ''
        ),
        'ambiente': 'floresta',
        'personagem': personagem,
        'inimigos': cena.get('inimigos', []),
        'rolagem_pendente': (estado.get('pendencia') or {}).get('id'),
        'ultimas_acoes': [entrada['texto'] for entrada in reversed(estado.get('historico', []))],
    }
    if equipamento:
        resposta['personagem']['equipamento'] = equipamento[0]
    return resposta


def _campanha_e_ficha(request, campanha_id, *, bloquear=False):
    campanhas = Campaign.objects.filter(dono=request.user, ativa=True)
    if bloquear:
        campanhas = campanhas.select_for_update()
    campanha = get_object_or_404(campanhas, pk=campanha_id)
    return campanha, campanha.personagens.first()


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
@ensure_csrf_cookie
def jogo_campanha(request, pk):
    campanha, ficha = _campanha_e_ficha(request, pk)
    if ficha is None:
        return redirect('campanhas')
    from .pipeline.parser_ia import criar_cena_atual, normalizar_cena_por_objetivo

    personagem = ficha.para_estado_motor()
    cena_salva = campanha.estado_jogo.get('cena')
    cena = normalizar_cena_por_objetivo(cena_salva or criar_cena_atual(personagem))
    if cena_salva is not None and cena != cena_salva:
        estado = dict(campanha.estado_jogo)
        estado['cena'] = cena
        campanha.estado_jogo = estado
        campanha.save(update_fields=('estado_jogo',))
    estado_inicial = _estado_campanha(campanha, ficha, cena)
    return render(request, 'app/jogo_campanha.html', {
        'campanha': campanha,
        'ficha': ficha,
        'cena': cena,
        'estado_inicial': estado_inicial,
        'contexto_iniciado': bool(campanha.abertura),
    })


@login_required
@require_POST
@transaction.atomic
def iniciar_jogo(request):
    from .pipeline.narrador_ia import gerar_abertura, validar_entrada_abertura

    payload = _json_payload(request)
    if payload is None:
        return JsonResponse({'erro': 'JSON inválido.'}, status=400)
    try:
        campanha_id = int(payload.get('campanha_id'))
    except (TypeError, ValueError):
        return JsonResponse({'erro': 'Informe uma campanha válida.'}, status=400)
    tema = payload.get('tema_inicial', payload.get('contexto_inicial', ''))
    valido, erro_entrada = validar_entrada_abertura(tema, 'x')
    if not valido:
        return JsonResponse({'erro': erro_entrada}, status=400)
    tema = tema.strip()

    campanha, ficha = _campanha_e_ficha(request, campanha_id, bloquear=True)
    if ficha is None:
        return JsonResponse({'erro': 'A campanha precisa ter uma ficha antes de começar.'}, status=400)
    valido, erro_entrada = validar_entrada_abertura(tema, ficha.nome)
    if not valido:
        return JsonResponse({'erro': erro_entrada}, status=400)

    from .pipeline.parser_ia import criar_cena_atual
    cena = campanha.estado_jogo.get('cena') or criar_cena_atual(ficha.para_estado_motor())
    if campanha.abertura and campanha.estado_jogo:
        return JsonResponse(_estado_campanha(campanha, ficha, cena))

    abertura = gerar_abertura(
        nome_personagem=ficha.nome,
        nome_campanha=campanha.nome,
        tema=tema,
    )
    campanha.tema_inicial = tema
    campanha.abertura = abertura
    campanha.save(update_fields=('tema_inicial', 'abertura'))

    return JsonResponse(_estado_campanha(campanha, ficha, cena, abertura))


@login_required
@require_POST
@transaction.atomic
def turno_campanha(request):
    from .motor.regras_engine import MotorRegras
    from .pipeline.motor_bridge import despachar_para_motor, montar_pedido_motor
    from .pipeline.narrador_ia import narrar_resultado
    from .pipeline.parser_ia import criar_cena_atual, criar_proxima_cena, interpretar_acao, normalizar_cena_por_objetivo
    from .pipeline.schemas import PedidoMotor

    payload = _json_payload(request)
    if payload is None:
        return JsonResponse({'erro': 'JSON inválido.'}, status=400)
    try:
        campanha_id = int(payload.get('campanha_id'))
    except (TypeError, ValueError):
        return JsonResponse({'erro': 'Informe uma campanha válida.'}, status=400)
    rolar = 'rolagem_id' in payload
    if rolar:
        rolagem_id = payload.get('rolagem_id')
        if not isinstance(rolagem_id, str) or len(rolagem_id) != 32 or 'acao' in payload:
            return JsonResponse({'erro': 'Informe apenas a rolagem pendente.'}, status=400)
    else:
        texto = payload.get('acao', '')
        if not isinstance(texto, str) or not texto.strip() or len(texto.strip()) > 500:
            return JsonResponse({'erro': 'Descreva sua ação em até 500 caracteres.'}, status=400)
        texto = texto.strip()

    campanha, ficha = _campanha_e_ficha(request, campanha_id, bloquear=True)
    if ficha is None:
        return JsonResponse({'erro': 'A campanha precisa ter uma ficha antes de jogar.'}, status=400)
    if not campanha.abertura:
        return JsonResponse({'erro': 'Comece a história antes de jogar.'}, status=409)

    estado = campanha.estado_jogo
    pendencia = estado.get('pendencia')
    if rolar and (not pendencia or rolagem_id != pendencia['id']):
        return JsonResponse({
            'erro': 'Esta rolagem não está pendente. Recarregue a campanha para ver o turno atual.',
            'rolagem_pendente': pendencia['id'] if pendencia else None,
        }, status=409)
    if not rolar and pendencia:
        return JsonResponse({
            'erro': 'Role o dado para concluir a ação anterior.',
            'rolagem_pendente': pendencia['id'],
        }, status=409)

    personagem = ficha.para_estado_motor()
    cena_salva = estado.get('cena')
    cena = normalizar_cena_por_objetivo(cena_salva or criar_cena_atual(personagem))
    if cena_salva is not None and cena != cena_salva:
        estado['cena'] = cena
        campanha.save(update_fields=('estado_jogo',))
    try:
        if rolar:
            texto = pendencia['texto']
            pedido = PedidoMotor.model_validate(pendencia['pedido'])
        else:
            intent = interpretar_acao(texto, personagem, cena)
            pedido = montar_pedido_motor(intent, uuid.uuid4().hex)
        resultado = despachar_para_motor(
            pedido, personagem, cena, MotorRegras(aguardar_rolagem=not rolar),
        )
    except Exception:
        LOGGER.exception('Falha ao processar ação da campanha.')
        return JsonResponse({'erro': 'Não foi possível processar sua ação.'}, status=503)

    if resultado.status == 'aguardando_rolagem':
        estado['pendencia'] = {
            'id': pedido.requisicao_id, 'pedido': pedido.to_json_payload(), 'texto': texto,
        }
        campanha.save(update_fields=('estado_jogo',))
        return JsonResponse({'rolagens': [], **_estado_campanha(campanha, ficha, cena)})

    historico = estado.get('historico', [])
    resultado.abertura = campanha.abertura
    resultado.historico_narrativo = [
        {campo: entrada[campo] for campo in ('turno', 'acao', 'alvo', 'sucesso', 'narracao')}
        for entrada in historico if entrada['status'] == 'executado'
    ]
    if resultado.status == 'executado':
        resultado.alvo_narrativo = next((
            entidade['nome']
            for grupo in ('inimigos', 'npcs', 'locais', 'objetos')
            for entidade in cena.get(grupo, [])
            if entidade.get('id') == pedido.parametros.alvo_id and entidade.get('nome')
        ), '')
    cena_atualizada = resultado.estado_atualizado.get('cena', cena)
    personagem_atualizado = resultado.estado_atualizado.get('personagem', personagem)
    if resultado.sucesso and resultado.acao_executada == 'encerrar_cena' and cena_atualizada.get('encerrada'):
        proxima = criar_proxima_cena(cena_atualizada, personagem_atualizado)
        if proxima is not None:
            cena_atualizada = proxima
            narracao = 'Você deixa a clareira para trás e chega à margem do rio. Uma cobra-d’água se ergue junto às pedras. O que você faz?'
        else:
            narracao = 'Você concluiu o último desafio disponível nesta campanha.'
    else:
        narracao = narrar_resultado(resultado)
    if personagem_atualizado != ficha.para_estado_motor():
        ficha.atualizar_do_estado_motor(personagem_atualizado)
        ficha.save()
    estado['cena'] = cena_atualizada
    estado['ultima_narracao'] = narracao
    estado.pop('pendencia', None)
    if resultado.status == 'executado':
        historico.append({
            'turno': cena_atualizada.get('turno', 0),
            'texto': texto,
            'acao': resultado.acao_executada,
            'alvo': resultado.alvo_narrativo,
            'status': resultado.status,
            'sucesso': resultado.sucesso,
            'narracao': narracao[:800],
        })
        estado['historico'] = historico[-LIMITE_HISTORICO_CAMPANHA:]
    campanha.save(update_fields=('estado_jogo',))
    testes = [r for r in resultado.rolagens if r.get('executada') and r.get('dado_escolhido') is not None]
    if testes:
        LOGGER.info(
            'Resultado do dado campanha_id=%s: %s',
            campanha.pk,
            json.dumps({
                'acao': resultado.acao_executada,
                'testes': [
                    {
                        'd20': r.get('valor_natural', r.get('dado_escolhido')),
                        'modificador': r.get('modificadores', r.get('modificador', 0)),
                        'total': r.get('total'),
                        'dificuldade': r.get('dt', r.get('alvo_numero')),
                        'resultado': r.get('resultado', 'sucesso' if resultado.sucesso else 'falha'),
                    }
                    for r in testes
                ],
            }, ensure_ascii=False),
        )
    return JsonResponse({
        'rolagens': [r['dado_escolhido'] for r in testes],
        'totais_testes': [r.get('total') for r in testes],
        **_estado_campanha(campanha, ficha, cena_atualizada, narracao),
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
    narracao = narrar_resultado(resultado)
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
