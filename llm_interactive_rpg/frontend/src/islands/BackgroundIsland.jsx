import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import Grainient from '../components/reactbits/Grainient.jsx';
import { TEMAS } from '../lib/cenarios.js';

const BASE = TEMAS.livre.cores;

function webglLeve() {
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return false;
  if ((navigator.hardwareConcurrency || 4) <= 2) return false;
  if (window.matchMedia('(max-width: 640px)').matches && (navigator.deviceMemory || 4) <= 2) return false;
  try {
    return Boolean(document.createElement('canvas').getContext('webgl2'));
  } catch {
    return false;
  }
}

function Fundo() {
  const [cores, setCores] = useState(BASE);
  const [halo, setHalo] = useState(TEMAS.livre.halo);
  const [usarWebgl] = useState(webglLeve);

  useEffect(() => {
    const aoMudar = (e) => {
      if (e.detail?.cores) setCores(e.detail.cores);
      if (e.detail?.halo) setHalo(e.detail.halo);
    };
    window.addEventListener('tetragon:accent', aoMudar);
    return () => window.removeEventListener('tetragon:accent', aoMudar);
  }, []);

  return (
    <div className="tg-bg" aria-hidden="true">
      {usarWebgl && (
        <Grainient
          colors={cores}
          speed={0.35}
          flow={0.5}
          silk={0.25}
          grainAmount={0.12}
          contrast={1.05}
          saturation={0.9}
          interactive={false}
          clickSwirl={false}
        />
      )}
      <div className="tg-bg__halo" style={{ background: `radial-gradient(60% 55% at 50% 42%, ${halo}, transparent 70%)` }} />
      <div className="tg-bg__vinheta" />
    </div>
  );
}

export function montar(container) {
  document.body.classList.add('tg-com-fundo');
  createRoot(container).render(<Fundo />);
}
