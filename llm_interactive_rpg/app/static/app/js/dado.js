/* Dado interativo (guardado da home para usar no jogo, acima da caixa do narrador).
 *
 * Marcação esperada na página:
 *   <div class="efeitos-destino" id="efeitosDestino" aria-hidden="true"></div>   (uma vez, no body)
 *   <div class="reliquia"> ... <button class="dado-grande" id="dadoGrande">20</button> ... <p class="dado-resultado" id="dadoResultado"></p></div>
 *   (veja static/dado-componente.html) e, no narrador, o selo .cena-selo que pulsa nos críticos.
 * Estilos: css/dado.css. */
(() => {
  'use strict';

  const movimentoReduzido = window.matchMedia('(prefers-reduced-motion: reduce)');
  const dado = document.getElementById('dadoGrande');
  const resultadoDado = document.getElementById('dadoResultado');
  const seloNarrador = document.querySelector('.cena-selo');
  const reliquia = document.querySelector('.reliquia');
  const efeitosDestino = document.getElementById('efeitosDestino');
  const form = document.getElementById('formAcao');
  const narracao = document.getElementById('narracao');
  if (!dado || !resultadoDado || !reliquia || !efeitosDestino || !form || !narracao) return;
  const numero2d = dado.querySelector('span');
  const canvas = dado.querySelector('canvas');
  let rolando = false;
  let temporizadorEfeito = 0;
  const ultimoTurno = JSON.parse(document.getElementById('ultimo-turno').textContent);
  let ultimoValor = ultimoTurno?.rolagens?.at(-1) ?? null;
  if (Number.isInteger(ultimoValor) && ultimoValor >= 1 && ultimoValor <= 20) {
    numero2d.textContent = String(ultimoValor);
    resultadoDado.textContent = `Último dado: ${ultimoValor}.`;
  } else {
    ultimoValor = null;
  }

  const espera = (milissegundos) => new Promise((resolver) => window.setTimeout(resolver, milissegundos));

  function ativar3D() {
    if (!window.Dado3D || rolando || dado.dataset.modo === '3d') return;
    dado.dataset.modo = '3d';
    dado.classList.replace('dado-grande', 'dado-3d');
    reliquia.classList.add('reliquia--3d');
    numero2d.hidden = true;
    canvas.hidden = false;
    window.Dado3D.atualizar();
    if (ultimoValor !== null) window.Dado3D.rolar(ultimoValor, 0);
  }
  window.addEventListener('dado3d-pronto', ativar3D);
  ativar3D();

  function centroDoDado() {
    const caixa = dado.getBoundingClientRect();
    return { x: caixa.left + caixa.width / 2, y: caixa.top + caixa.height / 2 };
  }

  // Emite anéis e faíscas a partir do dado nos resultados críticos.
  function manifestarDestino(valor) {
    if ((valor !== 20 && valor !== 1) || movimentoReduzido.matches) return;
    const critico = valor === 20 ? 'critico-20' : 'critico-1';
    const centro = centroDoDado();
    document.body.classList.remove('resultado-critico-20', 'resultado-critico-1');
    document.body.classList.add(`resultado-${critico}`);
    efeitosDestino.className = `efeitos-destino efeitos-destino--${critico}`;
    efeitosDestino.style.setProperty('--origem-x', `${centro.x}px`);
    efeitosDestino.style.setProperty('--origem-y', `${centro.y}px`);
    efeitosDestino.style.setProperty('--escala-anel', String(Math.ceil(Math.hypot(window.innerWidth, window.innerHeight) / 18)));
    efeitosDestino.replaceChildren();

    for (let indice = 0; indice < 3; indice += 1) {
      const anel = document.createElement('span');
      anel.className = 'anel-destino';
      anel.style.setProperty('--atraso', `${indice * 170}ms`);
      efeitosDestino.appendChild(anel);
    }
    for (let indice = 0; indice < 30; indice += 1) {
      const particula = document.createElement('span');
      const angulo = Math.random() * Math.PI * 2;
      const distancia = 70 + Math.random() * Math.min(window.innerWidth, window.innerHeight) * .48;
      particula.className = 'particula-destino';
      particula.style.setProperty('--dx', `${Math.cos(angulo) * distancia}px`);
      particula.style.setProperty('--dy', `${Math.sin(angulo) * distancia}px`);
      particula.style.setProperty('--atraso', `${Math.random() * 170}ms`);
      efeitosDestino.appendChild(particula);
    }

    if (seloNarrador) seloNarrador.classList.add('pulso-destino');
    window.clearTimeout(temporizadorEfeito);
    temporizadorEfeito = window.setTimeout(() => {
      document.body.classList.remove('resultado-critico-20', 'resultado-critico-1');
      efeitosDestino.replaceChildren();
      if (seloNarrador) seloNarrador.classList.remove('pulso-destino');
    }, 1900);
  }

  function atualizarInclinacaoDado(evento) {
    if (evento.pointerType === 'touch') return;
    const caixa = reliquia.getBoundingClientRect();
    const x = (evento.clientX - caixa.left) / caixa.width;
    const y = (evento.clientY - caixa.top) / caixa.height;
    dado.style.setProperty('--inclinacao-x', `${(0.5 - y) * 11}deg`);
    dado.style.setProperty('--inclinacao-y', `${(x - 0.5) * 11}deg`);
    dado.style.setProperty('--reflexo-x', `${Math.round(x * 100)}%`);
    dado.style.setProperty('--reflexo-y', `${Math.round(y * 100)}%`);
  }

  reliquia.addEventListener('pointermove', atualizarInclinacaoDado);
  reliquia.addEventListener('pointerleave', () => {
    dado.style.setProperty('--inclinacao-x', '0deg');
    dado.style.setProperty('--inclinacao-y', '0deg');
    dado.style.setProperty('--reflexo-x', '50%');
    dado.style.setProperty('--reflexo-y', '20%');
  });


  function anunciar(valor) {
    if (valor === 20) resultadoDado.textContent = 'Dado: 20. Acerto crítico!';
    else if (valor === 1) resultadoDado.textContent = 'Dado: 1. Falha crítica!';
    else resultadoDado.textContent = `Dado: ${valor}.`;
    manifestarDestino(valor);
  }

  form.addEventListener('submit', async (evento) => {
    evento.preventDefault();
    if (rolando) return;
    rolando = true;
    dado.disabled = true;
    document.body.classList.remove('resultado-critico-20', 'resultado-critico-1');
    efeitosDestino.replaceChildren();
    window.clearTimeout(temporizadorEfeito);
    if (seloNarrador) seloNarrador.classList.remove('pulso-destino');
    resultadoDado.textContent = 'O narrador pondera sua ação...';
    dado.classList.remove('rolando');
    dado.classList.add('preparando');
    const controlador = new AbortController();
    const limite = window.setTimeout(() => controlador.abort(), 120000);
    try {
      const resposta = await fetch(form.action, {
        method: 'POST',
        body: new FormData(form),
        signal: controlador.signal,
        headers: { 'Accept': 'application/json' }
      });
      if (!resposta.headers.get('content-type')?.includes('application/json')) {
        throw new Error(resposta.redirected
          ? 'Sua sessão pode ter expirado. Recarregue a página e entre novamente.'
          : 'O narrador não respondeu corretamente. Recarregue a página e tente de novo.');
      }
      const dados = await resposta.json();
      if (!resposta.ok) throw new Error(dados.erro || 'Não foi possível processar sua ação.');
      if (!Array.isArray(dados.rolagens) || !dados.rolagens.every((n) => Number.isInteger(n) && n >= 1 && n <= 20) || typeof dados.narracao !== 'string') {
        throw new Error('A resposta do narrador veio ilegível. Recarregue a página.');
      }
      narracao.textContent = dados.narracao;
      dado.classList.remove('preparando');
      if (!dados.rolagens.length) resultadoDado.textContent = 'Esta ação não precisou de rolagem.';
      for (const valor of dados.rolagens) {
        ultimoValor = valor;
        dado.classList.remove('rolando');
        void dado.offsetWidth;
        dado.classList.add('rolando');
        if (dado.dataset.modo === '3d' && window.Dado3D) {
          await window.Dado3D.rolar(valor, movimentoReduzido.matches ? 0 : 1900);
        } else {
          await espera(movimentoReduzido.matches ? 0 : 1200);
          numero2d.textContent = String(valor);
        }
        anunciar(valor);
      }
      if (dados.rolagens.length > 1) {
        resultadoDado.textContent += ` Rolagens deste turno: ${dados.rolagens.join(', ')}.`;
      }
    } catch (erro) {
      if (erro.name === 'AbortError') {
        resultadoDado.textContent = 'Tempo esgotado. A ação pode ter sido processada; recarregue antes de tentar novamente.';
      } else if (erro instanceof TypeError) {
        resultadoDado.textContent = 'Falha de comunicação. A ação pode ter sido processada; recarregue antes de tentar novamente.';
      } else {
        resultadoDado.textContent = erro.message || 'Falha ao processar a ação. Recarregue antes de tentar novamente.';
      }
    } finally {
      window.clearTimeout(limite);
      dado.classList.remove('preparando', 'rolando');
      dado.disabled = false;
      rolando = false;
      ativar3D();
    }
  });
})();
