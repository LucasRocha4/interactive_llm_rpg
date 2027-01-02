(() => {
  'use strict';

  const chat = document.getElementById('chat');
  const frase = document.getElementById('frase');
  const movimentoReduzido = window.matchMedia('(prefers-reduced-motion: reduce)');

  // Alterna os arquétipos dos cartões com uma transição curta.
  const classesVisuais = [
    { nome: 'Lutador', icone: '⚔' },
    { nome: 'Curandeiro', icone: '✦' },
    { nome: 'Batedor', icone: '◈' },
    { nome: 'Atirador', icone: '➶' },
    { nome: 'Catador', icone: '◉' }
  ];
  const cartoesClasse = Array.from(document.querySelectorAll('[data-classe-card]'));
  const indicesClasse = cartoesClasse.map((_, indice) => indice);
  let intervaloClasses;

  function trocarClasse(cartao, indiceAtual) {
    const proximoIndice = (indiceAtual + 3) % classesVisuais.length;
    const novaClasse = classesVisuais[proximoIndice];
    const nome = cartao.querySelector('[data-classe-nome]');
    const icone = cartao.querySelector('.classe-icone');

    if (movimentoReduzido.matches) {
      nome.textContent = novaClasse.nome;
      icone.textContent = novaClasse.icone;
      return proximoIndice;
    }

    cartao.classList.remove('classe-entrada');
    cartao.classList.add('trocando');
    window.setTimeout(() => {
      nome.textContent = novaClasse.nome;
      icone.textContent = novaClasse.icone;
      cartao.classList.remove('trocando');
      cartao.classList.add('classe-entrada');
      window.setTimeout(() => cartao.classList.remove('classe-entrada'), 500);
    }, 240);
    return proximoIndice;
  }

  function iniciarTrocaClasses() {
    window.clearInterval(intervaloClasses);
    if (document.hidden || movimentoReduzido.matches || cartoesClasse.length === 0) return;
    intervaloClasses = window.setInterval(() => {
      cartoesClasse.forEach((cartao, indice) => {
        indicesClasse[indice] = trocarClasse(cartao, indicesClasse[indice]);
      });
    }, 4200);
  }

  document.addEventListener('visibilitychange', iniciarTrocaClasses);
  movimentoReduzido.addEventListener('change', iniciarTrocaClasses);
  iniciarTrocaClasses();

  // Mantém os destinos que já estavam definidos no hub.
  document.querySelectorAll('[data-rota]').forEach((botao) => {
    botao.addEventListener('click', () => {
      window.location.href = botao.dataset.rota;
    });
  });

  const roteiro = [
    { tipo: 'ia', nome: 'Narrador', texto: 'Na Taverna do Reino de Auria, o taverneiro empurra uma caneca e aponta a carga junto à porta. Escoltá-la até a Fenda do Meio paga oito peças. O que você faz?' },
    { tipo: 'p1', nome: 'Bongo', texto: 'Aceito o trabalho e sigo para a carroça.' },
    { tipo: 'ia', nome: 'Narrador', texto: 'Role um dado de manha, Bongo.', dado: true },
    { tipo: 'ia', nome: 'Narrador', texto: 'Um 17! O cocheiro percebe sua pressa e abre espaço na boleia.' },
    { tipo: 'p1', nome: 'Bongo', texto: 'Antes de partir, vou conferir a carga.' },
    { tipo: 'ia', nome: 'Narrador', texto: 'Sob a lona, a carga está intacta e pronta para a estrada até a Fenda do Meio.' }
  ];

  const espera = (milissegundos) => new Promise((resolver) => window.setTimeout(resolver, milissegundos));

  // O dado de exemplo é a miniatura React (#tetragon-dice-preview-root); aqui só pedimos um giro.
  async function rolarDado() {
    window.dispatchEvent(new CustomEvent('tetragon:dicepreview:girar'));
    await espera(movimentoReduzido.matches ? 0 : 950);
  }

  function adicionarMensagem(mensagem) {
    const bloco = document.createElement('div');
    bloco.className = `msg ${mensagem.tipo}`;
    const nome = document.createElement('span');
    nome.className = 'nome';
    nome.textContent = mensagem.nome;
    bloco.append(nome, document.createTextNode(mensagem.texto));
    chat.appendChild(bloco);
    // Remove as falas mais antigas até tudo caber (o transform da animação não conta no cálculo).
    const altura = () => Array.from(chat.children).reduce((soma, filho) => soma + filho.offsetHeight, 0) + 16 * (chat.children.length - 1);
    while (altura() > chat.clientHeight && chat.children.length > 1) chat.removeChild(chat.firstElementChild);
  }

  async function tocarCena() {
    while (true) {
      chat.replaceChildren();
      for (const mensagem of roteiro) {
        adicionarMensagem(mensagem);
        if (mensagem.dado) {
          await espera(600);
          await rolarDado();
        }
        await espera(2200);
      }
      await espera(3000);
    }
  }

  const frases = [
    'A taverna de Auria está cheia hoje, aventureiro.',
    'Os dados estão aquecidos e a mesa está pronta.',
    'Falam da Praga em voz baixa nas mesas do canto.',
    'O bardo afina o alaúde enquanto o fogo estala na lareira.',
    'Uma carta lacrada com cera vermelha espera por você.',
    'A névoa cobre a estrada, mas a aventura não espera.',
    'Há uma vaga na mesa do canto. Aceita uma jornada?'
  ];
  let fraseAtual = Math.floor(Math.random() * frases.length);
  frase.textContent = frases[fraseAtual];

  const intervaloFrases = window.setInterval(() => {
    frase.classList.add('some');
    window.setTimeout(() => {
      let proximaFrase;
      do { proximaFrase = Math.floor(Math.random() * frases.length); }
      while (proximaFrase === fraseAtual);
      fraseAtual = proximaFrase;
      frase.textContent = frases[fraseAtual];
      frase.classList.remove('some');
    }, 600);
  }, 8000);

  // Spotlight discreto: a luz dourada segue o ponteiro nas superfícies.
  document.querySelectorAll('.cartao-classe, .cena').forEach((superficie) => {
    superficie.addEventListener('pointermove', (evento) => {
      if (evento.pointerType === 'touch' || movimentoReduzido.matches) return;
      const caixa = superficie.getBoundingClientRect();
      superficie.style.setProperty('--mx', `${evento.clientX - caixa.left}px`);
      superficie.style.setProperty('--my', `${evento.clientY - caixa.top}px`);
    });
  });

  window.addEventListener('pagehide', () => window.clearInterval(intervaloFrases));
  tocarCena();
})();
