/*
 * Tela de interação do RPG (carregar com <script type="module">).
 *
 * PONTE COM O SERVIDOR
 * O endpoint de turno vem de data-url-acao no <body> e o id da campanha de data-campanha-id.
 * Envia a ação ou confirma o teste indicado pelo servidor usando "rolagem_id".
 * Espera (tudo opcional):
 *   { "narracao": "", "ultimas_acoes": [], "local_atual": "", "ambiente": "floresta|pantano|caverna|ruinas",
 *     "personagem": { "nome": "", "coracoes": {"atual": 6, "maximo": 6}, "infeccao": {"atual": 0, "maximo": 5},
 *                     "equipamento": "", "condicao": "", "tecnica": "", "pelagem_id": "", "oficio_id": "",
 *                     "defeito_id": "", "atributos": {"garra": 3, "manha": 1, "pulo": 3, "acaso": 1},
 *                     "inventario": {"pedra": 3} },
 *     "inimigos": [ { "nome": "", "estado": "", "coracoes": {"atual": 4, "maximo": 4} } ] }
 * O token CSRF é lido do cookie "csrftoken".
 *
 * JANELA "PRIMEIRO CONTEXTO" (abre ao carregar, a menos que o body tenha data-contexto-iniciado="true")
 *   Botão Começar -> POST em data-url-iniciar: { "campanha_id": 1, "tema_inicial": "texto" }
 *                    (o tema pode ser vazio) e a resposta tem o mesmo formato acima.
 *   Botão de IA   -> usa a mesma rota de início para gerar e salvar a abertura uma única vez.
 */
let THREE;
let RoomEnvironment;
const { urlAcao, urlIniciar, campanhaId } = document.body.dataset;
const $ = (id) => document.getElementById(id);

const el = {
    form: $('formAcao'), input: $('inputAcao'), aviso: $('aviso'), btnEnviar: $('btnEnviar'),
    dado: $('dado'), dadoFallback: $('dadoFallback'), resultadoDado: $('resultadoDado'), feedback: $('feedbackEnvio'),
    modalRolagem: $('modalRolagem'), instrucaoRolar: $('instrucaoRolar'), avisoRolagem: $('avisoRolagem'),
    particulasCena: $('particulasCena'), explosaoCritica: $('explosaoCritica'),
    narracao: $('narracao'), local: $('localAtual'), nomePersonagem: $('personagemNome'),
    objetivo: $('objetivoAtual'),
    historico: $('listaUltimasAcoes'), historicoVazio: $('historicoAcoesVazio'),
    barraCoracoes: $('barraCoracoes'), valorCoracoes: $('valorCoracoes'),
    barraInfeccao: $('barraInfeccao'), valorInfeccao: $('valorInfeccao'),
    equipamento: $('equipamento'), condicao: $('condicao'), tecnica: $('tecnica'),
    pelagem: $('pelagem'), oficio: $('oficio'), defeito: $('defeito'),
    inventario: $('listaInventario'), inimigos: $('listaInimigos'), npcs: $('listaNpcs'),
<<<<<<< Updated upstream
    ouro: $('valorOuro'), divida: $('valorDivida'), blocoDivida: $('blocoDivida'),
    palco: $('palcoDado'), palcoCasa: $('palcoCasa'), casaDado: $('casaDado'), avisoPalco: $('avisoPalco'), btnFecharPalco: $('btnFecharPalco'), btnAceitarPoder: $('btnAceitarPoder'),
=======
    ouro: $('valorOuro'), divida: $('valorDivida'), linhaDivida: $('linhaDivida'), btnAceitarPoder: $('btnAceitarPoder'),
>>>>>>> Stashed changes
    atributos: { garra: $('atributoGarra'), manha: $('atributoManha'), pulo: $('atributoPulo'), acaso: $('atributoAcaso') },
};

/* ==========================================================================
   SERVIDOR
   ========================================================================== */

function lerCookie(nome) {
    const par = document.cookie.split('; ').find((c) => c.startsWith(nome + '='));
    return par ? decodeURIComponent(par.split('=')[1]) : '';
}

async function postarJson(url, payload, mensagemSemUrl) {
    if (!url) throw new Error(mensagemSemUrl);
    const resposta = await fetch(url, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': lerCookie('csrftoken') },
        body: JSON.stringify(payload),
    });
    const dados = await resposta.json().catch(() => null);
    if (!resposta.ok || !dados) {
        const erro = new Error(dados?.erro || 'Não foi possível receber a resposta. Verifique sua sessão.');
        erro.dados = dados;
        throw erro;
    }
    return dados;
}

function enviarParaServidor(payload) {
    return postarJson(urlAcao, payload, 'O servidor ainda não está conectado (data-url-acao vazio).');
}

function iniciarNoServidor(payload) {
    return postarJson(urlIniciar, payload, 'O servidor ainda não está conectado (data-url-iniciar vazio).');
}

/* ==========================================================================
   TELA
   ========================================================================== */

const NOMES = {
    cheiro_de_pantano: 'Cheiro de Pântano',
    machado_de_pedra: 'Machado de pedra',
    banana_curativa: 'Banana curativa',
    banana_mistica: 'Banana Mística',
    estilingue_reforcado: 'Estilingue reforçado',
    cobra_dagua: 'Cobra-d’água',
};

function textoHumano(valor) {
    if (typeof valor !== 'string') return String(valor ?? '');
    return NOMES[valor] || valor.replaceAll('_', ' ').replace(/\b\p{L}/gu, (l) => l.toLocaleUpperCase('pt-BR'));
}

function definirMedidor(barra, texto, valor, maximoPadrao) {
    if (valor === undefined || valor === null) return;
    const objeto = typeof valor === 'object';
    const maximo = Math.max(1, (objeto && Number(valor.maximo)) || maximoPadrao);
    const atual = Math.max(0, Math.min(maximo, Number(objeto ? valor.atual : valor) || 0));
    const anterior = Number(barra.getAttribute('aria-valuenow'));
    barra.setAttribute('aria-valuemax', maximo);
    barra.setAttribute('aria-valuenow', atual);
    barra.querySelectorAll('.segmento').forEach((s, i) => {
        s.hidden = i >= maximo;
        s.classList.toggle('ativo', i < atual);
    });
    texto.textContent = `${atual}/${maximo}`;
    if (Number.isFinite(anterior) && anterior !== atual) {
        barra.classList.remove('mudando');
        requestAnimationFrame(() => barra.classList.add('mudando'));
        window.clearTimeout(barra.pulsoTimer);
        barra.pulsoTimer = window.setTimeout(() => barra.classList.remove('mudando'), 900);
    }
}

function linha(classe, ...filhos) {
    const div = document.createElement('div');
    div.className = classe;
    div.append(...filhos);
    return div;
}

function span(texto, classe = '') {
    const s = document.createElement('span');
    s.className = classe;
    s.textContent = texto;
    return s;
}

function mostrarInventario(itens) {
    if (!itens || typeof itens !== 'object') return;
    const entradas = Object.entries(itens).filter(([, qtd]) => Number(qtd) > 0);
    if (!entradas.length) {
        el.inventario.innerHTML = '<p class="inventario-vazio">Mochila vazia</p>';
        return;
    }
    el.inventario.replaceChildren(...entradas.map(([id, qtd]) => linha('item-inventario', span(textoHumano(id)), span(`× ${qtd}`))));
}

function mostrarInimigos(lista) {
    if (!lista.length) {
        const vazio = document.createElement('p');
        vazio.textContent = 'Nenhuma ameaça próxima.';
        el.inimigos.replaceChildren(vazio);
        return;
    }
    el.inimigos.replaceChildren(...lista.map((i, indice) => {
        const c = i.coracoes;
        const estado = c && typeof c === 'object' ? `${c.atual}/${c.maximo} corações` : (i.estado || '');
        const vidaAtual = Number(c && typeof c === 'object' ? c.atual : c);
        const critico = i.critico === true || (Number.isFinite(vidaAtual) && vidaAtual <= 1);
        return linha(`inimigo${indice === 0 ? ' alvo-atual' : ''}${critico ? ' ameaca-critica' : ''}`, span(textoHumano(i.nome), 'inimigo-nome'), span(estado, 'inimigo-estado'));
    }));
}

function mostrarNpcs(lista) {
    if (!Array.isArray(lista) || !el.npcs) return;
    if (!lista.length) {
        const vazio = document.createElement('p');
        vazio.textContent = 'Ninguém mais está na cena.';
        el.npcs.replaceChildren(vazio);
        return;
    }
    el.npcs.replaceChildren(...lista.map((npc) => linha(
        'inimigo',
        span(npc.nome, 'inimigo-nome'),
        span(npc.descricao || npc.local || '', 'inimigo-estado'),
    )));
}

function atualizarComTransicao(elemento, texto) {
    elemento.classList.remove('atualizado');
    elemento.textContent = texto;
    requestAnimationFrame(() => elemento.classList.add('atualizado'));
}

function mostrarPersonagem(p) {
    if (p.nome !== undefined) el.nomePersonagem.textContent = p.nome;
    definirMedidor(el.barraCoracoes, el.valorCoracoes, p.coracoes, 6);
    definirMedidor(el.barraInfeccao, el.valorInfeccao, p.infeccao, 5);

    const equipamento = p.equipamento ?? p.equipamentos;
    if (equipamento !== undefined) {
        const lista = Array.isArray(equipamento) ? equipamento : [equipamento];
        el.equipamento.textContent = lista.map(textoHumano).join(', ') || 'Nenhum';
    }
    if (p.condicao !== undefined) el.condicao.textContent = textoHumano(p.condicao);
    if (p.tecnica !== undefined) el.tecnica.textContent = textoHumano(p.tecnica);

    const pelagem = p.pelagem ?? p.pelagem_id;
    if (pelagem !== undefined) el.pelagem.textContent = `Pelagem ${textoHumano(pelagem)}`;
    const oficio = p.oficio ?? p.oficio_id;
    if (oficio !== undefined) el.oficio.textContent = textoHumano(oficio);
    const defeito = p.defeito ?? p.defeito_id;
    if (defeito !== undefined) el.defeito.textContent = textoHumano(defeito);

    if (p.inventario !== undefined) mostrarInventario(p.inventario);
    if (p.atributos) {
        Object.entries(el.atributos).forEach(([nome, elemento]) => {
            const v = p.atributos[nome];
            if (v !== undefined) elemento.textContent = `${Number(v) > 0 ? '+' : ''}${v}`;
        });
    }
}

function mostrarUltimasAcoes(acoes) {
    const itens = acoes.map((texto) => {
        const item = document.createElement('li');
        item.textContent = texto;
        return item;
    });
    el.historico.replaceChildren(...itens);
    el.historico.hidden = itens.length === 0;
    el.historicoVazio.hidden = itens.length > 0;
}

function mostrarResposta(dados, { adiarNarracao = false, manterRolagem = false } = {}) {
    if (dados.narracao !== undefined && !adiarNarracao) atualizarComTransicao(el.narracao, dados.narracao);
    if (dados.local_atual !== undefined) atualizarComTransicao(el.local, dados.local_atual);
    if (dados.objetivo !== undefined) el.objetivo.textContent = dados.objetivo;
    if (dados.personagem) mostrarPersonagem(dados.personagem);
    if (Array.isArray(dados.inimigos)) mostrarInimigos(dados.inimigos);
    if (Array.isArray(dados.npcs)) mostrarNpcs(dados.npcs);
    if (dados.ouro !== undefined) el.ouro.textContent = String(dados.ouro);
    if (dados.divida !== undefined) {
        el.divida.textContent = String(dados.divida);
<<<<<<< Updated upstream
        el.blocoDivida.hidden = !Number(dados.divida);
=======
        el.linhaDivida.hidden = Number(dados.divida) <= 0;
>>>>>>> Stashed changes
    }
    if (dados.poder_disponivel !== undefined) el.btnAceitarPoder.hidden = !dados.poder_disponivel;
    if (Array.isArray(dados.ultimas_acoes)) mostrarUltimasAcoes(dados.ultimas_acoes);
    const ambiente = dados.ambiente ?? dados.tipo_ambiente ?? dados.environment;
    if (ambiente !== undefined) configurarAtmosfera(ambiente);
    if (manterRolagem) {
        rolagemPendente = dados.rolagem_pendente || null;
        atualizarBotoes();
    } else definirRolagemPendente(dados.rolagem_pendente);
}

/* Atmosfera: partículas genéricas com cor e movimento recebidos do estado da cena. */
const PERFIS_AMBIENTE = {
    floresta: { cor: '244, 216, 121', vx: -.08, vy: -.16, velocidade: .7 },
    pantano: { cor: '164, 199, 137', vx: .1, vy: -.08, velocidade: .55 },
    caverna: { cor: '175, 194, 221', vx: .04, vy: -.12, velocidade: .38 },
    ruinas: { cor: '220, 177, 126', vx: -.12, vy: -.1, velocidade: .62 },
};
const contextoParticulas = el.particulasCena?.getContext('2d');
let perfilParticulas = PERFIS_AMBIENTE.floresta;
let particulas = [];
let quadroParticulas = 0;

function nomeAmbiente(valor) {
    const cru = typeof valor === 'object' && valor ? (valor.ambiente ?? valor.tipo ?? valor.nome ?? valor.id) : valor;
    return String(cru || 'floresta').toLocaleLowerCase('pt-BR').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replaceAll(' ', '_');
}

function configurarAtmosfera(valor) {
    const ambiente = nomeAmbiente(valor);
    perfilParticulas = PERFIS_AMBIENTE[ambiente] || { cor: '232, 223, 198', vx: -.04, vy: -.12, velocidade: .45 };
    document.body.dataset.ambiente = ambiente;
    el.particulasCena?.parentElement.style.setProperty('--cor-atmosfera', `rgba(${perfilParticulas.cor}, .11)`);
    if (el.particulasCena) el.particulasCena.dataset.ambiente = ambiente;
    redimensionarParticulas();
    desenharParticulas();
    animarParticulas();
}

function redimensionarParticulas() {
    const canvas = el.particulasCena;
    if (!canvas || !contextoParticulas) return;
    const largura = canvas.clientWidth;
    const altura = canvas.clientHeight;
    if (!largura || !altura) return;
    const escala = Math.min(window.devicePixelRatio || 1, 1.5);
    canvas.width = Math.round(largura * escala);
    canvas.height = Math.round(altura * escala);
    contextoParticulas.setTransform(escala, 0, 0, escala, 0, 0);
    const total = Math.max(18, Math.min(42, Math.round(largura * altura / 6500)));
    particulas = Array.from({ length: total }, () => ({
        x: Math.random() * largura, y: Math.random() * altura,
        r: .7 + Math.random() * 1.8, fase: Math.random() * Math.PI * 2,
        vx: (Math.random() - .5) * .12 + perfilParticulas.vx,
        vy: (Math.random() - .5) * .12 + perfilParticulas.vy,
    }));
}

function desenharParticulas() {
    if (!contextoParticulas || !el.particulasCena) return;
    const canvas = el.particulasCena;
    const largura = canvas.clientWidth, altura = canvas.clientHeight;
    contextoParticulas.clearRect(0, 0, largura, altura);
    particulas.forEach((p) => {
        p.fase += .025 * perfilParticulas.velocidade;
        p.x += p.vx * perfilParticulas.velocidade;
        p.y += p.vy * perfilParticulas.velocidade;
        if (p.x < -4) p.x = largura + 4;
        if (p.x > largura + 4) p.x = -4;
        if (p.y < -4) p.y = altura + 4;
        if (p.y > altura + 4) p.y = -4;
        const brilho = .16 + (Math.sin(p.fase) + 1) * .19;
        contextoParticulas.beginPath();
        contextoParticulas.fillStyle = `rgba(${perfilParticulas.cor}, ${brilho})`;
        contextoParticulas.shadowColor = `rgba(${perfilParticulas.cor}, .45)`;
        contextoParticulas.shadowBlur = p.r * 3;
        contextoParticulas.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        contextoParticulas.fill();
    });
}

function animarParticulas() {
    if (quadroParticulas || document.hidden || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const quadro = () => {
        quadroParticulas = 0;
        desenharParticulas();
        if (!document.hidden && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
            quadroParticulas = window.requestAnimationFrame(quadro);
        }
    };
    quadroParticulas = window.requestAnimationFrame(quadro);
}

/* ==========================================================================
   DADO D20 (exibição das rolagens do motor)
   ========================================================================== */

const TEXTO_DADO = 'Aguardando uma rolagem';
let dado3d = null;          // preenchido por criarDado3D(); null = usa o dado simples
let rolagemPendente = null;
let enviando = false;

async function escreverNarracao(texto) {
    if (typeof texto !== 'string') return;
    el.narracao.setAttribute('aria-live', 'off');
    el.narracao.classList.add('digitando');
    el.narracao.textContent = '';
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        el.narracao.textContent = texto;
    } else {
        const intervalo = Math.min(16, 2800 / Math.max(texto.length, 1));
        for (const caractere of texto) {
            el.narracao.textContent += caractere;
            await new Promise((resolver) => window.setTimeout(resolver, intervalo));
        }
    }
    el.narracao.classList.remove('digitando');
    el.narracao.setAttribute('aria-live', 'polite');
}

function limparCritico() {
    el.dado.classList.remove('critico');
    el.form.closest('.acao')?.classList.remove('critico');
    el.resultadoDado.classList.remove('critico');
    el.explosaoCritica.replaceChildren();
}

function mostrarCritico() {
    el.dado.classList.add('critico');
    el.form.closest('.acao')?.classList.add('critico');
    el.resultadoDado.classList.add('critico');
    el.explosaoCritica.replaceChildren(...Array.from({ length: 22 }, (_, indice) => {
        const particula = document.createElement('i');
        const angulo = (Math.PI * 2 * indice) / 22 + Math.random() * .16;
        const distancia = 34 + Math.random() * 45;
        particula.style.setProperty('--dx', `${Math.cos(angulo) * distancia}px`);
        particula.style.setProperty('--dy', `${Math.sin(angulo) * distancia}px`);
        return particula;
    }));
    window.setTimeout(limparCritico, 1050);
}

function definirRolagemPendente(id) {
    rolagemPendente = id || null;
    el.avisoRolagem.textContent = '';
    if (rolagemPendente) {
        el.instrucaoRolar.textContent = 'Clique para rolar';
        el.resultadoDado.textContent = TEXTO_DADO;
        document.body.classList.add('com-rolagem');
        if (!el.modalRolagem.open) {
            if (typeof el.modalRolagem.showModal === 'function') el.modalRolagem.showModal();
            else el.modalRolagem.setAttribute('open', '');
        }
    } else {
        document.body.classList.remove('com-rolagem');
        if (el.modalRolagem.open && typeof el.modalRolagem.close === 'function') el.modalRolagem.close();
        else el.modalRolagem.removeAttribute('open');
    }
    atualizarBotoes();
    if (rolagemPendente) abrirPalco();
}

/* O dado ao lado do input é movido (o mesmo elemento) para o centro da tela. */
function abrirPalco() {
    if (el.palco.open) return;
    el.avisoPalco.textContent = '';
    el.btnFecharPalco.hidden = true;
    el.palcoCasa.append(el.dado, el.resultadoDado);
    el.casaDado.classList.add('vazia');
    el.palco.showModal();
    el.dado.focus();
}

function fecharPalco() {
    if (el.palco.open) el.palco.close();
    devolverDado();
}

function devolverDado() {
    el.casaDado.append(el.dado, el.resultadoDado);
    el.casaDado.classList.remove('vazia');
}

el.modalRolagem.addEventListener('cancel', (evento) => {
    if (rolagemPendente) evento.preventDefault();
});

function atualizarBotoes() {
    el.dado.disabled = enviando || !rolagemPendente;
    if (el.palco.open && !el.dado.disabled) el.dado.focus();
    el.btnEnviar.disabled = enviando || Boolean(rolagemPendente);
    el.input.readOnly = enviando || Boolean(rolagemPendente);
    el.btnAceitarPoder.disabled = enviando || Boolean(rolagemPendente);
}

async function animarRolagem(numero, total) {
    limparCritico();
    el.dado.classList.add('rolando');
    const reduzir = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (dado3d) {
        try {
            await dado3d.rolar(numero, reduzir ? 0 : 1500);
        } catch (erro) {
            dado3d = null;
            el.dado.querySelector('canvas').hidden = true;
            el.dadoFallback.hidden = false;
        }
    } else if (!reduzir) {
        await new Promise((resolver) => window.setTimeout(resolver, 450));
    }
    el.dadoFallback.textContent = String(numero);
    const d20 = numero === 20 ? 'Sua rolagem: 20 (crítico)' : `Sua rolagem: ${numero}`;
    el.resultadoDado.textContent = Number.isInteger(total) ? `${d20} · Força da ação: ${total}` : d20;
    if (numero === 20 && !reduzir) mostrarCritico();
    el.dado.classList.remove('rolando');
}

async function rolarDado() {
    if (enviando || !rolagemPendente) return;
    if (!el.palco.open) { abrirPalco(); return; }
    enviando = true;
<<<<<<< Updated upstream
    el.aviso.textContent = '';
    el.avisoPalco.textContent = '';
    el.btnFecharPalco.hidden = true;
    el.resultadoDado.textContent = 'A sorte está sendo lançada…';
=======
    el.avisoRolagem.textContent = '';
    el.instrucaoRolar.textContent = 'A sorte está sendo lançada…';
    el.resultadoDado.textContent = '';
>>>>>>> Stashed changes
    atualizarBotoes();
    try {
        const dados = await enviarParaServidor({ campanha_id: campanhaId, rolagem_id: rolagemPendente });
        if (!Array.isArray(dados.rolagens) || !dados.rolagens.every((n) => Number.isInteger(n) && n >= 1 && n <= 20)) {
            throw new Error('O servidor retornou uma rolagem inválida. Tente novamente.');
        }
        mostrarResposta(dados, { adiarNarracao: true, manterRolagem: true });
        el.input.value = '';
        for (const [indice, valor] of dados.rolagens.entries()) {
            await animarRolagem(valor, dados.totais_testes?.[indice]);
        }
<<<<<<< Updated upstream
        // Deixa o resultado visível por um instante antes de revelar a narração.
        await new Promise((resolver) => window.setTimeout(resolver, 1400));
        if (!rolagemPendente) fecharPalco();
=======
        if (!dados.rolagens.length) el.resultadoDado.textContent = 'Ação resolvida sem rolagem.';
>>>>>>> Stashed changes
        if (dados.narracao !== undefined) {
            await new Promise((resolver) => window.setTimeout(resolver, 1200));
        }
        if (dados.rolagens.length > 1) {
            el.resultadoDado.textContent += ` · Rolagens: ${dados.rolagens.join(', ')}`;
        }
        definirRolagemPendente(null);
        if (dados.narracao !== undefined) await escreverNarracao(dados.narracao);
    } catch (erro) {
        definirRolagemPendente(
            erro.dados && 'rolagem_pendente' in erro.dados ? erro.dados.rolagem_pendente : rolagemPendente,
        );
<<<<<<< Updated upstream
        el.aviso.textContent = erro.message;
        if (rolagemPendente) {
            el.avisoPalco.textContent = `${erro.message} Clique no dado para tentar de novo.`;
            el.btnFecharPalco.hidden = false;
        } else {
            fecharPalco();
        }
=======
        el.instrucaoRolar.textContent = 'Falha ao rolar. Clique para tentar novamente.';
        el.avisoRolagem.textContent = erro.message || 'Não foi possível rolar o dado. Tente novamente.';
>>>>>>> Stashed changes
    } finally {
        enviando = false;
        atualizarBotoes();
    }
}

/* ==========================================================================
   DADO 3D (Three.js): d20 dourado. rolar(valor, ms) gira até a face certa.
   ========================================================================== */

function criarDado3D() {
    const canvas = el.dado.querySelector('canvas');
    const contexto = canvas.getContext('webgl2', { alpha: true, antialias: true });
    if (!contexto) throw new Error('WebGL2 não disponível');

    const renderizador = new THREE.WebGLRenderer({ canvas, context: contexto, alpha: true, antialias: true });
    renderizador.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderizador.outputColorSpace = THREE.SRGBColorSpace;
    renderizador.toneMapping = THREE.ACESFilmicToneMapping;

    const cena = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(28, 1, 0.1, 20);
    camera.position.set(0, 0, 4.9);

    const pmrem = new THREE.PMREMGenerator(renderizador);
    cena.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    pmrem.dispose();

    const luzPrincipal = new THREE.DirectionalLight(0xffedc2, 3.1);
    luzPrincipal.position.set(-3.5, 4.5, 5);
    const luzRecorte = new THREE.DirectionalLight(0xd8879a, 1.6);
    luzRecorte.position.set(3.5, 0.5, -3);
    const luzFrontal = new THREE.PointLight(0xffffff, 35, 9);
    luzFrontal.position.set(1.5, 1.5, 3.5);
    cena.add(new THREE.AmbientLight(0xffffff, 0.3), luzPrincipal, luzRecorte, luzFrontal);

    // Icosaedro: 20 faces, cada uma com uma célula própria no atlas de números (5 x 4).
    const geometria = new THREE.IcosahedronGeometry(1, 0);
    const pos = geometria.attributes.position;
    const faces = [];
    for (let i = 0; i < 20; i += 1) {
        const v = [0, 1, 2].map((k) => new THREE.Vector3().fromBufferAttribute(pos, i * 3 + k));
        const centro = v[0].clone().add(v[1]).add(v[2]).divideScalar(3);
        const normal = new THREE.Vector3().crossVectors(v[1].clone().sub(v[0]), v[2].clone().sub(v[0])).normalize();
        faces.push({ normal, apice: v[0].clone().sub(centro), numero: 0 });
    }
    // Faces opostas somam 21, como num d20 de verdade.
    let proximo = 1;
    faces.forEach((f, i) => {
        if (f.numero) return;
        const j = faces.findIndex((o, k) => k !== i && o.normal.dot(f.normal) < -0.99);
        f.numero = proximo;
        faces[j].numero = 21 - proximo;
        proximo += 1;
    });

    const COLS = 5, LINS = 4, CEL_W = 204, CEL_H = 256;
    const atlas = document.createElement('canvas');
    atlas.width = COLS * CEL_W;
    atlas.height = LINS * CEL_H;
    const g = atlas.getContext('2d');
    const uvs = new Float32Array(60 * 2);

    faces.forEach((f, i) => {
        const cx = (i % COLS) * CEL_W, cy = Math.floor(i / COLS) * CEL_H;
        [[cx + CEL_W / 2, cy + 6], [cx + 4, cy + CEL_H - 6], [cx + CEL_W - 4, cy + CEL_H - 6]].forEach((p, k) => {
            uvs[(i * 3 + k) * 2] = p[0] / atlas.width;
            uvs[(i * 3 + k) * 2 + 1] = 1 - p[1] / atlas.height;
        });

        const grad = g.createRadialGradient(cx + CEL_W / 2, cy + CEL_H * 0.6, 8, cx + CEL_W / 2, cy + CEL_H * 0.6, CEL_H * 0.75);
        grad.addColorStop(0, '#a94452');
        grad.addColorStop(0.58, '#681c2a');
        grad.addColorStop(1, '#310c16');
        g.fillStyle = grad;
        g.fillRect(cx, cy, CEL_W, CEL_H);

        const x = cx + CEL_W / 2, y = cy + CEL_H * 0.64;
        g.textAlign = 'center';
        g.textBaseline = 'middle';
        g.font = `700 ${f.numero > 9 ? 96 : 112}px Georgia, serif`;
        g.save();
        g.shadowColor = 'rgba(244, 216, 121, .72)'; // brilho suave da gravação dourada
        g.shadowBlur = 5;
        g.fillStyle = 'rgba(244, 216, 121, .7)';
        g.fillText(String(f.numero), x - 1, y - 2);
        g.shadowColor = 'rgba(45, 17, 12, .85)';
        g.shadowBlur = 2;
        g.fillStyle = '#f4d879';
        g.fillText(String(f.numero), x, y);
        g.restore();
        if (f.numero === 6 || f.numero === 9) g.fillRect(x - 22, y + 52, 44, 7); // sublinhado: 6 não vira 9
    });
    geometria.setAttribute('uv', new THREE.BufferAttribute(uvs, 2));

    const textura = new THREE.CanvasTexture(atlas);
    textura.colorSpace = THREE.SRGBColorSpace;
    textura.anisotropy = 8;

    const dado = new THREE.Mesh(geometria, new THREE.MeshPhysicalMaterial({
        map: textura, color: 0xffe8d6, metalness: 0.24, roughness: 0.27,
        clearcoat: 0.8, clearcoatRoughness: 0.2, flatShading: true, envMapIntensity: 1.15,
    }));
    // Filete de metal antigo nas arestas, ecoando o dourado dos painéis.
    dado.add(new THREE.LineSegments(
        new THREE.EdgesGeometry(geometria),
        new THREE.LineBasicMaterial({ color: 0xd4af37, transparent: true, opacity: 0.78 })
    ));
    const grupo = new THREE.Group();
    grupo.add(dado);
    cena.add(grupo);

    // Orientação que deixa a face do número voltada para a câmera, com o número em pé.
    function orientacaoDaFace(numero) {
        const f = faces.find((o) => o.numero === numero);
        const q1 = new THREE.Quaternion().setFromUnitVectors(f.normal, new THREE.Vector3(0, 0, 1));
        const a = f.apice.clone().applyQuaternion(q1);
        const qz = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), Math.PI / 2 - Math.atan2(a.y, a.x));
        return qz.multiply(q1);
    }

    function ajustarTamanho() {
        const lado = Math.round(el.dado.clientWidth) || 260;
        renderizador.setSize(lado, lado, false);
        renderizador.render(cena, camera);
    }

    const movimentoReduzido = window.matchMedia('(prefers-reduced-motion: reduce)');
    const suave = (t) => 1 - Math.pow(1 - t, 3);
    let animacao = null;
    let repouso = orientacaoDaFace(20);
    let quadroPendente = 0;
    let ocultoDesde = 0;

    function quadro(agora) {
        quadroPendente = 0;
        if (animacao) {
            const p = Math.min((agora - animacao.inicio) / animacao.duracao, 1);
            const giro = new THREE.Quaternion().setFromAxisAngle(animacao.eixo, (1 - suave(p)) * animacao.voltas * Math.PI * 2);
            dado.quaternion.copy(animacao.alvo).multiply(giro);
            grupo.position.y = Math.abs(Math.sin(p * Math.PI * 3)) * 0.38 * (1 - p);
            grupo.scale.setScalar(1 + Math.sin(p * Math.PI) * 0.1);
            if (p >= 1) { const fim = animacao.resolver; animacao = null; fim(); }
        } else {
            grupo.position.y = Math.sin(agora / 1000 * 1.4) * 0.05; // flutua em repouso
            grupo.scale.setScalar(1);
            dado.quaternion.copy(repouso);
        }
        renderizador.render(cena, camera);
        if (!document.hidden && (!movimentoReduzido.matches || animacao)) {
            quadroPendente = window.requestAnimationFrame(quadro);
        }
    }

    function iniciarQuadros() {
        if (!document.hidden && !quadroPendente) quadroPendente = window.requestAnimationFrame(quadro);
    }

    document.addEventListener('visibilitychange', () => {
        if (document.hidden) {
            ocultoDesde = performance.now();
            window.cancelAnimationFrame(quadroPendente);
            quadroPendente = 0;
        } else {
            if (animacao && ocultoDesde) animacao.inicio += performance.now() - ocultoDesde;
            ocultoDesde = 0;
            iniciarQuadros();
        }
    });
    movimentoReduzido.addEventListener('change', iniciarQuadros);

    canvas.hidden = false;
    el.dadoFallback.hidden = true;
    new ResizeObserver(ajustarTamanho).observe(el.dado);
    dado.quaternion.copy(repouso);
    ajustarTamanho();
    iniciarQuadros();

    return {
        rolar(valor, duracao = 1900) {
            const alvo = orientacaoDaFace(valor);
            repouso = alvo;
            if (!duracao) {
                dado.quaternion.copy(alvo);
                grupo.position.y = 0;
                renderizador.render(cena, camera);
                return Promise.resolve();
            }
            return new Promise((resolver) => {
                animacao = {
                    inicio: performance.now(), duracao, alvo, resolver,
                    eixo: new THREE.Vector3(Math.random() - 0.5, Math.random() - 0.5, Math.random() - 0.5).normalize(),
                    voltas: 3 + Math.random() * 2,
                };
                iniciarQuadros();
            });
        },
    };
}

/* ==========================================================================
   JANELA "PRIMEIRO CONTEXTO" (abre ao carregar a tela; o jogo fica desfocado por trás)
   ========================================================================== */

const modal = {
    dialog: $('modalContexto'), form: $('formContexto'), input: $('inputContexto'), aviso: $('avisoContexto'),
<<<<<<< Updated upstream
    btnIa: $('btnGerarContexto'), btnComecar: $('btnComecar'), btnFechar: $('btnFecharContexto'),
    cartoes: $('cartoes'), campoLivre: $('campoLivre'),
=======
    btnComecar: $('btnComecar'), seletor: $('seletorCenario'), cards: $('cardsCenario'),
    contador: $('contadorContexto'),
>>>>>>> Stashed changes
};
let iniciandoHistoria = false;

function cenarioEscolhido() {
    return modal.cartoes.querySelector('input:checked')?.value;
}

function atualizarBotoesContexto() {
<<<<<<< Updated upstream
    const ocupado = gerandoContexto || iniciandoHistoria;
    modal.btnIa.disabled = ocupado;
    modal.btnComecar.disabled = ocupado || cenarioEscolhido() === undefined;
    modal.cartoes.disabled = ocupado;
=======
    const ocupado = iniciandoHistoria;
    modal.btnComecar.disabled = ocupado;
    modal.seletor.disabled = ocupado;
>>>>>>> Stashed changes
    modal.input.readOnly = ocupado;
    modal.cards.querySelectorAll('.card-cenario').forEach((card) => { card.disabled = ocupado; });
}

function atualizarSelecaoCenario() {
<<<<<<< Updated upstream
    modal.campoLivre.hidden = cenarioEscolhido() !== '';
    modal.aviso.textContent = '';
    atualizarBotoesContexto();
}

/* Inclinação dos cards seguindo o mouse (inspirada no Tilted Card do React Bits). */
function ativarInclinacao(cartao) {
    const corpo = cartao.querySelector('.cartao-corpo');
    cartao.addEventListener('pointermove', (evento) => {
        if (evento.pointerType === 'touch' || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
        const caixa = cartao.getBoundingClientRect();
        const x = (evento.clientX - caixa.left) / caixa.width;
        const y = (evento.clientY - caixa.top) / caixa.height;
        corpo.style.setProperty('--rx', `${(0.5 - y) * 16}deg`);
        corpo.style.setProperty('--ry', `${(x - 0.5) * 16}deg`);
        corpo.style.setProperty('--bx', `${x * 100}%`);
        corpo.style.setProperty('--by', `${y * 100}%`);
    });
    cartao.addEventListener('pointerleave', () => corpo.removeAttribute('style'));
=======
    const fixo = Boolean(modal.seletor.value);
    modal.cards.querySelectorAll('.card-cenario').forEach((card) => {
        card.setAttribute('aria-pressed', String(card.dataset.cenario === modal.seletor.value));
    });
    modal.input.hidden = fixo;
    modal.input.previousElementSibling.hidden = fixo;
    modal.contador.hidden = fixo;
}

function selecionarCenario(card) {
    modal.seletor.value = card.dataset.cenario;
    atualizarSelecaoCenario();
>>>>>>> Stashed changes
}

function abrirContexto() {
    document.body.classList.add('com-modal');
    if (typeof modal.dialog.showModal === 'function') modal.dialog.showModal();
    else modal.dialog.setAttribute('open', '');
    modal.cartoes.querySelector('input').focus();
}

function impedirFechamentoContexto(evento) {
    evento.preventDefault();
}

function fecharContexto() {
    if (typeof modal.dialog.close === 'function') modal.dialog.close();
    else {
        modal.dialog.removeAttribute('open');
        document.body.classList.remove('com-modal');
    }
}

<<<<<<< Updated upstream
async function gerarContextoComIa() {
    if (gerandoContexto || iniciandoHistoria) return;
    gerandoContexto = true;
    atualizarBotoesContexto();
    modal.aviso.textContent = 'Gerando contexto…';
    try {
        const dados = await iniciarNoServidor({
            campanha_id: campanhaId,
            cenario_id: cenarioEscolhido(),
            tema_inicial: modal.input.value.trim(),
        });
        mostrarResposta(dados);
        document.body.dataset.contextoIniciado = 'true';
        fecharContexto();
    } catch (erro) {
        modal.aviso.textContent = erro.message || 'Não foi possível gerar o contexto. Tente de novo.';
    } finally {
        gerandoContexto = false;
        atualizarBotoesContexto();
    }
}

async function comecarHistoria() {
    if (gerandoContexto || iniciandoHistoria || cenarioEscolhido() === undefined) return;
    const tema = cenarioEscolhido() === '' ? modal.input.value.trim() : '';
=======
async function comecarHistoria() {
    if (iniciandoHistoria) return;
    const tema = modal.input.value.trim();
>>>>>>> Stashed changes
    modal.aviso.textContent = '';
    iniciandoHistoria = true;
    atualizarBotoesContexto();
    try {
        const dados = await iniciarNoServidor({
            campanha_id: campanhaId,
            cenario_id: cenarioEscolhido(),
            tema_inicial: tema,
        });
        mostrarResposta(dados);
        document.body.dataset.contextoIniciado = 'true';
        fecharContexto();
    } catch (erro) {
        modal.aviso.textContent = erro.message || 'Não foi possível começar a história. Tente de novo.';
    } finally {
        iniciandoHistoria = false;
        atualizarBotoesContexto();
    }
}

<<<<<<< Updated upstream
modal.btnIa.addEventListener('click', gerarContextoComIa);
modal.cartoes.addEventListener('change', atualizarSelecaoCenario);
modal.cartoes.querySelectorAll('.cartao').forEach(ativarInclinacao);
// O dado só some do centro depois de rolado (ou, após um erro, pelo botão de voltar).
el.palco.addEventListener('cancel', (evento) => evento.preventDefault());
el.palco.addEventListener('close', () => {
    devolverDado();
    if (rolagemPendente && el.btnFecharPalco.hidden) abrirPalco();
});
el.btnFecharPalco.addEventListener('click', fecharPalco);
$('btnLateral').addEventListener('click', (evento) => {
    const fechada = document.body.classList.toggle('lateral-fechada');
    evento.currentTarget.setAttribute('aria-expanded', String(!fechada));
    evento.currentTarget.textContent = fechada ? 'Abrir painel' : 'Recolher painel';
});
modal.btnFechar.addEventListener('click', fecharContexto);
=======
modal.cards.addEventListener('click', (evento) => {
    const card = evento.target.closest('.card-cenario');
    if (card) selecionarCenario(card);
});
modal.cards.addEventListener('keydown', (evento) => {
    const cards = [...modal.cards.querySelectorAll('.card-cenario')];
    const indice = cards.indexOf(evento.target);
    if (indice < 0) return;
    let proximo = null;
    if (evento.key === 'ArrowRight' || evento.key === 'ArrowDown') proximo = (indice + 1) % cards.length;
    if (evento.key === 'ArrowLeft' || evento.key === 'ArrowUp') proximo = (indice - 1 + cards.length) % cards.length;
    if (evento.key === 'Home') proximo = 0;
    if (evento.key === 'End') proximo = cards.length - 1;
    if (proximo !== null) {
        evento.preventDefault();
        cards[proximo].focus();
        cards[proximo].click();
    }
});
modal.cards.querySelectorAll('.cenario-miniatura[data-imagem]').forEach((miniatura) => {
    const imagem = new Image();
    imagem.onload = () => miniatura.style.setProperty('--cenario-imagem', `url("${imagem.src}")`);
    imagem.src = miniatura.dataset.imagem;
});
const ponteiroPreciso = window.matchMedia('(hover: hover) and (pointer: fine)');
const movimentoReduzido = window.matchMedia('(prefers-reduced-motion: reduce)');
if (ponteiroPreciso.matches && !movimentoReduzido.matches) {
    modal.cards.querySelectorAll('.card-cenario').forEach((card) => {
        card.addEventListener('pointermove', (evento) => {
            const caixa = card.getBoundingClientRect();
            const x = (evento.clientX - caixa.left) / caixa.width;
            const y = (evento.clientY - caixa.top) / caixa.height;
            card.style.transform = `perspective(700px) rotateX(${(0.5 - y) * 7}deg) rotateY(${(x - 0.5) * 7}deg) scale(1.025)`;
            card.style.setProperty('--brilho-x', `${x * 100}%`);
            card.style.setProperty('--brilho-y', `${y * 100}%`);
        });
        card.addEventListener('pointerleave', () => { card.style.transform = ''; });
    });
}
modal.seletor.addEventListener('change', atualizarSelecaoCenario);
modal.dialog.addEventListener('cancel', impedirFechamentoContexto);
>>>>>>> Stashed changes
modal.dialog.addEventListener('close', () => document.body.classList.remove('com-modal'));
modal.form.addEventListener('submit', (evento) => {
    evento.preventDefault();
    comecarHistoria();
});
modal.input.addEventListener('input', () => {
    modal.contador.textContent = `${modal.input.value.length}/300`;
    if (!iniciandoHistoria) modal.aviso.textContent = '';
});
el.btnAceitarPoder.addEventListener('click', async () => {
    if (enviando || rolagemPendente) return;
    enviando = true;
    atualizarBotoes();
    el.feedback.textContent = 'Aceitando o poder…';
    el.feedback.classList.add('visivel');
    try {
        const dados = await enviarParaServidor({
            campanha_id: campanhaId,
            escolha_cenario: 'aceitar_poder',
        });
        mostrarResposta(dados);
        el.feedback.textContent = '✓ Escolha registrada';
    } catch (erro) {
        el.aviso.textContent = erro.message || 'Não foi possível registrar a escolha.';
    } finally {
        enviando = false;
        atualizarBotoes();
    }
});

/* ==========================================================================
   EVENTOS E INÍCIO
   ========================================================================== */

el.form.addEventListener('submit', async (evento) => {
    evento.preventDefault();
    if (enviando || rolagemPendente) return;
    if (document.body.dataset.contextoIniciado !== 'true') {
        abrirContexto();
        return;
    }
    const acao = el.input.value.trim();
    if (!acao) {
        el.aviso.textContent = 'Escreva sua ação antes de enviar.';
        return;
    }
    el.aviso.textContent = '';
    enviando = true;
    atualizarBotoes();
    el.feedback.textContent = 'Processando sua ação…';
    el.feedback.classList.add('visivel');
    window.clearTimeout(el.feedbackTimer);

    try {
        const dados = await enviarParaServidor({ campanha_id: campanhaId, acao });
        mostrarResposta(dados);
        el.feedback.textContent = rolagemPendente ? 'Role o dado para resolver sua ação.' : '✓ Ação processada';
        if (!rolagemPendente) el.input.value = '';
    } catch (erro) {
        if (erro.dados?.rolagem_pendente) definirRolagemPendente(erro.dados.rolagem_pendente);
        el.feedback.classList.remove('visivel');
        el.aviso.textContent = erro.message || 'Não foi possível enviar a ação. Tente de novo.';
    } finally {
        enviando = false;
        atualizarBotoes();
        el.feedbackTimer = window.setTimeout(() => el.feedback.classList.remove('visivel'), 2600);
    }
});

el.input.addEventListener('keydown', (evento) => {
    if (evento.key === 'Enter' && !evento.shiftKey && !evento.isComposing) {
        evento.preventDefault();
        el.form.requestSubmit();
    }
});

document.querySelectorAll('.controle-painel').forEach((botao) => {
    botao.addEventListener('click', () => {
        const conteudo = document.getElementById(botao.getAttribute('aria-controls'));
        const expandido = botao.getAttribute('aria-expanded') === 'true';
        botao.setAttribute('aria-expanded', String(!expandido));
        botao.setAttribute('aria-label', expandido ? 'Expandir seção' : 'Minimizar seção');
        botao.title = expandido ? 'Expandir seção' : 'Minimizar seção';
        botao.textContent = expandido ? '+' : '−';
        conteudo.classList.toggle('recolhido', expandido);
        if (botao.closest('.ficha')) conteudo.hidden = expandido;
    });
});

el.dado.addEventListener('click', rolarDado);

let quadroParallax = 0;
window.addEventListener('scroll', () => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches || quadroParallax) return;
    quadroParallax = window.requestAnimationFrame(() => {
        const deslocamento = Math.max(-8, Math.min(8, window.scrollY * -0.018));
        document.querySelector('.arte-cena')?.style.setProperty('--parallax-y', `${deslocamento}px`);
        quadroParallax = 0;
    });
}, { passive: true });

const movimentoAmbiente = window.matchMedia('(prefers-reduced-motion: reduce)');
document.addEventListener('visibilitychange', () => {
    if (document.hidden && quadroParticulas) {
        window.cancelAnimationFrame(quadroParticulas);
        quadroParticulas = 0;
    } else animarParticulas();
});
movimentoAmbiente.addEventListener('change', () => {
    if (movimentoAmbiente.matches && quadroParticulas) {
        window.cancelAnimationFrame(quadroParticulas);
        quadroParticulas = 0;
    } else animarParticulas();
});
new ResizeObserver(() => { redimensionarParticulas(); desenharParticulas(); }).observe(document.querySelector('.arte-cena'));
configurarAtmosfera(document.body.dataset.ambiente || 'floresta');

Promise.all([import('three'), import('three/addons/environments/RoomEnvironment.js')]).then(([three, ambiente]) => {
    THREE = three;
    RoomEnvironment = ambiente.RoomEnvironment;
    dado3d = criarDado3D();
}).catch((erro) => {
    console.warn('Dado 3D indisponível, usando o dado simples.', erro);
});

atualizarSelecaoCenario();
if (document.body.dataset.contextoIniciado !== 'true') abrirContexto();

const estadoInicial = document.getElementById('estadoInicial');
if (estadoInicial) {
    try {
        mostrarResposta(JSON.parse(estadoInicial.textContent));
    } catch (erro) {
        console.warn('Estado inicial inválido; mantendo a tela padrão.', erro);
    }
}
