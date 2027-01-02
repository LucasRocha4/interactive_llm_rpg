import json
import logging
import uuid
from copy import deepcopy

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError, transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods, require_POST

from .cenarios import (
    carregar_cenario,
    criar_cena_campanha,
    listar_cenarios,
    migrar_cena_para_saidas,
    resumo_para_narrador,
)
from .motor.progressao import (
    aplicar_cena_do_cenario, cena_usa_saidas, processar_progressao, texto_objetivo,
)
from .motor.social import (
    aplicar_consequencias, lembrar, pagamento_acordado, revelar_segredo, rotulo_humor,
)
from .forms import CharacterForm, NomePersonagemForm, RegisterForm
from .models import Campaign, Character
from .models.catalogos import registros_por_id


LOGGER = logging.getLogger(__name__)
LIMITE_HISTORICO_CAMPANHA = 8
TIPOS_DE_DESLOCAMENTO = {'mover', 'falar', 'investigar', 'outro'}


def _status_missao(estado, cenario):
    """Status da missão macro do cenário (compatível com campanhas salvas antes dele)."""
    objetivo = cenario['objetivo']
    status = estado.get('missoes', {}).get(objetivo['id'])
    if status:
        return status
    if estado.get('flags', {}).get('objetivo_concluido'):
        return 'concluida'
    return objetivo.get('status_inicial', 'disponivel')


def _pagar_recompensa(cenario, ficha, flags, cena):
    """Conclui a missão e devolve quanto ouro foi pago agora."""
    fatos = cena.setdefault('fatos', [])
    fato = f"cenario:{cenario['objetivo']['id']}"
    if fato not in fatos:
        fatos.append(fato)
    flags['objetivo_concluido'] = True
    if flags.get('recompensa_paga'):
        return 0
    valor = pagamento_acordado(cena, cenario['recompensa']['ouro'])
    ficha.ouro += valor
    flags['recompensa_paga'] = True
    ficha.save(update_fields=('ouro',))
    return valor


def _anexar_pagamento(resultado, valor):
    if valor:
        resultado.ouro_recebido += valor
        resultado.fatos_mundo.append(f'Você recebe {valor} peças de ouro pelo serviço.')


def _aplicar_progressao(campanha, ficha, estado, cena, cenario, *, sinais, destino):
    """Roda a progressão (validar → sinais → missão → transição)."""
    flags = estado.setdefault('flags', {})
    missoes = estado.setdefault('missoes', {})
    missoes.setdefault(cenario['objetivo']['id'], _status_missao(estado, cenario))
    prog = processar_progressao(
        cena=cena, cenario=cenario, missoes=missoes, flags=flags,
        sinais=sinais, destino_cena_id=destino,
    )
    if prog.transicao_realizada:
        campanha.local_atual = cena['local_atual']
    contratante = cenario['objetivo'].get('contratante_id')
    if contratante and prog.mudancas_missao:
        lembrar(cena, contratante, prog.mudancas_missao[0])
    pagamento = _pagar_recompensa(cenario, ficha, flags, cena) if prog.missao_concluida else 0
    return prog, pagamento


def _anexar_progressao(resultado, prog, pagamento):
    resultado.cena_anterior = prog.cena_anterior
    resultado.cena_atual = prog.cena_atual
    resultado.transicao_realizada = prog.transicao_realizada
    resultado.mudancas_missao = prog.mudancas_missao
    resultado.pendencia_em_cena = prog.pendencia_em_cena
    _anexar_pagamento(resultado, pagamento)


def _resultado_de_progressao(prog, personagem, cena):
    """ResultadoMotor de um turno de deslocamento, sem rolagem e em linguagem de mundo."""
    from .pipeline.schemas import MotivoBloqueio, ResultadoMotor

    base = {'estado_atualizado': {'personagem': personagem, 'cena': cena}}
    if prog.motivo_bloqueio:
        return ResultadoMotor(
            status='bloqueado_condicao', sucesso=False, acao_executada='mover',
            motivo_bloqueio=MotivoBloqueio(codigo='SAIDA_BLOQUEADA', detalhe=prog.motivo_bloqueio),
            efeitos=[prog.motivo_bloqueio], fatos_para_narracao=[prog.motivo_bloqueio],
            **base,
        )
    if not prog.transicao_realizada:
        pergunta = 'Não ficou claro para onde você quer ir.'
        return ResultadoMotor(
            status='aguardando_esclarecimento', sucesso=False, acao_executada='mover',
            efeitos=[pergunta], **base,
        )
    cena['turno'] = cena.get('turno', 0) + 1
    return ResultadoMotor(
        status='executado', sucesso=True, acao_executada='mover',
        fatos_para_narracao=[f"Você deixa {prog.cena_anterior} e chega a {prog.cena_atual}."],
        alvo_narrativo=prog.cena_atual or '',
        **base,
    )


def _json_payload(request):
    if request.content_type and request.content_type.split(';', 1)[0].strip() == 'application/json':
        try:
            payload = json.loads(request.body or b'{}')
        except (TypeError, ValueError, json.JSONDecodeError):
            return None
        return payload if isinstance(payload, dict) else None
    return request.POST


def _npcs_publicos(cena):
    """NPCs para a tela: sem regras internas e com o humor visível na descrição."""
    memorias = cena.get('social', {}).get('npcs', {})
    publicos = []
    for npc in cena.get('npcs', []):
        publico = {k: v for k, v in npc.items() if k not in {'negociacao', 'resistencia', 'combate'}}
        humor = rotulo_humor(memorias.get(npc.get('id'), {}).get('humor', 0))
        if humor != 'neutro':
            publico['descricao'] = f"{npc.get('descricao', '')} Parece {humor}.".strip()
        publicos.append(publico)
    return publicos


def _estado_campanha(campanha, ficha, cena, narracao=None):
    personagem = ficha.para_estado_motor()
    equipamento = personagem.get('equipamentos', [])
    catalogo_equipamentos = registros_por_id('equipamentos')
    favorita = personagem.get('arma_favorita_id')
    arma_padrao = (
        favorita
        if favorita in equipamento
        and catalogo_equipamentos.get(favorita, {}).get('categoria') == 'arma'
        and isinstance(catalogo_equipamentos.get(favorita, {}).get('dano'), int)
        else next((
            item_id for item_id in equipamento
            if catalogo_equipamentos.get(item_id, {}).get('categoria') == 'arma'
            and isinstance(catalogo_equipamentos.get(item_id, {}).get('dano'), int)
        ), '')
    )
    estado = campanha.estado_jogo
    flags = estado.get('flags', {})
    objetivo = cena.get('objetivo')
    concluido = objetivo in cena.get('fatos', [])
    if campanha.cenario_inicial:
        cenario = carregar_cenario(campanha.cenario_inicial)
        acordo = cena.get('social', {}).get('acordo')
        sufixo = (
            f' Pagamento combinado: {acordo} peças.'
            if acordo and _status_missao(estado, cenario) in {'disponivel', 'em_andamento'} else ''
        )
        objetivo_texto = (
            texto_objetivo(cenario, _status_missao(estado, cenario)) + sufixo
            if 'cenas' in cenario else
            'Objetivo da missão concluído.'
            if concluido else cenario['objetivo']['descricao']
        )
    else:
        objetivo_texto = (
            'Desafio concluído. Digite “próxima cena” para seguir.'
            if concluido and objetivo == 'derrotar:rato_01'
            else 'Desafio concluído.' if concluido
            else f'Derrotar {next((
                inimigo["nome"] for inimigo in cena.get("inimigos", [])
                if f"derrotar:{inimigo['id']}" == objetivo
            ), "")}' if objetivo and objetivo.startswith('derrotar:')
            else ''
        )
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
        'objetivo': objetivo_texto or (f'Derrotar {alvo_objetivo}' if alvo_objetivo else ''),
        'ambiente': cena.get('ambiente', 'floresta'),
        'saidas': [
            {'id': s['id'], 'nome': s.get('nome', ''), 'descricao': s.get('descricao', '')}
            for s in cena.get('saidas', [])
        ],
        'personagem': personagem,
        'inimigos': cena.get('inimigos', []),
        'npcs': _npcs_publicos(cena),
        'locais': cena.get('locais', []),
        'objetos': cena.get('objetos', []),
        'ouro': ficha.ouro,
        'divida': ficha.divida,
        'cenario_id': campanha.cenario_inicial,
        'poder_disponivel': campanha.cenario_inicial == 'obsidiana' and not flags.get('poder_aceito'),
        'rolagem_pendente': (estado.get('pendencia') or {}).get('id'),
        'narracao_pendente': bool(estado.get('narracao_pendente')),
        'ultimas_acoes': [entrada['texto'] for entrada in reversed(estado.get('historico', []))],
    }
    resposta['personagem']['equipamento'] = arma_padrao
    return resposta


def _campanha_e_ficha(request, campanha_id, *, bloquear=False):
    campanhas = Campaign.objects.filter(dono=request.user, ativa=True)
    if bloquear:
        campanhas = campanhas.select_for_update()
    campanha = get_object_or_404(campanhas, pk=campanha_id)
    return campanha, campanha.personagens.first()


def home(request):
    campanha_ativa = None
    if request.user.is_authenticated:
        campanha_ativa = next(
            (c for c in Campaign.objects.filter(dono=request.user, ativa=True)
             .prefetch_related('personagens').order_by('-criada_em', '-pk')
             if c.personagens.all()),
            None,
        )
    return render(request, 'app/home.html', {
        'cenarios': listar_cenarios(),
        'campanha_ativa': campanha_ativa,
    })


def _adicionar_npcs_do_banco(campanha, cena):
    if not campanha.cenario_inicial:
        return
    npcs = cena.setdefault('npcs', [])
    # Um NPC agredido vira inimigo e não pode reaparecer como pessoa na cena.
    ids = {npc.get('id') for npc in npcs} | {
        npc_id for npc_id, memoria in cena.get('social', {}).get('npcs', {}).items()
        if memoria.get('hostil')
    }
    for npc in campanha.npcs.filter(ativo=True).order_by('pk'):
        identificador = f'npc_{npc.pk}'
        if identificador in ids:
            continue
        npcs.append({
            'id': identificador,
            'nome': npc.nome,
            'tipo': 'npc',
            'descricao': npc.descricao,
            'local': npc.local,
            'condicoes': list(npc.condicoes or []),
            **({'coracoes': npc.coracoes} if npc.coracoes else {}),
            **({'defesa': npc.defesa} if npc.defesa is not None else {}),
        })
        ids.add(identificador)


def _atualizar_progresso_cenario(campanha, ficha, estado, cena, pedido, resultado):
    if not campanha.cenario_inicial:
        return

    cenario = carregar_cenario(campanha.cenario_inicial)
    flags = estado.setdefault('flags', {})
    fatos = cena.setdefault('fatos', [])
    if campanha.cenario_inicial == 'vesper' and 'derrotar:animal_praga_vesper' in fatos:
        flags['conclave_respeito'] = True

    if resultado.status == 'executado' and resultado.sucesso is True:
        alvo_id = pedido.parametros.alvo_id
        if pedido.tipo == 'mover':
            local = next((item for item in cena.get('locais', []) if item.get('id') == alvo_id), None)
            if local and not cena_usa_saidas(cena):
                cena['local_atual'] = local['nome']
                campanha.local_atual = local['nome']

        objetivo = cenario['objetivo']
        gatilho = objetivo['conclusao']
        pre_requisitos_ok = all(requisito in fatos for requisito in objetivo.get('pre_requisitos', []))
        if (
            gatilho['tipo'] != 'chegar'
            and not flags.get('objetivo_concluido')
            and pedido.tipo == gatilho['tipo']
            and alvo_id == gatilho['alvo_id']
            and pre_requisitos_ok
        ):
            _anexar_pagamento(resultado, _pagar_recompensa(cenario, ficha, flags, cena))

    if resultado.status == 'executado':
        resultado.fatos_mundo += aplicar_consequencias(
            cena, cenario, estado.setdefault('missoes', {}), flags,
        )
        segredo = revelar_segredo(cena, cenario, pedido.parametros.alvo_id)
        if segredo:
            resultado.fatos_mundo.append(segredo)

    resultado.estado_atualizado['cena'] = cena
    resultado.resumo_cenario = resumo_para_narrador(campanha.cenario_inicial, flags)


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
        'vagas': [n < len(campanhas_usuario) for n in range(Campaign.LIMITE_POR_USUARIO)],
    })


@login_required
@require_http_methods(['GET', 'POST'])
def ficha_personagem(request, pk):
    campanha, ficha = _campanha_e_ficha(request, pk)
    if ficha is None:
        return redirect('campanhas')

    form = NomePersonagemForm(
        request.POST if request.method == 'POST' else None,
        initial={'nome': ficha.nome},
    )
    if request.method == 'POST' and form.is_valid():
        ficha.nome = form.cleaned_data['nome']
        ficha.save(update_fields=('nome',))
        messages.success(request, 'Nome do personagem atualizado.')
        return redirect('ficha_personagem', pk=campanha.pk)

    catalogos = {
        nome: registros_por_id(nome)
        for nome in ('pelagens', 'oficios', 'defeitos', 'atributos', 'equipamentos', 'tecnicas')
    }
    dados_ficha = {
        'nome': ficha.nome,
        'nivel': ficha.nivel,
        'pelagem': catalogos['pelagens'][ficha.pelagem_id]['nome'],
        'oficio': catalogos['oficios'][ficha.oficio_id]['nome'],
        'defeito': catalogos['defeitos'][ficha.defeito_id]['nome'],
        'atributos': [
            {'nome': catalogos['atributos'][atributo_id]['nome'], 'valor': valor}
            for atributo_id, valor in ficha.atributos.items()
        ],
        'defesa': ficha.defesa,
        'coracoes': ficha.coracoes,
        'infeccao': ficha.infeccao,
        'ouro': ficha.ouro,
        'divida': ficha.divida,
        'equipamentos': [
            catalogos['equipamentos'][equipamento_id]['nome']
            for equipamento_id in ficha.equipamentos
        ],
        'inventario': [
            {'nome': catalogos['equipamentos'][item_id]['nome'], 'quantidade': quantidade}
            for item_id, quantidade in ficha.inventario.items()
            if quantidade > 0
        ],
        'condicoes': [
            condicao.replace('_', ' ').capitalize()
            for condicao in ficha.condicoes
        ],
        'tecnicas': [
            {
                'nome': catalogos['tecnicas'][tecnica_id]['nome'],
                'descricao': catalogos['tecnicas'][tecnica_id]['descricao'],
            }
            for tecnica_id in ficha.tecnicas_disponiveis
        ],
    }
    return render(request, 'app/ficha_personagem.html', {
        'campanha': campanha,
        'form': form,
        'ficha': dados_ficha,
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
                        arma_favorita_id=form.cleaned_data.get('arma_favorita_id', ''),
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
    from .pipeline.parser_ia import normalizar_cena_por_objetivo

    personagem = ficha.para_estado_motor()
    cena_salva = campanha.estado_jogo.get('cena')
    cena = normalizar_cena_por_objetivo(
        cena_salva or criar_cena_campanha(personagem, campanha.cenario_inicial),
        campanha.cenario_inicial,
    )
    _adicionar_npcs_do_banco(campanha, cena)
    if cena_salva is not None and cena != cena_salva:
        estado = dict(campanha.estado_jogo)
        estado['cena'] = cena
        campanha.estado_jogo = estado
        campanha.save(update_fields=('estado_jogo', 'local_atual'))
    estado_inicial = _estado_campanha(campanha, ficha, cena)
    return render(request, 'app/jogo_campanha.html', {
        'campanha': campanha,
        'ficha': ficha,
        'cena': cena,
        'estado_inicial': estado_inicial,
        'contexto_iniciado': bool(campanha.abertura),
        'cenarios': listar_cenarios(),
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
    cenario_id = payload.get('cenario_id', '')
    if not isinstance(cenario_id, str):
        return JsonResponse({'erro': 'Informe um cenário válido.'}, status=400)
    cenario = None
    if cenario_id:
        try:
            cenario = carregar_cenario(cenario_id)
        except ValueError as erro:
            return JsonResponse({'erro': str(erro)}, status=400)
    else:
        valido, erro_entrada = validar_entrada_abertura(tema, 'x')
        if not valido:
            return JsonResponse({'erro': erro_entrada}, status=400)
        tema = tema.strip()

    campanha, ficha = _campanha_e_ficha(request, campanha_id, bloquear=True)
    if ficha is None:
        return JsonResponse({'erro': 'A campanha precisa ter uma ficha antes de começar.'}, status=400)
    if not cenario:
        valido, erro_entrada = validar_entrada_abertura(tema, ficha.nome)
        if not valido:
            return JsonResponse({'erro': erro_entrada}, status=400)

    if campanha.abertura and campanha.estado_jogo:
        cena = campanha.estado_jogo.get('cena') or criar_cena_campanha(
            ficha.para_estado_motor(), campanha.cenario_inicial,
        )
        _adicionar_npcs_do_banco(campanha, cena)
        return JsonResponse(_estado_campanha(campanha, ficha, cena))

    if cenario:
        campanha.cenario_inicial = cenario_id
        campanha.local_atual = cenario['local_atual']
        cena = criar_cena_campanha(ficha.para_estado_motor(), cenario_id)
        _adicionar_npcs_do_banco(campanha, cena)
        saldo = cenario['saldo_inicial']
        ficha.ouro = saldo['ouro']
        ficha.divida = saldo['divida']
        ficha.save(update_fields=('ouro', 'divida'))
        campanha.tema_inicial = ''
        campanha.abertura = cenario['abertura'].replace('{personagem}', ficha.nome)
        campanha.estado_jogo = {
            'cena': cena,
            'flags': {
                'objetivo_concluido': False,
                'recompensa_paga': False,
                'poder_aceito': False,
                'conclave_respeito': False,
            },
            'missoes': {cenario['objetivo']['id']: cenario['objetivo'].get('status_inicial', 'disponivel')},
        }
        campanha.save(update_fields=(
            'cenario_inicial', 'local_atual', 'tema_inicial', 'abertura', 'estado_jogo',
        ))
        return JsonResponse(_estado_campanha(campanha, ficha, cena, campanha.abertura))

    cena = campanha.estado_jogo.get('cena') or criar_cena_campanha(
        ficha.para_estado_motor(), campanha.cenario_inicial,
    )
    _adicionar_npcs_do_banco(campanha, cena)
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
    from .pipeline.parser_ia import criar_proxima_cena, interpretar_acao, normalizar_cena_por_objetivo
    from .pipeline.schemas import PedidoMotor, ResultadoMotor
    from .pipeline.servico_gemini import contexto_recente, preparar_narracao

    payload = _json_payload(request)
    if payload is None:
        return JsonResponse({'erro': 'JSON inválido.'}, status=400)
    try:
        campanha_id = int(payload.get('campanha_id'))
    except (TypeError, ValueError):
        return JsonResponse({'erro': 'Informe uma campanha válida.'}, status=400)
    if 'escolha_cenario' in payload:
        if set(payload) != {'campanha_id', 'escolha_cenario'} or payload['escolha_cenario'] != 'aceitar_poder':
            return JsonResponse({'erro': 'Escolha de cenário inválida.'}, status=400)
        campanha, ficha = _campanha_e_ficha(request, campanha_id, bloquear=True)
        if ficha is None or campanha.cenario_inicial != 'obsidiana' or not campanha.abertura:
            return JsonResponse({'erro': 'Esta escolha não está disponível nesta campanha.'}, status=409)
        estado = campanha.estado_jogo
        if estado.get('pendencia'):
            return JsonResponse({'erro': 'Conclua a rolagem pendente antes de escolher.'}, status=409)
        flags = estado.setdefault('flags', {})
        if flags.get('poder_aceito'):
            return JsonResponse({'erro': 'O poder já foi aceito.'}, status=409)
        atual = ficha.infeccao['atual']
        maximo = ficha.infeccao['maximo']
        if atual >= maximo:
            return JsonResponse({'erro': 'A infecção já está no limite; não é possível aceitar o poder.'}, status=409)
        ficha.infeccao = {'atual': atual + 1, 'maximo': maximo}
        ficha.save(update_fields=('infeccao',))
        flags['poder_aceito'] = True
        cena = estado.get('cena') or criar_cena_campanha(ficha.para_estado_motor(), campanha.cenario_inicial)
        _adicionar_npcs_do_banco(campanha, cena)
        resultado_poder = ResultadoMotor(
            status='executado',
            sucesso=True,
            acao_executada='aceitar_poder',
            efeitos=['Você aceita o poder da figura de luz e sente a Praga avançar em você.'],
            fatos_para_narracao=['Você aceita o poder da figura de luz.'],
            estado_atualizado={
                'personagem': ficha.para_estado_motor(),
                'cena': cena,
            },
            resumo_cenario=resumo_para_narrador(campanha.cenario_inicial, flags),
        )
        narracao = narrar_resultado(resultado_poder)
        estado['cena'] = cena
        estado['ultima_narracao'] = narracao
        estado['historico'] = (estado.get('historico', []) + [{
            'turno': cena.get('turno', 0),
            'texto': 'Aceitei o poder da figura de luz.',
            'acao': 'aceitar_poder',
            'alvo': '',
            'status': 'executado',
            'sucesso': True,
            'narracao': narracao[:800],
        }])[-LIMITE_HISTORICO_CAMPANHA:]
        campanha.estado_jogo = estado
        campanha.save(update_fields=('estado_jogo', 'local_atual'))
        return JsonResponse(_estado_campanha(campanha, ficha, cena, narracao))

    if 'narrar' in payload:
        # 2ª etapa da rolagem: o dado já recebeu o número; aqui o narrador recebe o resultado completo de uma vez.
        if set(payload) != {'campanha_id', 'narrar'} or payload['narrar'] is not True:
            return JsonResponse({'erro': 'Pedido de narração inválido.'}, status=400)
        campanha, ficha = _campanha_e_ficha(request, campanha_id, bloquear=True)
        estado = campanha.estado_jogo
        pendente = estado.get('narracao_pendente')
        if ficha is None or not pendente:
            return JsonResponse({'erro': 'Não há narração pendente.'}, status=409)
        narracao = narrar_resultado(ResultadoMotor.model_validate(pendente['resultado']))
        if pendente.get('historico') and estado.get('historico'):
            estado['historico'][-1]['narracao'] = narracao[:800]
        estado['ultima_narracao'] = narracao
        estado.pop('narracao_pendente')
        campanha.save(update_fields=('estado_jogo',))
        return JsonResponse(_estado_campanha(campanha, ficha, estado['cena'], narracao))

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
    if estado.get('narracao_pendente'):
        return JsonResponse({'erro': 'O narrador ainda está terminando o turno anterior.'}, status=409)
    if not rolar and pendencia:
        return JsonResponse({
            'erro': 'Role o dado para concluir a ação anterior.',
            'rolagem_pendente': pendencia['id'],
        }, status=409)

    personagem = ficha.para_estado_motor()
    cena_salva = estado.get('cena')
    cena = normalizar_cena_por_objetivo(
        cena_salva or criar_cena_campanha(personagem, campanha.cenario_inicial),
        campanha.cenario_inicial,
    )
    migrou = campanha.cenario_inicial and migrar_cena_para_saidas(cena, campanha.cenario_inicial)
    if cena_usa_saidas(cena):
        # Campanhas salvas recebem as novidades do cenário sem perder o próprio estado.
        cena = deepcopy(cena)
        aplicar_cena_do_cenario(
            cena, carregar_cenario(campanha.cenario_inicial), cena['cena_id'], estado.get('flags', {}),
        )
    _adicionar_npcs_do_banco(campanha, cena)
    if migrou or (cena_salva is not None and cena != cena_salva):
        estado['cena'] = cena
        campanha.save(update_fields=('estado_jogo',))
    cenario = carregar_cenario(campanha.cenario_inicial) if cena_usa_saidas(cena) else None
    prog = None
    try:
        if rolar:
            texto = pendencia['texto']
            pedido = PedidoMotor.model_validate(pendencia['pedido'])
        else:
            intent = interpretar_acao(
                texto, personagem, cena, contexto_recente=contexto_recente(estado),
            )
            pedido = montar_pedido_motor(intent, uuid.uuid4().hex)
        if pedido.abordagem == 'pechinchar':
            # Primeiro a resposta do NPC; a partida fica para quando houver acordo.
            pedido.destino_cena_id = None
        destino = pedido.destino_cena_id
        if cenario and destino is None and pedido.tipo == 'mover':
            # O Parser pode ter devolvido a saída como alvo; só vale se for uma saída real.
            candidato = pedido.parametros.alvo_id
            destino = candidato if candidato in {s['id'] for s in cena['saidas']} else None
        if cenario and not rolar and destino is not None and pedido.tipo in TIPOS_DE_DESLOCAMENTO:
            # Turno de deslocamento: não há rolagem; a progressão decide tudo.
            cena = deepcopy(cena)
            prog, pagamento = _aplicar_progressao(
                campanha, ficha, estado, cena, cenario,
                sinais=pedido.sinais_detectados, destino=destino,
            )
            resultado = _resultado_de_progressao(prog, personagem, cena)
            _anexar_progressao(resultado, prog, pagamento)
        else:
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
        return JsonResponse({
            'rolagens': [],
            'reacoes_inimigos': [],
            **_estado_campanha(campanha, ficha, cena),
        })

    historico = estado.get('historico', [])
    resultado.abertura = campanha.abertura
    if resultado.status == 'executado':
        resultado.alvo_narrativo = resultado.alvo_narrativo or next((
            entidade['nome']
            for grupo in ('inimigos', 'npcs', 'locais', 'objetos')
            for entidade in cena.get(grupo, [])
            if entidade.get('id') == pedido.parametros.alvo_id and entidade.get('nome')
        ), '')
    cena_atualizada = resultado.estado_atualizado.get('cena', cena)
    # Um aceite condicionado ("por 1000 eu vou") não vale se o preço foi recusado.
    acordo_recusado = pedido.abordagem == 'pechinchar' and not resultado.sucesso
    if (
        cenario and prog is None and resultado.status == 'executado'
        and pedido.sinais_detectados and not acordo_recusado
    ):
        prog, pagamento = _aplicar_progressao(
            campanha, ficha, estado, cena_atualizada, cenario,
            sinais=pedido.sinais_detectados, destino=None,
        )
        _anexar_progressao(resultado, prog, pagamento)
    personagem_atualizado = resultado.estado_atualizado.get('personagem', personagem)
    _atualizar_progresso_cenario(
        campanha, ficha, estado, cena_atualizada, pedido, resultado,
    )
    _adicionar_npcs_do_banco(campanha, cena_atualizada)
    preparar_narracao(
        resultado, texto=texto, historico=historico, cena=cena_atualizada,
        cenario=carregar_cenario(campanha.cenario_inicial) if campanha.cenario_inicial else None,
        missoes=estado.get('missoes'), ouro=ficha.ouro, divida=ficha.divida,
    )
    if (
        not campanha.cenario_inicial
        and resultado.sucesso
        and resultado.acao_executada == 'encerrar_cena'
        and cena_atualizada.get('encerrada')
    ):
        proxima = criar_proxima_cena(cena_atualizada, personagem_atualizado)
        if proxima is not None:
            cena_atualizada = proxima
            narracao = 'Você deixa a clareira para trás e chega à margem do rio. Uma cobra-d’água se ergue junto às pedras. O que você faz?'
        else:
            narracao = 'Você concluiu o último desafio disponível nesta campanha.'
    elif rolar:
        # O número do dado sai já; a narração é pedida em seguida, com o resultado completo (ver 'narrar').
        narracao = ''
        estado['narracao_pendente'] = {
            'resultado': resultado.model_dump(mode='json'),
            'historico': resultado.status == 'executado',
        }
    else:
        narracao = narrar_resultado(resultado)
    if personagem_atualizado != ficha.para_estado_motor():
        ficha.atualizar_do_estado_motor(personagem_atualizado)
        ficha.save()
    estado['cena'] = cena_atualizada
    estado['ultima_narracao'] = narracao
    estado.pop('pendencia', None)
    if resultado.status == 'aguardando_esclarecimento':
        estado['pergunta_aberta'] = {'jogador': resultado.texto_jogador, 'pergunta': resultado.efeitos[0]}
    else:
        estado.pop('pergunta_aberta', None)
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
    campanha.save(update_fields=('estado_jogo', 'local_atual'))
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
        'reacoes_inimigos': [
            reacao.model_dump(mode='json') for reacao in resultado.reacoes_inimigos
        ],
        'tipo_acao': pedido.tipo,
        'alvo_narrativo': resultado.alvo_narrativo,
        'sucesso': resultado.sucesso,
        **_estado_campanha(campanha, ficha, cena_atualizada, narracao),
    })


@login_required
@require_POST
def turno_demo(request):
    from .main import personagem_simulado
    from .motor.regras_engine import MotorRegras
    from .pipeline.motor_bridge import despachar_para_motor, montar_pedido_motor
    from .pipeline.narrador_ia import narrar_resultado, texto_para_narrador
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
    resultado.texto_jogador = texto_para_narrador(texto)
    narracao = narrar_resultado(resultado)
    rolagens = [
        rolagem['dado_escolhido']
        for rolagem in resultado.rolagens
        if rolagem.get('executada') and rolagem.get('dado_escolhido') is not None
    ]
    resposta = {
        'rolagens': rolagens,
        'narracao': narracao,
        'reacoes_inimigos': [
            reacao.model_dump(mode='json') for reacao in resultado.reacoes_inimigos
        ],
    }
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
