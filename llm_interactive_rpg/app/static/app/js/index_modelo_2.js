(() => {
  'use strict';

  const movimentoReduzido = window.matchMedia('(prefers-reduced-motion: reduce)');
  const textoCena = document.getElementById('textoCena');
  const paragrafoCena = textoCena.closest('[aria-live]');
  const escolhas = document.getElementById('escolhas');
  const confirmacaoEscolha = document.getElementById('confirmacaoEscolha');
  const cenaElemento = document.getElementById('cena');
  const estrelaCadente = document.getElementById('estrelaCadente');
  const PAGINA_CADASTRO = JSON.parse(document.getElementById('config-home').textContent).paginaCadastro;
  const indiceCena = 0; // a demonstração usa só a primeira cena; as outras ficam guardadas para uso futuro
  let digitando = false;
  let escolhaPendente = false;
  let temporizadorTexto = 0;
  let temporizadorEstrela = 0;
  let quadroParallax = 0;

  const espera = (milissegundos) => new Promise((resolver) => window.setTimeout(resolver, milissegundos));

  // Cenas e escolhas da demonstração.
  const cenas = [
    {
      tom: 'sombria',
      texto: 'Na Taverna do Reino de Auria, o taverneiro paga as três peças prometidas, lembra que a dívida da casa ainda soma cinquenta e oferece uma escolta de carga até a Fenda do Meio. A carga espera junto à porta. O que você faz?',
      escolhas: [
        { rotulo: 'Aceitar a escolta', tom: 'combate', resultado: 'Você aperta a mão do taverneiro e segue até a carroça. Os dados rolam e o trato está feito: oito peças, pagas na entrega.' },
        { rotulo: 'Perguntar sobre a dívida', tom: 'magica', resultado: 'O taverneiro não desvia o olhar: cinquenta peças ainda são cinquenta peças. Os dados rolam e você percebe que a escolta é a saída mais curta para quitá-las.' },
        { rotulo: 'Sair para a rua', tom: 'sombria', resultado: 'Você deixa a taverna sem responder. A oferta fica de pé às suas costas, e ninguém tenta impedir sua partida.' }
      ]
    },
    {
      tom: 'magica',
      texto: 'Na Fenda do Meio, perto de um vilarejo, uma moradora diz já ter ouvido o nome Kon e aponta o caminho para Vesper. O que você faz?',
      escolhas: [
        { rotulo: 'Seguir para Vesper', tom: 'sombria', resultado: 'Você deixa o vilarejo para trás e toma a direção que ela indicou. Os dados rolam e a estrada leva você ao Domínio de Vesper.' },
        { rotulo: 'Perguntar por Kon', tom: 'magica', resultado: 'A moradora repete o nome com cuidado. Os dados rolam, e ela admite que só sabe apontar para Vesper.' },
        { rotulo: 'Voltar ao vilarejo', tom: 'combate', resultado: 'Você recua até as primeiras casas. O nome Kon continua sem dono, e o caminho para Vesper continua aberto.' }
      ]
    },
    {
      tom: 'neutra',
      texto: 'No fundo de um cânion do Domínio de Vesper, uma carroça do Conclave de Ferro jaz tombada entre as pedras. Uma criatura deformada pela Praga se arrasta na direção dela. O que você faz?',
      escolhas: [
        { rotulo: 'Enfrentar a criatura', tom: 'magica', resultado: 'Você avança entre as pedras. O narrador rola os dados e a criatura volta toda a atenção para você, longe da carroça.' },
        { rotulo: 'Examinar a carroça', tom: 'sombria', resultado: 'Você se agacha ao lado do veículo tombado. Os dados rolam, e a criatura sente o movimento e se vira para você.' },
        { rotulo: 'Recuar pelo cânion', tom: 'neutra', resultado: 'Você recua sem tirar os olhos da criatura. A carroça segue onde está, e o cânion guarda silêncio.' }
      ]
    }
  ];

  function definirTom(tom) {
    document.body.dataset.tom = tom;
    cenaElemento.dataset.tom = tom;
    cenaElemento.classList.remove('mudando-tom');
    void cenaElemento.offsetWidth;
    cenaElemento.classList.add('mudando-tom');
    window.setTimeout(() => cenaElemento.classList.remove('mudando-tom'), 650);
  }

  function concluirTexto(depois) {
    digitando = false;
    paragrafoCena.setAttribute('aria-live', 'polite');
    if (depois) depois();
  }

  // Mostra a narração em etapas, ou inteira com movimento reduzido.
  function digitar(texto, depois) {
    window.clearTimeout(temporizadorTexto);
    digitando = true;
    paragrafoCena.setAttribute('aria-live', 'off');
    textoCena.replaceChildren();

    const partes = texto.split(/(magia|dragão|espada|tesouro|caverna)/giu).map((parte) => {
      const destaque = /^(magia|dragão|espada|tesouro|caverna)$/iu.test(parte);
      const elemento = destaque ? document.createElement('span') : document.createTextNode('');
      if (destaque) {
        elemento.className = 'palavra-chave aguardando-foco';
        textoCena.appendChild(elemento);
      } else {
        textoCena.appendChild(elemento);
      }
      const nodoTexto = destaque ? document.createTextNode('') : elemento;
      if (destaque) elemento.appendChild(nodoTexto);
      return { texto: Array.from(parte), destaque, elemento: nodoTexto };
    });

    if (movimentoReduzido.matches) {
      partes.forEach((parte) => {
        parte.elemento.textContent = parte.texto.join('');
        if (parte.destaque) parte.elemento.parentElement.classList.remove('aguardando-foco');
      });
      concluirTexto(depois);
      return;
    }

    let parteAtual = 0;
    let caractereAtual = 0;
    function proximaLetra() {
      while (parteAtual < partes.length && caractereAtual >= partes[parteAtual].texto.length) {
        const parte = partes[parteAtual];
        if (parte.destaque) {
          const destaque = parte.elemento.parentElement;
          destaque.classList.remove('aguardando-foco');
          destaque.classList.add('palavra-em-foco');
          window.setTimeout(() => destaque.classList.remove('palavra-em-foco'), 1100);
        }
        parteAtual += 1;
        caractereAtual = 0;
      }
      if (parteAtual >= partes.length) {
        concluirTexto(depois);
        return;
      }
      const parte = partes[parteAtual];
      const caractere = parte.texto[caractereAtual];
      parte.elemento.textContent += caractere;
      caractereAtual += 1;
      temporizadorTexto = window.setTimeout(proximaLetra, /[,.;:!?…]/u.test(caractere) ? 105 : 19);
    }
    proximaLetra();
  }

  function mostrarCena() {
    const cena = cenas[indiceCena];
    escolhaPendente = false;
    confirmacaoEscolha.textContent = '';
    definirTom(cena.tom);
    cenaElemento.classList.add('transicao-cena');
    window.setTimeout(() => cenaElemento.classList.remove('transicao-cena'), 420);
    escolhas.classList.remove('visivel');
    escolhas.replaceChildren();
    digitar(cena.texto, () => {
      cena.escolhas.forEach((escolha) => {
        const botao = document.createElement('button');
        botao.type = 'button';
        botao.textContent = escolha.rotulo;
        botao.addEventListener('click', () => escolher(escolha, botao));
        escolhas.appendChild(botao);
      });
      escolhas.classList.add('visivel');
    });
  }

  async function escolher(escolha, selecionada) {
    if (digitando || escolhaPendente) return;
    escolhaPendente = true;
    definirTom(escolha.tom);
    confirmacaoEscolha.textContent = `Você escolheu: ${escolha.rotulo}`;
    escolhas.querySelectorAll('button').forEach((botao) => {
      botao.disabled = true;
      botao.classList.toggle('selecionada', botao === selecionada);
      botao.classList.toggle('descartada', botao !== selecionada);
      if (botao === selecionada) botao.setAttribute('aria-pressed', 'true');
    });
    await espera(movimentoReduzido.matches ? 0 : 720);
    escolhas.classList.remove('visivel');
    await espera(movimentoReduzido.matches ? 0 : 280);
    escolhas.replaceChildren();
    digitar(escolha.resultado, () => {
      const botao = document.createElement('button');
      botao.type = 'button';
      botao.textContent = 'Continuar a história';
      // Depois da primeira escolha, a história continua na página de cadastro/login.
      botao.addEventListener('click', () => {
        window.location.href = PAGINA_CADASTRO;
      });
      escolhas.appendChild(botao);
      escolhas.classList.add('visivel');
    });
  }

  mostrarCena();

  // Revela seções ao rolar sem ocultar conteúdo quando o script falha.
  const secoes = document.querySelectorAll('.secao-revelar');
  if ('IntersectionObserver' in window && !movimentoReduzido.matches) {
    document.body.classList.add('js');
    const observador = new IntersectionObserver((entradas, atual) => {
      entradas.forEach((entrada) => {
        if (entrada.isIntersecting) {
          entrada.target.classList.add('visivel');
          atual.unobserve(entrada.target);
        }
      });
    }, { threshold: 0.12, rootMargin: '0px 0px -30px 0px' });
    secoes.forEach((secao) => observador.observe(secao));
  }

  // Repete o brilho dourado do hub e pausa fora da aba visível.
  const canvas = document.getElementById('particulas');
  const contexto = canvas.getContext('2d');
  const telaPequena = window.matchMedia('(max-width: 600px)');
  let largura = 0;
  let altura = 0;
  let escala = 1;
  let particulas = [];
  let quadro = 0;

  function novaParticula(aleatoriaNaTela) {
    return {
      x: Math.random() * largura,
      y: aleatoriaNaTela ? Math.random() * altura : altura + 10,
      raio: Math.random() * 2 + .5,
      velocidade: Math.random() * .6 + .2,
      balanco: Math.random() * Math.PI * 2,
      brilho: Math.random() * .6 + .3
    };
  }

  function semearParticulas() {
    const total = telaPequena.matches ? 24 : 60;
    particulas = Array.from({ length: total }, () => novaParticula(true));
  }

  function corDoTom() {
    const cores = {
      neutra: '230, 199, 90',
      combate: '228, 91, 86',
      magica: '155, 190, 255',
      sombria: '157, 105, 126'
    };
    return cores[document.body.dataset.tom] || cores.neutra;
  }

  function pintar(animar = true) {
    contexto.clearRect(0, 0, largura, altura);
    const cor = corDoTom();
    const tom = document.body.dataset.tom;
    const ritmo = tom === 'sombria' ? .36 : tom === 'magica' ? .62 : tom === 'combate' ? 1.4 : 1;
    particulas.forEach((ponto, indice) => {
      if (animar) {
        ponto.y -= ponto.velocidade * ritmo;
        ponto.balanco += .02 * ritmo;
        ponto.x += Math.sin(ponto.balanco) * .4 * ritmo;
        if (ponto.y < -10) particulas[indice] = novaParticula(false);
      }
      contexto.beginPath();
      contexto.arc(ponto.x, ponto.y, ponto.raio, 0, Math.PI * 2);
      contexto.fillStyle = `rgba(${cor}, ${ponto.brilho})`;
      contexto.shadowBlur = 8;
      contexto.shadowColor = `rgba(${cor}, .9)`;
      contexto.fill();
    });
    if (animar) quadro = window.requestAnimationFrame(() => pintar(true));
  }

  function ajustarCanvas() {
    escala = Math.min(window.devicePixelRatio || 1, 1.35);
    largura = window.innerWidth;
    altura = window.innerHeight;
    canvas.width = Math.round(largura * escala);
    canvas.height = Math.round(altura * escala);
    contexto.setTransform(escala, 0, 0, escala, 0, 0);
    semearParticulas();
    pintar(false);
  }

  function atualizarParticulas() {
    window.cancelAnimationFrame(quadro);
    if (!document.hidden && !movimentoReduzido.matches) pintar(true);
    programarEstrela();
  }

  function programarEstrela() {
    window.clearTimeout(temporizadorEstrela);
    if (document.hidden || movimentoReduzido.matches) return;
    temporizadorEstrela = window.setTimeout(() => {
      estrelaCadente.style.setProperty('--estrela-x', `${55 + Math.random() * 40}%`);
      estrelaCadente.style.setProperty('--estrela-y', `${Math.random() * 40}%`);
      estrelaCadente.classList.remove('ativa');
      void estrelaCadente.offsetWidth;
      estrelaCadente.classList.add('ativa');
      programarEstrela();
    }, 5000 + Math.random() * 8000);
  }

  const elementosParallax = document.querySelectorAll('.luz, .sigilo');
  function atualizarParallax() {
    if (quadroParallax) return;
    quadroParallax = window.requestAnimationFrame(() => {
      const rolagem = movimentoReduzido.matches ? 0 : window.scrollY;
      elementosParallax.forEach((elemento, indice) => {
        elemento.style.setProperty('--parallax-y', `${-Math.round(rolagem * (.025 + indice * .009))}px`);
      });
      quadroParallax = 0;
    });
  }

  window.addEventListener('resize', ajustarCanvas, { passive: true });
  document.addEventListener('visibilitychange', atualizarParticulas);
  window.addEventListener('scroll', atualizarParallax, { passive: true });
  telaPequena.addEventListener('change', ajustarCanvas);
  movimentoReduzido.addEventListener('change', atualizarParticulas);
  movimentoReduzido.addEventListener('change', atualizarParallax);
  ajustarCanvas();
  atualizarParallax();
  atualizarParticulas();
})();
