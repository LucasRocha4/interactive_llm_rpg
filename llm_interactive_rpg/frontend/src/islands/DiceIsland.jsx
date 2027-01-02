import { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { criarDado } from '../lib/diceEngine.js';

/*
 * API pública (também via CustomEvent 'tetragon:dice:roll' com detail = opções):
 *   const { settled, closed, cancel } = window.TetragonDice.roll({
 *     sides: 20,                       // apenas d20 é renderizado
 *     result: 17 | Promise | () => Promise<number | { resultado, total, label, modifier }>,
 *                                      // se for função, é chamada quando o jogador arremessa;
 *                                      // o número SEMPRE vem do motor de regras (backend).
 *     label, modifier, total,          // texto de apoio (opcional)
 *     waitingText, onSettled, onError,
 *   });
 */
let abrirRolagem = null;
let atual = null;

function normalizar(bruto, opts) {
  const o = typeof bruto === 'object' && bruto !== null ? bruto : { resultado: bruto };
  return {
    resultado: Number(o.resultado ?? o.result),
    total: o.total ?? opts.total,
    modifier: o.modifier ?? opts.modifier,
    label: o.label ?? opts.label,
    destaque: o.destaque ?? o.outcome ?? opts.outcome,
  };
}

function legendaFinal(info) {
  if (info.label) return info.label;
  if (Number.isFinite(info.total) && info.total !== info.resultado) {
    const mod = Number.isFinite(info.modifier) ? info.modifier : info.total - info.resultado;
    return `${info.resultado} ${mod >= 0 ? '+' : '−'} ${Math.abs(mod)} = ${info.total}`;
  }
  return `Resultado: ${info.resultado}`;
}

function Rolagem({ req, aoEncerrar }) {
  const canvas = useRef(null);
  const hit = useRef(null);
  const [estado, setEstado] = useState('entering');
  const [legenda, setLegenda] = useState('');
  const [erro, setErro] = useState('');
  const { opts } = req;

  useEffect(() => {
    const reduzido = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let info = null;
    const motor = criarDado({
      canvas: canvas.current,
      hit: hit.current,
      reduzido,
      aoEstado: (e) => {
        setEstado(e);
        if (e === 'dragging_rolling') setErro('');
        if (e === 'idle_glow' && opts.auto) window.setTimeout(() => req.motor?.lancar(), 350);
      },
      obterResultado: async () => {
        const bruto = typeof opts.result === 'function' ? await opts.result() : await opts.result;
        info = normalizar(bruto, opts);
        return { resultado: info.resultado, destaque: info.destaque };
      },
      aoAssentar: (resultado, destaque) => {
        info = info ?? normalizar(resultado, opts);
        setLegenda(legendaFinal(info));
        const payload = { ...info, resultado, destaque };
        opts.onSettled?.(payload);
        req.resolverAssentado(payload);
      },
      aoErro: (e) => {
        setErro(e?.message || 'Não foi possível rolar o dado. Tente de novo.');
        opts.onError?.(e);
      },
      aoFechar: () => aoEncerrar(),
    });
    req.motor = motor;
    return () => motor.destruir();
  }, [req]); // eslint-disable-line react-hooks/exhaustive-deps

  const dica = estado === 'idle_glow'
    ? 'Segure e arraste o dado — ou toque / Enter'
    : estado === 'dragging_rolling' && !erro ? (opts.waitingText || '') : '';

  return (
    <div className="tg-dado" data-estado={estado}>
      <canvas ref={canvas} className="tg-dado__canvas" aria-hidden="true" />
      <div
        ref={hit}
        className="tg-dado__alvo"
        tabIndex={0}
        role="button"
        aria-label={`Dado de ${opts.sides || 20} lados. Segure e arraste para rolar, ou pressione Enter ou Espaço.`}
      />
      <p className={`tg-dado__legenda${estado === 'settled' ? ' tg-dado__legenda--final' : ''}`} aria-hidden={!legenda && !dica && !erro}>
        {erro ? <span role="alert" className="tg-dado__erro">{erro}</span> : estado === 'settled' ? legenda : dica}
      </p>
      <p className="tg-so-leitor" role="status" aria-live="polite">{estado === 'settled' ? `Resultado do dado: ${legenda}` : ''}</p>
    </div>
  );
}

function Overlay() {
  const [req, setReq] = useState(null);
  useEffect(() => {
    abrirRolagem = (novo) => setReq(novo);
    return () => { abrirRolagem = null; };
  }, []);
  if (!req) return null;
  return <Rolagem key={req.id} req={req} aoEncerrar={() => { req.resolverAssentado(null); req.resolverFechado(); if (atual === req) atual = null; setReq(null); }} />;
}

let contador = 0;
function roll(opts = {}) {
  if (!abrirRolagem) throw new Error('Ilha do dado ainda não montada.');
  atual?.motor?.destruir();
  atual?.resolverAssentado?.(null);
  atual?.resolverFechado?.();
  const req = { id: ++contador, opts, motor: null };
  req.settled = new Promise((r) => { req.resolverAssentado = r; });
  req.closed = new Promise((r) => { req.resolverFechado = r; });
  atual = req;
  abrirRolagem(req);
  return {
    settled: req.settled,
    closed: req.closed,
    cancel: () => { req.motor?.cancelar(); },
  };
}

export function montar(container) {
  window.TetragonDice = Object.freeze({ roll, ready: true });
  window.addEventListener('tetragon:dice:roll', (e) => roll(e.detail || {}));
  createRoot(container).render(<Overlay />);
  window.dispatchEvent(new CustomEvent('tetragon:dice:ready'));
}
