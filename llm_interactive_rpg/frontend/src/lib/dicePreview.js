// Miniatura do d20 do Tetragon (usada no card de exemplo do Hub). Mesma geometria e paleta do dado do jogo,
// parada no valor recebido. Hover/foco -> pontos luminosos; sair -> algarismos. Clique -> giro sóbrio.
import { FACES, VERTICES, orientacaoDaFace, qAxisAngle, qMul, qNorm, qSlerp, qToMat } from './diceGeometry.js';

const LUZ = (() => { const v = [-0.45, -0.6, 0.66]; const l = Math.hypot(...v); return v.map((x) => x / l); })();
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const suave = (t) => t * t * (3 - 2 * t);

export function criarPreview({ canvas, valor, reduzido }) {
  const ctx = canvas.getContext('2d');
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const lado = canvas.clientWidth || 96;
  canvas.width = canvas.height = Math.round(lado * dpr);
  const base = orientacaoDaFace(valor);
  let q = base, revelar = 1, alvo = 1, giro = null, tempo = 0, ultimo = 0, raf = 0, vivo = true;

  function desenhar() {
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, lado, lado);
    const cx = lado / 2, cy = lado / 2, R = lado * 0.42;
    const M = qToMat(q);
    const rot = (v) => [0, 1, 2].map((i) => M[i][0] * v[0] + M[i][1] * v[1] + M[i][2] * v[2]);
    const P = (v) => { const r = rot(v); return [cx + r[0] * R, cy + r[1] * R]; };
    const halo = ctx.createRadialGradient(cx, cy, R * 0.4, cx, cy, R * 1.6);
    halo.addColorStop(0, 'rgba(212,160,70,.22)'); halo.addColorStop(1, 'rgba(212,160,70,0)');
    ctx.fillStyle = halo; ctx.fillRect(0, 0, lado, lado);
    const vis = FACES.map((f) => ({ f, n: rot(f.normal) })).filter((x) => x.n[2] > 0.015).sort((a, b) => a.n[2] - b.n[2]);
    for (const { f, n } of vis) {
      const [a, b, c] = f.idx.map((i) => P(VERTICES[i]));
      const lamb = clamp(n[0] * LUZ[0] + n[1] * LUZ[1] + n[2] * LUZ[2], 0, 1);
      const t = 0.18 + 0.82 * lamb;
      ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.lineTo(c[0], c[1]); ctx.closePath();
      ctx.fillStyle = `rgb(${Math.round(20 + 84 * t)},${Math.round(11 + 19 * t)},${Math.round(14 + 32 * t)})`; ctx.fill();
      ctx.strokeStyle = `rgba(201,165,92,${0.32 + 0.4 * lamb})`; ctx.lineWidth = 1; ctx.lineJoin = 'round'; ctx.stroke();
    }
    for (const { f, n } of vis) {
      const facing = n[2];
      const p0 = P(f.centro);
      const pa = (1 - revelar) ** 1.4 * facing ** 0.8 * (0.72 + 0.28 * Math.sin(tempo * 3.1 + f.numero * 1.7));
      if (pa > 0.01) {
        const pr = R * (0.06 + 0.05 * facing);
        const g = ctx.createRadialGradient(p0[0], p0[1], 0, p0[0], p0[1], pr * 4);
        g.addColorStop(0, `rgba(255,226,150,${pa})`); g.addColorStop(0.3, `rgba(244,178,82,${pa * 0.7})`); g.addColorStop(1, 'rgba(244,178,82,0)');
        ctx.fillStyle = g; ctx.beginPath(); ctx.arc(p0[0], p0[1], pr * 4, 0, Math.PI * 2); ctx.fill();
      }
      const ta = clamp((revelar - 0.3) / 0.7, 0, 1);
      if (ta > 0.01 && facing > 0.2) {
        const e1 = rot(f.e1), e2 = rot(f.e2);
        const k = 0.0034 * R;
        const final = f.numero === valor;
        ctx.save(); ctx.translate(p0[0], p0[1]);
        ctx.transform(e1[0] * k, e1[1] * k, -e2[0] * k, -e2[1] * k, 0, 0);
        ctx.globalAlpha = ta * (final ? 1 : 0.45);
        ctx.font = '700 100px "Cormorant Garamond", Georgia, serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        if (final) { ctx.shadowColor = 'rgba(255,214,120,.9)'; ctx.shadowBlur = 20; }
        ctx.fillStyle = final ? '#ffe6a6' : '#e3c277';
        ctx.fillText(f.numero === 6 || f.numero === 9 ? `${f.numero}.` : String(f.numero), 0, 4);
        ctx.restore();
      }
    }
  }

  function passo(ts) {
    if (!vivo) return;
    const dt = Math.min((ts - (ultimo || ts)) / 1000, 0.05); ultimo = ts; tempo += dt;
    revelar += (alvo - revelar) * Math.min(1, dt * 8);
    if (giro) {
      giro.t += dt; const u = clamp(giro.t / 0.9, 0, 1);
      q = qNorm(qMul(qAxisAngle([0, 1, 0], suave(u) * Math.PI * 2), base));
      revelar = Math.abs(Math.cos(u * Math.PI)) ** 0.7; // pontos no meio do giro, número no fim
      if (u >= 1) { giro = null; q = base; alvo = 1; }
    }
    desenhar();
    raf = requestAnimationFrame(passo);
  }

  desenhar();
  if (!reduzido) raf = requestAnimationFrame(passo);

  return {
    mostrarPontos(b) {
      alvo = b ? 0 : 1;
      if (reduzido) { revelar = alvo; desenhar(); }
    },
    girar() {
      if (reduzido || giro) return;
      giro = { t: 0 };
    },
    destruir() { vivo = false; cancelAnimationFrame(raf); },
  };
}
