import { useEffect, useRef } from 'react';
import { createRoot } from 'react-dom/client';
import { criarPreview } from '../lib/dicePreview.js';

function Preview({ valor }) {
  const canvas = useRef(null);
  const dado = useRef(null);

  useEffect(() => {
    const reduzido = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    dado.current = criarPreview({ canvas: canvas.current, valor, reduzido });
    const girar = () => dado.current?.girar();
    window.addEventListener('tetragon:dicepreview:girar', girar);
    return () => {
      window.removeEventListener('tetragon:dicepreview:girar', girar);
      dado.current?.destruir();
    };
  }, [valor]);

  return (
    <div
      className="tg-preview"
      tabIndex={0}
      role="img"
      aria-label={`Dado de vinte lados mostrando ${valor}`}
      onPointerEnter={() => dado.current?.mostrarPontos(true)}
      onPointerLeave={() => dado.current?.mostrarPontos(false)}
      onFocus={() => dado.current?.mostrarPontos(true)}
      onBlur={() => dado.current?.mostrarPontos(false)}
      onClick={() => dado.current?.girar()}
    >
      <canvas ref={canvas} className="tg-preview__canvas" />
    </div>
  );
}

export function montar(container) {
  const valor = Number(container.dataset.valor) || 17;
  container.replaceChildren();
  createRoot(container).render(<Preview valor={valor} />);
}
