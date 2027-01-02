import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import DepthCarousel from '../components/reactbits/DepthCarousel.jsx';
import GlareHover from '../components/reactbits/GlareHover.jsx';
import { CHAVE_ESCOLHA, temaDe } from '../lib/cenarios.js';

const LIVRE = { id: '', nome: 'Crie seu começo', texto_card: 'Escreva como a sua história se inicia.', resumo_curto: '', tema: 'livre' };

function lerCenarios() {
  try {
    const bruto = JSON.parse(document.getElementById('tetragon-cenarios')?.textContent || '[]');
    return Array.isArray(bruto) ? bruto : [];
  } catch {
    return [];
  }
}

function lembrada(itens) {
  try {
    const salvo = localStorage.getItem(CHAVE_ESCOLHA);
    const i = itens.findIndex((c) => c.id === salvo);
    return i >= 0 ? i : 0;
  } catch {
    return 0;
  }
}

function CartaoIntro({ cenario, ativo, rotuloAcao, aoEscolher }) {
  const tema = temaDe(cenario.id || 'livre');
  return (
    <article className="tg-intro" style={{ '--tg-accent': tema.halo }}>
      <div className="tg-intro__arte">
        {tema.imagem ? (
          <img src={`/static/app/images/cenarios/${tema.imagem}`} alt="" draggable={false} loading="lazy" />
        ) : (
          <span className="tg-intro__runa" aria-hidden="true">✒</span>
        )}
        <span className="tg-intro__regiao">{tema.regiao}</span>
      </div>
      <div className="tg-intro__corpo">
        <h3 className="tg-intro__titulo">{cenario.nome}</h3>
        <p className="tg-intro__texto">{cenario.texto_card}</p>
        <dl className="tg-intro__meta">
          <div><dt>Facção</dt><dd>{tema.faccao}</dd></div>
          <div><dt>Gancho</dt><dd>{tema.gancho}</dd></div>
          <div><dt>Tom</dt><dd>{tema.dificuldade}</dd></div>
        </dl>
        <GlareHover
          width="100%"
          height="auto"
          background="transparent"
          borderRadius="2px"
          borderColor="transparent"
          glareColor="#d9b766"
          variant="sheen"
          glareOpacity={0.28}
          transitionDuration={700}
          className="tg-intro__glare"
        >
          <button
            type="button"
            className="tg-botao tg-botao--ouro"
            tabIndex={ativo ? 0 : -1}
            onClick={(e) => { e.stopPropagation(); aoEscolher(cenario); }}
          >
            {rotuloAcao}
          </button>
        </GlareHover>
      </div>
    </article>
  );
}

function useCompacto() {
  const [compacto, setCompacto] = useState(() => window.matchMedia('(max-width: 640px)').matches);
  useEffect(() => {
    const mq = window.matchMedia('(max-width: 640px)');
    const aoMudar = () => setCompacto(mq.matches);
    mq.addEventListener('change', aoMudar);
    return () => mq.removeEventListener('change', aoMudar);
  }, []);
  return compacto;
}

function Carrossel({ modo, ctaHref, ctaRotulo }) {
  const compacto = useCompacto();
  const itens = useMemo(() => {
    const base = lerCenarios();
    return modo === 'modal' ? [...base, LIVRE] : base;
  }, [modo]);
  const inicial = useMemo(() => lembrada(itens), [itens]);
  const [indice, setIndice] = useState(inicial);
  const raiz = useRef(null);
  const atual = itens[indice];
  const tema = temaDe(atual?.id || 'livre');

  const anunciar = useCallback((cenario) => {
    const t = temaDe(cenario?.id || 'livre');
    window.dispatchEvent(new CustomEvent('tetragon:accent', { detail: { cores: t.cores, halo: t.halo, id: cenario?.id ?? '' } }));
  }, []);

  // Sincroniza: cor-tema global (fundo) e, no modal, o <input type="radio"> legado do Django.
  useEffect(() => {
    if (!atual) return;
    anunciar(atual);
    try { localStorage.setItem(CHAVE_ESCOLHA, atual.id); } catch { /* armazenamento indisponível */ }
    if (modo === 'modal') {
      const radio = document.querySelector(`#cartoes input[name="cenario"][value="${CSS.escape(atual.id)}"]`);
      if (radio && !radio.checked) {
        radio.checked = true;
        radio.dispatchEvent(new Event('change', { bubbles: true }));
      }
    }
  }, [atual, modo, anunciar]);

  const escolher = useCallback((cenario) => {
    if (modo === 'modal') {
      // Mesmo caminho de antes: o botão "Começar" do modal envia POST iniciar_jogo com CSRF.
      if (cenario.id === '') document.getElementById('inputContexto')?.focus();
      else document.getElementById('btnComecar')?.click();
    } else if (ctaHref) {
      window.location.assign(ctaHref);
    }
  }, [modo, ctaHref]);

  if (!itens.length) return null;

  const itensCarrossel = itens.map((c) => ({
    alt: c.nome,
    content: (
      <CartaoIntro
        cenario={c}
        ativo={c.id === atual?.id}
        rotuloAcao={modo === 'modal' ? (c.id === '' ? 'Escrever meu começo' : 'Começar esta introdução') : 'Escolher esta introdução'}
        aoEscolher={escolher}
      />
    ),
  }));

  return (
    <div ref={raiz} className={`tg-carrossel tg-carrossel--${modo}`} style={{ '--tg-halo': tema.halo }}>
      <div className="tg-carrossel__backdrop" aria-hidden="true" />
      <DepthCarousel
        items={itensCarrossel}
        initialIndex={inicial}
        cardWidth={compacto ? 330 : modo === 'modal' ? 380 : 460}
        cardHeight={compacto ? 500 : modo === 'modal' ? 490 : 470}
        radius={3}
        tint="#120b0d"
        depth={180}
        spread={compacto ? 34 : modo === 'modal' ? 120 : 170}
        tilt={16}
        visibleCards={2}
        falloff={0.3}
        blur={3}
        duration={800}
        ease="power3.out"
        autoplay={false}
        ariaLabel="Escolha de introdução"
        className="tg-depth"
        onChange={(i) => setIndice(i)}
        onActivate={(i) => { setIndice(i); if (modo === 'modal') escolher(itens[i]); }}
      />
      {modo === 'home' && atual && (
        <div className="tg-selecionada" aria-live="polite">
          <p className="tg-selecionada__resumo">
            <span className="tg-selecionada__rotulo">Introdução selecionada</span>
            <strong>{atual.nome}</strong>
            <span>{atual.resumo_curto}</span>
          </p>
          <a className="tg-botao tg-botao--ouro tg-botao--grande" href={ctaHref || '#'}>
            {ctaRotulo || 'Iniciar Crônica'} · {atual.nome}
          </a>
        </div>
      )}
    </div>
  );
}

export function montar(container) {
  const modo = container.dataset.modo === 'modal' ? 'modal' : 'home';
  if (modo === 'modal') document.getElementById('cartoes')?.classList.add('tg-ilha-ativa');
  container.hidden = false;
  createRoot(container).render(
    <Carrossel modo={modo} ctaHref={container.dataset.ctaHref} ctaRotulo={container.dataset.ctaRotulo} />,
  );
}
