/*
 * Tela de interação do RPG (carregar com <script type="module">).
 *
 * PONTE COM O SERVIDOR
 * O endpoint de turno vem de data-url-acao no <body> e o id da campanha de data-campanha-id.
 * Envia a ação ou confirma o teste indicado pelo servidor usando "rolagem_id".
 * Espera (tudo opcional):
 *   { "narracao": "", "ultimas_acoes": [], "local_atual": "", "ambiente": "floresta|pantano|caverna|ruinas",
 *     "personagem": { "nome": "", "defesa": 13, "coracoes": {"atual": 6, "maximo": 6}, "infeccao": {"atual": 0, "maximo": 5},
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
const { urlAcao, urlIniciar, campanhaId } = document.body.dataset;
const $ = (id) => document.getElementById(id);

const el = {
    form: $('formAcao'), input: $('inputAcao'), aviso: $('aviso'), btnEnviar: $('btnEnviar'),
    btnRolar: $('btnRolar'), resultadoDado: $('resultadoDado'), feedback: $('feedbackEnvio'),
    narracao: $('narracao'), local: $('localAtual'), nomePersonagem: $('personagemNome'),
    objetivo: $('objetivoAtual'), espera: $('esperaNarrador'),
    historico: $('listaUltimasAcoes'), historicoVazio: $('historicoAcoesVazio'),
    barraCoracoes: $('barraCoracoes'), valorCoracoes: $('valorCoracoes'),
    barraInfeccao: $('barraInfeccao'), valorInfeccao: $('valorInfeccao'),
    equipamento: $('equipamento'), condicao: $('condicao'), tecnica: $('tecnica'),
    defesa: $('valorDefesa'),
    pelagem: $('pelagem'), oficio: $('oficio'), defeito: $('defeito'),
    inventario: $('listaInventario'), inimigos: $('listaInimigos'), npcs: $('listaNpcs'),
    ouro: $('valorOuro'), divida: $('valorDivida'), blocoDivida: $('blocoDivida'),
    btnAceitarPoder: $('btnAceitarPoder'),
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
        const erro = new Error(dados?.erro || 'O narrador não respondeu. Verifique sua sessão e tente de novo.');
        erro.dados = dados;
        throw erro;
    }
    return dados;
}

function enviarParaServidor(payload) {
    return postarJson(urlAcao, payload, 'Não foi possível falar com o narrador. Recarregue a página.');
}

function iniciarNoServidor(payload) {
    return postarJson(urlIniciar, payload, 'Não foi possível abrir a história. Recarregue a página.');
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
    if (p.defesa !== undefined) el.defesa.textContent = String(p.defesa);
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

function mostrarResposta(dados, { adiarNarracao = false } = {}) {
    if (Array.isArray(dados.inimigos)) nomesDaCena.inimigos = dados.inimigos.map((i) => textoHumano(i.nome)).filter(Boolean);
    if (Array.isArray(dados.npcs)) nomesDaCena.npcs = dados.npcs.map((n) => textoHumano(n.nome)).filter(Boolean);
    if (dados.narracao !== undefined && !adiarNarracao) atualizarComTransicao(el.narracao, dados.narracao);
    if (dados.local_atual !== undefined) atualizarComTransicao(el.local, dados.local_atual);
    if (dados.objetivo !== undefined) el.objetivo.textContent = dados.objetivo;
    if (dados.personagem) mostrarPersonagem(dados.personagem);
    if (Array.isArray(dados.inimigos)) mostrarInimigos(dados.inimigos);
    if (Array.isArray(dados.npcs)) mostrarNpcs(dados.npcs);
    if (dados.ouro !== undefined) el.ouro.textContent = String(dados.ouro);
    if (dados.divida !== undefined) {
        el.divida.textContent = String(dados.divida);
        el.blocoDivida.hidden = !Number(dados.divida);
    }
    if (dados.poder_disponivel !== undefined) el.btnAceitarPoder.hidden = !dados.poder_disponivel;
    if (Array.isArray(dados.ultimas_acoes)) mostrarUltimasAcoes(dados.ultimas_acoes);
    const ambiente = dados.ambiente ?? dados.tipo_ambiente ?? dados.environment;
    if (ambiente !== undefined) document.body.dataset.ambiente = String(ambiente);
    definirRolagemPendente(dados.rolagem_pendente);
}

/* ==========================================================================
   DADO (ilha React #tetragon-dice-root → window.TetragonDice)
   O número exibido vem SEMPRE do motor de regras: o jogador arremessa o dado e só então
   o POST com "rolagem_id" é enviado; a face final é o valor devolvido em "rolagens".
   Sem a ilha (build ausente / JS falhou), um botão simples faz a rolagem sem animação.
   ========================================================================== */

const TEXTO_DADO = '';
let narrando = false;               // a 2ª etapa do turno (narração) ainda não voltou

/* ==========================================================================
   ESPERA DO NARRADOR: Lattice Loader (padrão "orbit" do React Bits) + textos de ambiente
   ========================================================================== */

const ORBIT = [0, 1, 2, 7, null, 3, 6, 5, 4];   // ordem em que as células acendem; null = buraco
const PASSO_LATTICE = 108;                        // step 90ms x escala 1.2
const CICLO_LATTICE = PASSO_LATTICE * 8;
const nomesDaCena = { inimigos: [], npcs: [] };
const sorteia = (lista) => lista[Math.floor(Math.random() * lista.length)];

function textosDeEspera({ tipo, alvo, sucesso } = {}) {
    const inimigo = nomesDaCena.inimigos[0];
    const npc = nomesDaCena.npcs[0];
    const quem = alvo || (tipo === 'falar' ? npc : inimigo) || '';
    const porTipo = {
        atacar: sucesso === false
            ? [`${quem || 'O inimigo'} desviando do golpe…`, 'Poeira subindo do chão pisoteado…', 'A arma raspando no vazio…']
            : [`Sangue espirrando de ${quem || 'do inimigo'}…`, `${quem || 'O inimigo'} cambaleando para trás…`, 'O golpe ecoando pela clareira…'],
        falar: [`${quem || 'Alguém'} pesando as palavras…`, `${quem || 'Alguém'} contando moedas em silêncio…`, 'Olhares se cruzando na penumbra…'],
        investigar: ['Vasculhando cada canto…', 'Pegadas antigas sob a poeira…', 'Algo brilha entre as folhas…'],
        mover: ['Passos ecoando pelo caminho…', 'A paisagem mudando ao redor…', 'O vento trazendo cheiros novos…'],
        usar_item: ['Ajeitando o equipamento…', 'Couro estalando nas patas…'],
        usar_tecnica: ['Energia correndo pelas patas…', 'O ar ficando pesado…'],
    }[tipo] || [];
    const nomes = [
        inimigo && `${inimigo} farejando o ar…`,
        npc && `${npc} observando de longe…`,
    ].filter(Boolean);
    const gerais = ['O narrador folheando as crônicas…', 'Tochas estalando ao longe…', 'Uma coruja observa em silêncio…', 'O destino afinando a pena…'];
    return [...porTipo, ...nomes, ...gerais].sort(() => Math.random() - .5);
}

const espera = (() => {
    const lattice = document.createElement('span');
    lattice.className = 'lattice-loader';
    lattice.setAttribute('aria-hidden', 'true');
    lattice.style.setProperty('--ll-cycle', `${CICLO_LATTICE}ms`);
    ORBIT.forEach((unidade) => {
        const celula = document.createElement('i');
        if (unidade === null) celula.dataset.hole = '';
        else celula.style.animationDelay = `${Math.round(unidade * PASSO_LATTICE) - CICLO_LATTICE * 2}ms`;
        lattice.append(celula);
    });
    const texto = document.createElement('p');
    texto.className = 'espera-texto';
    el.espera.append(lattice, texto);
    let giro = 0;
    let fila = [];
    const mostrar = (valor) => { texto.textContent = valor; texto.classList.remove('trocando'); };
    return {
        iniciar(contexto) {
            if (!el.espera.hidden) return;   // já esperando: mantém os textos em curso
            fila = textosDeEspera(contexto);
            el.espera.hidden = false;
            el.narracao.hidden = true;
            el.espera.setAttribute('aria-label', 'O narrador pondera sua ação');
            mostrar(fila.shift());
            giro = window.setInterval(() => {
                texto.classList.add('trocando');
                window.setTimeout(() => { if (!fila.length) fila = textosDeEspera(contexto); mostrar(fila.shift()); }, 350);
            }, 2600);
        },
        parar() {
            window.clearInterval(giro);
            el.espera.hidden = true;
            el.narracao.hidden = false;
        },
    };
})();

const pedirNarracao = () => enviarParaServidor({ campanha_id: campanhaId, narrar: true });
let rolagemPendente = null;
let enviando = false;
let dadoAtivo = false;

async function escreverNarracao(texto) {
    if (typeof texto !== 'string') return;
    el.narracao.setAttribute('aria-live', 'off');
    el.narracao.classList.add('digitando');
    el.narracao.textContent = '';
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        el.narracao.textContent = texto;
    } else {
        const intervalo = Math.min(10, 2000 / Math.max(texto.length, 1));
        for (const caractere of texto) {
            el.narracao.textContent += caractere;
            await new Promise((resolver) => window.setTimeout(resolver, intervalo));
        }
    }
    el.narracao.classList.remove('digitando');
    el.narracao.setAttribute('aria-live', 'polite');
}

function definirRolagemPendente(id) {
    rolagemPendente = id || null;
    el.resultadoDado.textContent = rolagemPendente ? 'Lance o dado para resolver sua ação.' : TEXTO_DADO;
    atualizarBotoes();
    if (rolagemPendente) iniciarDado();
}

function atualizarBotoes() {
    const ocupado = enviando || narrando || Boolean(rolagemPendente);
    el.btnEnviar.disabled = ocupado;
    el.input.readOnly = ocupado;
    el.btnAceitarPoder.disabled = ocupado;
    el.btnRolar.hidden = !rolagemPendente || dadoAtivo;
    el.btnRolar.disabled = enviando;
}

function esperarIlhaDoDado(ms = 2500) {
    if (window.TetragonDice) return Promise.resolve(window.TetragonDice);
    if (document.body.dataset.ilhas !== 'true') return Promise.resolve(null);
    return new Promise((resolver) => {
        const fim = window.setTimeout(() => resolver(window.TetragonDice ?? null), ms);
        window.addEventListener('tetragon:dice:ready', () => { window.clearTimeout(fim); resolver(window.TetragonDice ?? null); }, { once: true });
    });
}

function textoDaRolagem(valor, total) {
    const base = valor === 20 ? `Sua rolagem: 20 (crítico)` : `Sua rolagem: ${valor}`;
    return Number.isInteger(total) ? `${base} · Força da ação: ${total}` : base;
}

/* Envia a confirmação do teste. Lança erro com a mesma semântica de antes (rolagem_pendente). */
async function confirmarRolagemNoServidor() {
    try {
        return await enviarParaServidor({ campanha_id: campanhaId, rolagem_id: rolagemPendente });
    } catch (erro) {
        definirRolagemPendente(erro.dados && 'rolagem_pendente' in erro.dados ? erro.dados.rolagem_pendente : rolagemPendente);
        throw erro;
    }
}

/* Espera a 2ª etapa do turno (narração) mostrando o loader; `promessa` já pode estar em voo desde que o dado saiu. */
async function aguardarNarracao(promessa, contexto) {
    narrando = true;
    atualizarBotoes();
    espera.iniciar(contexto);
    try {
        const dados = await promessa;
        mostrarResposta(dados, { adiarNarracao: true });
        espera.parar();
        await escreverNarracao(dados.narracao);
    } catch (erro) {
        espera.parar();
        el.aviso.textContent = erro.message || 'O narrador não conseguiu terminar o turno. Recarregue a página para tentar de novo.';
    } finally {
        narrando = false;
        atualizarBotoes();
    }
}

async function concluirRolagem(dados, narracao = null) {
    mostrarResposta(dados, { adiarNarracao: true });
    const { rolagens = [], totais_testes: totais = [] } = dados;
    if (rolagens.length) {
        el.resultadoDado.textContent = rolagens.length > 1
            ? `${textoDaRolagem(rolagens[0], totais[0])} · Rolagens: ${rolagens.join(', ')}`
            : textoDaRolagem(rolagens[0], totais[0]);
    }
    if (dados.narracao_pendente) {
        await aguardarNarracao(narracao ?? pedirNarracao(), contextoDaEspera(dados));
    } else if (dados.narracao !== undefined) {
        await escreverNarracao(dados.narracao);
    }
}

const contextoDaEspera = (dados) => ({ tipo: dados.tipo_acao, alvo: dados.alvo_narrativo, sucesso: dados.sucesso });

async function iniciarDado() {
    if (dadoAtivo || !rolagemPendente) return;
    dadoAtivo = true;
    atualizarBotoes();
    const ilha = await esperarIlhaDoDado();
    if (!ilha) {                       // sem ilha: o botão "Lançar o dado" assume
        dadoAtivo = false;
        atualizarBotoes();
        return;
    }
    let dados = null;
    let narracao = null;
    let controle = null;
    try {
        controle = ilha.roll({
            sides: 20,
            waitingText: 'O destino é lançado…',
            result: async () => {
                dados = await confirmarRolagemNoServidor();
                if (!Array.isArray(dados.rolagens) || !dados.rolagens.length) throw new Error('O narrador não devolveu o resultado do dado.');
                // O número já saiu: o narrador recebe o resultado completo agora, enquanto o dado ainda rola.
                if (dados.narracao_pendente) {
                    narracao = pedirNarracao();
                    narracao.catch(() => {});
                    narrando = true;
                    atualizarBotoes();
                    espera.iniciar(contextoDaEspera(dados));
                }
                return { resultado: dados.rolagens[0], total: dados.totais_testes?.[0] };
            },
            // Se o erro encerrou a pendência, o dado se recolhe; senão volta ao repouso para nova tentativa.
            onError: () => { if (!rolagemPendente) controle?.cancel(); },
        });
        const { settled, closed } = controle;
        const final = await settled;
        if (final && dados) {
            // Demais rolagens do mesmo turno (raro): lançadas automaticamente com o valor do servidor.
            for (const [i, valor] of dados.rolagens.slice(1).entries()) {
                const extra = ilha.roll({ sides: 20, auto: true, result: valor, total: dados.totais_testes?.[i + 1] });
                await extra.settled;
            }
            await concluirRolagem(dados, narracao);
        }
        await closed;
    } catch (erro) {
        el.aviso.textContent = erro.message || 'Não foi possível rolar o dado.';
        if (narracao) { espera.parar(); narrando = false; }   // erro depois de a narração já ter sido pedida
    } finally {
        dadoAtivo = false;
        atualizarBotoes();
        if (rolagemPendente && !document.querySelector('.tg-dado')) iniciarDado();
    }
}

/* Fallback sem a ilha: rola direto no servidor, sem animação. */
async function rolarSemAnimacao() {
    if (enviando || !rolagemPendente) return;
    enviando = true;
    atualizarBotoes();
    el.resultadoDado.textContent = 'O destino é lançado…';
    try {
        const dados = await confirmarRolagemNoServidor();
        await concluirRolagem(dados);
    } catch (erro) {
        el.aviso.textContent = erro.message || 'Não foi possível rolar o dado.';
    } finally {
        enviando = false;
        atualizarBotoes();
    }
}


/* ==========================================================================
   JANELA "PRIMEIRO CONTEXTO" (abre ao carregar a tela; o jogo fica desfocado por trás)
   ========================================================================== */

const modal = {
    dialog: $('modalContexto'), form: $('formContexto'), input: $('inputContexto'), aviso: $('avisoContexto'),
    btnIa: $('btnGerarContexto'), btnComecar: $('btnComecar'), btnFechar: $('btnFecharContexto'),
    cartoes: $('cartoes'), campoLivre: $('campoLivre'),
};
let gerandoContexto = false;
let iniciandoHistoria = false;

function cenarioEscolhido() {
    return modal.cartoes.querySelector('input:checked')?.value;
}

function atualizarBotoesContexto() {
    const ocupado = gerandoContexto || iniciandoHistoria;
    modal.btnIa.disabled = ocupado;
    modal.btnComecar.disabled = ocupado || cenarioEscolhido() === undefined;
    modal.cartoes.disabled = ocupado;
    modal.input.readOnly = ocupado;
    modal.btnIa.classList.toggle('gerando', gerandoContexto);
}

function atualizarSelecaoCenario() {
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
}

function abrirContexto() {
    document.body.classList.add('com-modal');
    if (typeof modal.dialog.showModal === 'function') modal.dialog.showModal();
    else modal.dialog.setAttribute('open', '');
    modal.cartoes.querySelector('input').focus();
}

function fecharContexto() {
    if (typeof modal.dialog.close === 'function') modal.dialog.close();
    else {
        modal.dialog.removeAttribute('open');
        document.body.classList.remove('com-modal');
    }
}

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

modal.btnIa.addEventListener('click', gerarContextoComIa);
modal.cartoes.addEventListener('change', atualizarSelecaoCenario);
modal.cartoes.querySelectorAll('.cartao').forEach(ativarInclinacao);
$('btnLateral').addEventListener('click', (evento) => {
    const fechada = document.body.classList.toggle('lateral-fechada');
    evento.currentTarget.setAttribute('aria-expanded', String(!fechada));
    evento.currentTarget.textContent = fechada ? 'Abrir painel' : 'Recolher painel';
});
modal.btnFechar.addEventListener('click', fecharContexto);
modal.dialog.addEventListener('close', () => document.body.classList.remove('com-modal'));
modal.form.addEventListener('submit', (evento) => {
    evento.preventDefault();
    comecarHistoria();
});
modal.input.addEventListener('input', () => { if (!gerandoContexto && !iniciandoHistoria) modal.aviso.textContent = ''; });
modal.input.addEventListener('keydown', (evento) => {
    if (evento.key === 'Enter' && (evento.ctrlKey || evento.metaKey) && !evento.isComposing) {
        evento.preventDefault();
        modal.form.requestSubmit();
    }
});
el.btnAceitarPoder.addEventListener('click', async () => {
    if (enviando || rolagemPendente) return;
    enviando = true;
    atualizarBotoes();
    espera.iniciar();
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
        espera.parar();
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
    el.feedback.classList.remove('visivel');
    window.clearTimeout(el.feedbackTimer);
    espera.iniciar();

    try {
        const dados = await enviarParaServidor({ campanha_id: campanhaId, acao });
        mostrarResposta(dados);
        el.feedback.textContent = rolagemPendente ? 'Role o dado para resolver sua ação.' : '✓ Ação processada';
        el.feedback.classList.add('visivel');
        if (!rolagemPendente) el.input.value = '';
    } catch (erro) {
        if (erro.dados?.rolagem_pendente) definirRolagemPendente(erro.dados.rolagem_pendente);
        el.feedback.classList.remove('visivel');
        el.aviso.textContent = erro.message || 'A ação não chegou ao narrador. Tente de novo.';
    } finally {
        espera.parar();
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

el.btnRolar.addEventListener('click', rolarSemAnimacao);

atualizarSelecaoCenario();
if (document.body.dataset.contextoIniciado !== 'true') abrirContexto();

const estadoInicial = document.getElementById('estadoInicial');
if (estadoInicial) {
    try {
        const inicial = JSON.parse(estadoInicial.textContent);
        mostrarResposta(inicial);
        if (inicial.narracao_pendente) aguardarNarracao(pedirNarracao(), {});   // a página foi recarregada no meio do turno
    } catch (erro) {
        console.warn('Estado inicial inválido; mantendo a tela padrão.', erro);
    }
}
