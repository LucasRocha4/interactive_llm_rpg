// Motor do dado do Tetragon: canvas 2D + física própria em requestAnimationFrame.
//
// Máquina de estados (data-estado no overlay):
//   entering        -> lançamento vindo de baixo, 2 quiques, para no centro
//   idle_glow       -> repouso; faces só como pontos luminosos (runas acesas)
//   dragging_rolling-> segurar/arrastar, soltar com inércia + atrito + colisão nas bordas
//   settled         -> assenta na face com o valor ditado pelo backend
//   (dismissing/closed são transições internas de saída)
//
// O frontend NUNCA sorteia o resultado: `obterResultado()` devolve o número do motor de regras.
import { FACES, VERTICES, orientacaoDaFace, qAngulo, qAxisAngle, qMul, qNorm, qToMat } from './diceGeometry.js';

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const suave = (t) => t * t * (3 - 2 * t);
const easeOut = (t) => 1 - (1 - t) ** 3;
const VFIM = 30; // px/s: abaixo disto o dado é considerado parado no assentamento
const ALTO = 1.0; // circunvolução do d20 = 1 unidade
const LUZ = (() => { const v = [-0.45, -0.6, 0.66]; const l = Math.hypot(...v); return v.map((x) => x / l); })();

function quaternionAleatorio() {
  const u = [Math.random(), Math.random(), Math.random()];
  return qNorm([
    Math.sqrt(1 - u[0]) * Math.sin(2 * Math.PI * u[1]), Math.sqrt(1 - u[0]) * Math.cos(2 * Math.PI * u[1]),
    Math.sqrt(u[0]) * Math.sin(2 * Math.PI * u[2]), Math.sqrt(u[0]) * Math.cos(2 * Math.PI * u[2]),
  ]);
}

export function criarDado({ canvas, hit, reduzido, aoEstado, obterResultado, aoAssentar, aoErro, aoFechar }) {
  const ctx = canvas.getContext('2d');
  let dpr = 1, W = 0, H = 0, R = 60;
  let estado = 'entering';
  let raf = 0, ultimo = 0, vivo = true;

  // corpo
  let x = 0, y = 0, z = 0, vx = 0, vy = 0;
  let q = quaternionAleatorio();
  let omega = [0, 0, 0];
  let opacidade = 0, escala = 1;
  let revelar = 0, revelarAlvo = 0;   // 0 = pontos luminosos, 1 = algarismos
  let tempo = 0;

  // entrada
  let entrada = null;
  // arrasto
  let ponteiro = null;               // { id, ox, oy, t0, x0, y0, moveu }
  let segurando = false;
  let dirUltima = [0, -1];
  // resultado
  let resultado = null;              // número do backend
  let buscando = false;
  let assentando = null;             // { t, dur, qt, qLivre } — qLivre: rolagem sem correção; o que se vê é qLivre + correção até a face
  let fimTimer = 0;
  let saida = null;
  let lancamentoAgendado = 0;
  let lift = 0;
  let pulsoBorda = 0;
  let destaque = null;               // 'critico' | 'sucesso' | 'falha'

  const mudar = (novo) => { estado = novo; aoEstado?.(novo); };

  function medir() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    W = window.innerWidth; H = window.innerHeight;
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
    canvas.style.width = `${W}px`; canvas.style.height = `${H}px`;
    R = clamp(Math.min(W, H) * 0.115, 48, 88);
    hit.style.width = hit.style.height = `${R * 2.1}px`;
    if (estado !== 'entering') { x = clamp(x, R + 8, W - R - 8); y = clamp(y, R + 8, H - R - 8); }
  }

  /* ---------- entrada: arco rápido + 2 quiques ---------- */
  function iniciarEntrada() {
    const cx = W / 2, cy = H / 2;
    const lado = (Math.random() - 0.5) * Math.min(W * 0.35, 260);
    entrada = { t: 0, T: 1900, x0: cx + lado * 1.4, y0: H + R * 2.6, xf: cx, yf: cy, spin: 9 + Math.random() * 4,
      eixo: (() => { const a = Math.random() * Math.PI * 2; return [Math.cos(a) * 0.8, Math.sin(a) * 0.8, 0.6]; })() };
    if (reduzido) { entrada.T = 260; }
    x = entrada.x0; y = entrada.y0; z = 0; opacidade = reduzido ? 0 : 1;
  }

  function atualizarEntrada(dt) {
    const e = entrada; e.t += dt * 1000;
    const u = clamp(e.t / e.T, 0, 1);
    if (reduzido) {
      x = e.xf; y = e.yf; z = 0; opacidade = suave(u);
    } else {
      const p = 1 - (1 - u) ** 2.3;                 // o solo "amortece" o avanço a cada quique
      x = e.x0 + (e.xf - e.x0) * p; y = e.y0 + (e.yf - e.y0) * p;
      const t1 = 0.38, t2 = 0.70, t3 = 0.90;
      if (u < t1) z = R * 2.4 * (1 - (u / t1) ** 2);                     // voo
      else if (u < t2) { const s = (u - t1) / (t2 - t1); z = R * 1.35 * 4 * s * (1 - s); } // 1º quique
      else if (u < t3) { const s = (u - t2) / (t3 - t2); z = R * 0.48 * 4 * s * (1 - s); } // 2º quique
      else z = 0;
      const amort = u < t1 ? 1 : u < t2 ? 0.6 : u < t3 ? 0.3 : 0;
      omega = [e.eixo[0] * e.spin * amort, e.eixo[1] * e.spin * amort, e.eixo[2] * e.spin * amort * 0.5];
      // toda batida inclina um pouco a mais o dado
      for (const tb of [t1, t2, t3]) if (Math.abs(u - tb) < 0.008) pulsoBorda = 1;
    }
    if (u >= 1) {
      z = 0; omega = [0, 0, 0]; entrada = null;
      x = W / 2; y = H / 2; opacidade = 1;
      mudar('idle_glow'); hit.focus({ preventScroll: true });
    }
  }

  /* ---------- rotação ---------- */
  function integrarGiro(dt, alvo, taxa) {
    for (let i = 0; i < 3; i++) omega[i] += (alvo[i] - omega[i]) * Math.min(1, dt * taxa);
    const w = Math.hypot(omega[0], omega[1], omega[2]);
    if (w > 1e-4) q = qNorm(qMul(qAxisAngle([omega[0] / w, omega[1] / w, omega[2] / w], w * dt), q));
  }
  const giroRolando = () => [-vy / R, vx / R, 0]; // rolagem sem deslizar (ω = n × v / r)

  /* ---------- lançamento / resultado ---------- */
  async function resolver() {
    if (buscando || resultado !== null) return;
    buscando = true;
    try {
      const v = await obterResultado();
      resultado = Math.round(Number(v?.resultado ?? v));
      destaque = v?.destaque ?? (resultado === 20 ? 'critico' : resultado === 1 ? 'falha' : null);
      if (!(resultado >= 1 && resultado <= 20)) throw new Error('Resultado do dado fora do intervalo.');
    } catch (erro) {
      resultado = null; buscando = false;
      aoErro?.(erro);
      // devolve o dado ao repouso para nova tentativa
      vx = vy = 0; revelarAlvo = 0; mudar('idle_glow'); hit.focus({ preventScroll: true });
    }
  }

  function lancar(vel, ang) {
    revelarAlvo = 1;
    vx = Math.cos(ang) * vel; vy = Math.sin(ang) * vel;
    if (estado !== 'dragging_rolling') mudar('dragging_rolling');
    resolver();
  }

  function lancamentoAutomatico() {
    if (estado !== 'idle_glow' || lancamentoAgendado) return;
    revelarAlvo = 1; mudar('dragging_rolling');
    const ang = Math.random() * Math.PI * 2;
    lancamentoAgendado = window.setTimeout(() => {
      lancamentoAgendado = 0;
      if (!vivo) return;
      if (reduzido) { resolver(); return; }
      lancar(1650 + Math.random() * 400, ang);
    }, reduzido ? 0 : 300);
  }

  // Roda a rolagem livre adiante (mesmas regras do loop: atrito, quiques, giro suavizado) até o dado parar
  // e devolve a orientação em que ela terminaria e quanto falta. `minimo`: duração mínima restante, em s.
  function preverFim(minimo) {
    let px = x, py = y, pvx = vx, pvy = vy, pq = q, t = 0;
    const pw = omega.slice(), dt = 1 / 60, m = R + 8, atrito = Math.exp(-2.4 * dt);
    while (t < 10 && (t < minimo || Math.hypot(pvx, pvy) > VFIM)) {
      pvx *= atrito; pvy *= atrito;
      const v = Math.hypot(pvx, pvy);
      if (v > 0) { const nv = Math.max(0, v - 120 * dt); pvx *= nv / v; pvy *= nv / v; }
      px += pvx * dt; py += pvy * dt;
      if (px < m) { px = m; pvx = Math.abs(pvx) * 0.68; }
      if (px > W - m) { px = W - m; pvx = -Math.abs(pvx) * 0.68; }
      if (py < m) { py = m; pvy = Math.abs(pvy) * 0.68; }
      if (py > H - m) { py = H - m; pvy = -Math.abs(pvy) * 0.68; }
      const alvo = [-pvy / R, pvx / R, 0];
      for (let i = 0; i < 3; i++) pw[i] += (alvo[i] - pw[i]) * Math.min(1, dt * 14);
      const w = Math.hypot(pw[0], pw[1], pw[2]);
      if (w > 1e-4) pq = qNorm(qMul(qAxisAngle([pw[0] / w, pw[1] / w, pw[2] / w], w * dt), pq));
      t += dt;
    }
    return { qFim: pq, T: t };
  }

  function iniciarAssentamento() {
    const qt = orientacaoDaFace(resultado);
    // Resultado chegou com o dado parado (o backend costuma demorar mais que o arremesso): girar parado
    // é o defeito. Ele recebe um empurrão rumo ao centro e chega à face rolando, já em movimento.
    if (!reduzido && Math.hypot(vx, vy) < 260) {
      const dx = W / 2 - x, dy = H / 2 - y, l = Math.hypot(dx, dy);
      const [ux, uy] = l > R ? [dx / l, dy / l] : dirUltima;
      vx = ux * 520; vy = uy * 520;
    }
    const ang = qAngulo(q, qt);
    assentando = { t: 0, dur: reduzido ? 0.01 : 0.55 + 0.45 * (ang / Math.PI), qLivre: q, qt };
  }

  /* ---------- ponteiro ---------- */
  function aoPressionar(e) {
    if (estado === 'settled') { fechar(); return; }
    if (estado === 'entering' || estado === 'dismissing' || (estado === 'dragging_rolling' && !segurando && resultado === null && buscando)) return;
    if (estado === 'dragging_rolling' && ponteiro) return;
    e.preventDefault();
    hit.setPointerCapture(e.pointerId);
    ponteiro = { id: e.pointerId, ox: e.clientX - x, oy: e.clientY - y, t0: performance.now(), x0: e.clientX, y0: e.clientY, moveu: false, ax: e.clientX, ay: e.clientY, at: performance.now() };
    segurando = true; revelarAlvo = 1; assentando = null;
    if (estado !== 'dragging_rolling') mudar('dragging_rolling');
    vx = vy = 0;
  }

  function aoMover(e) {
    if (!ponteiro || e.pointerId !== ponteiro.id) return;
    if (!ponteiro.moveu && Math.hypot(e.clientX - ponteiro.x0, e.clientY - ponteiro.y0) > 8) ponteiro.moveu = true;
    ponteiro.ax = e.clientX; ponteiro.ay = e.clientY; ponteiro.at = performance.now();
  }

  function aoSoltar(e) {
    if (!ponteiro || e.pointerId !== ponteiro.id) return;
    const p = ponteiro; ponteiro = null; segurando = false;
    try { hit.releasePointerCapture(e.pointerId); } catch { /* já liberado */ }
    const curto = performance.now() - p.t0 < 280;
    if (!p.moveu && curto) {           // toque/clique rápido = arremesso automático
      estado = 'idle_glow'; revelarAlvo = 1;
      lancamentoAutomatico();
      return;
    }
    const v = Math.hypot(vx, vy);
    if (v < 260) {                      // soltou parado: dá um empurrão suave na última direção
      lancar(300, Math.atan2(dirUltima[1], dirUltima[0]));
    } else {
      lancar(Math.min(v, 3400), Math.atan2(vy, vx));
    }
  }

  function aoTecla(e) {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      if (estado === 'idle_glow') lancamentoAutomatico();
      else if (estado === 'settled') fechar();
    } else if (e.key === 'Escape' && estado === 'settled') { e.preventDefault(); fechar(); }
  }

  /* ---------- saída ---------- */
  function fechar(forcar = false) {
    if (estado === 'dismissing' || estado === 'closed') return;
    if (estado !== 'settled' && !forcar) return;
    window.clearTimeout(fimTimer);
    mudar('dismissing');
    saida = { t: 0, dur: reduzido ? 120 : 520, x0: x, y0: y };
  }

  /* ---------- loop ---------- */
  function passo(ts) {
    if (!vivo) return;
    const dt = Math.min((ts - (ultimo || ts)) / 1000, 0.033); ultimo = ts; tempo += dt;
    revelar += (revelarAlvo - revelar) * Math.min(1, dt * (reduzido ? 60 : 9));
    if (Math.abs(revelarAlvo - revelar) < 0.003) revelar = revelarAlvo;
    pulsoBorda = Math.max(0, pulsoBorda - dt * 4);

    if (estado === 'entering') {
      atualizarEntrada(dt);
      integrarGiro(dt, omega, 40);
    } else if (estado === 'dragging_rolling') {
      if (segurando && ponteiro) {
        const alvoX = clamp(ponteiro.ax - ponteiro.ox, R + 8, W - R - 8);
        const alvoY = clamp(ponteiro.ay - ponteiro.oy, R + 8, H - R - 8);
        const nx = x + (alvoX - x) * Math.min(1, dt * 26), ny = y + (alvoY - y) * Math.min(1, dt * 26);
        const ivx = (nx - x) / Math.max(dt, 1e-3), ivy = (ny - y) / Math.max(dt, 1e-3);
        vx += (ivx - vx) * 0.35; vy += (ivy - vy) * 0.35;
        x = nx; y = ny;
        if (Math.hypot(vx, vy) > 40) { const l = Math.hypot(vx, vy); dirUltima = [vx / l, vy / l]; }
        lift += (R * 0.22 - lift) * Math.min(1, dt * 14);
        integrarGiro(dt, reduzido ? [0, 0, 0] : giroRolando(), 16);
      } else {
        lift += (0 - lift) * Math.min(1, dt * 10);
        {
          // inércia + atrito (viscoso + seco) + colisão elástica suave nas bordas
          const atrito = Math.exp(-2.4 * dt);
          vx *= atrito; vy *= atrito;
          const v = Math.hypot(vx, vy);
          if (v > 0) { const nv = Math.max(0, v - 120 * dt); vx *= nv / v; vy *= nv / v; }
          x += vx * dt; y += vy * dt;
          const m = R + 8;
          if (x < m) { x = m; vx = Math.abs(vx) * 0.68; pulsoBorda = 1; }
          if (x > W - m) { x = W - m; vx = -Math.abs(vx) * 0.68; pulsoBorda = 1; }
          if (y < m) { y = m; vy = Math.abs(vy) * 0.68; pulsoBorda = 1; }
          if (y > H - m) { y = H - m; vy = -Math.abs(vy) * 0.68; pulsoBorda = 1; }
          const parado = Math.hypot(vx, vy) < 70;
          if (resultado !== null && !assentando) { if (reduzido) vx = vy = 0; iniciarAssentamento(); }
          if (assentando) q = assentando.qLivre;
          const alvo = giroRolando(); // sem balanço de espera: dado parado não gira; o giro acompanha o movimento
          integrarGiro(dt, alvo, 14);
          if (assentando) assentando.qLivre = q;
        }
      }
      if (assentando) {
        const s = assentando; s.t += dt;
        // A rolagem segue integral (qLivre). Sobre ela aplica-se, aos poucos, a rotação fixa que leva o ponto onde
        // ela vai terminar até a face sorteada; ao parar, a correção está completa e q já é a face.
        const restante = Math.max(0, s.dur - s.t);
        const { qFim, T } = preverFim(restante);
        const f = suave(s.t / (s.t + T || 1));
        let d = qMul(s.qt, [-qFim[0], -qFim[1], -qFim[2], qFim[3]]);
        if (d[3] < 0) d = d.map((v) => -v);
        const sn = Math.hypot(d[0], d[1], d[2]);
        q = sn < 1e-9 ? s.qLivre : qNorm(qMul(qAxisAngle([d[0] / sn, d[1] / sn, d[2] / sn], 2 * Math.atan2(sn, d[3]) * f), s.qLivre));
        if (T === 0) {
          q = s.qt; assentando = null; vx = vy = 0; lift = 0; pulsoBorda = 1;
          mudar('settled');
          aoAssentar?.(resultado, destaque);
          hit.focus({ preventScroll: true });
          fimTimer = window.setTimeout(fechar, 3200);
        }
      }
    } else if (estado === 'dismissing') {
      saida.t += dt * 1000;
      const u = clamp(saida.t / saida.dur, 0, 1);
      opacidade = 1 - suave(u); escala = 1 - 0.35 * suave(u);
      y = saida.y0 + 30 * suave(u);
      if (u >= 1) { mudar('closed'); vivo = false; aoFechar?.(); return; }
    } else if (estado === 'settled') {
      omega = [0, 0, 0];
    }

    desenhar();
    raf = requestAnimationFrame(passo);
  }

  /* ---------- desenho ---------- */
  function desenhar() {
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    if (opacidade <= 0.001) { posicionarHit(); return; }
    const cx = x, cy = y - z - lift;
    const M = qToMat(q);
    const rot = (v) => [
      M[0][0] * v[0] + M[0][1] * v[1] + M[0][2] * v[2],
      M[1][0] * v[0] + M[1][1] * v[1] + M[1][2] * v[2],
      M[2][0] * v[0] + M[2][1] * v[1] + M[2][2] * v[2],
    ];
    const Rr = R * escala;
    ctx.globalAlpha = opacidade;

    // sombra projetada no "tampo" — acompanha a altura
    const zf = clamp((z + lift) / (R * 2.4), 0, 1);
    ctx.save();
    ctx.translate(x, y + Rr * 0.92);
    ctx.scale(1, 0.26);
    const sr = Rr * (1.0 + zf * 0.55);
    const sg = ctx.createRadialGradient(0, 0, 0, 0, 0, sr);
    sg.addColorStop(0, `rgba(0,0,0,${0.62 * (1 - zf * 0.75)})`);
    sg.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = sg; ctx.beginPath(); ctx.arc(0, 0, sr, 0, Math.PI * 2); ctx.fill();
    ctx.restore();

    // halo âmbar de repouso
    const brilho = estado === 'idle_glow' ? 0.22 + 0.06 * Math.sin(tempo * 2.2) : estado === 'settled' ? 0.3 : 0.1;
    const hg = ctx.createRadialGradient(cx, cy, Rr * 0.4, cx, cy, Rr * 2.1);
    hg.addColorStop(0, `rgba(212,160,70,${brilho})`); hg.addColorStop(1, 'rgba(212,160,70,0)');
    ctx.fillStyle = hg; ctx.beginPath(); ctx.arc(cx, cy, Rr * 2.1, 0, Math.PI * 2); ctx.fill();

    // faces
    const visiveis = [];
    for (const f of FACES) {
      const n = rot(f.normal);
      if (n[2] <= 0.015) continue;
      visiveis.push({ f, n });
    }
    visiveis.sort((a, b) => a.n[2] - b.n[2]);
    const P = (v) => { const r = rot(v); return [cx + r[0] * Rr, cy + r[1] * Rr]; };
    for (const { f, n } of visiveis) {
      const [a, b, c] = f.idx.map((i) => P(VERTICES[i]));
      const lamb = clamp(n[0] * LUZ[0] + n[1] * LUZ[1] + n[2] * LUZ[2], 0, 1);
      const t = 0.18 + 0.82 * lamb;
      const r = Math.round(20 + (104 - 20) * t), g = Math.round(11 + (30 - 11) * t), bl = Math.round(14 + (46 - 14) * t);
      ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.lineTo(c[0], c[1]); ctx.closePath();
      ctx.fillStyle = `rgb(${r},${g},${bl})`; ctx.fill();
      const ouro = 0.32 + 0.4 * lamb + pulsoBorda * 0.2 + (estado === 'settled' ? 0.15 : 0);
      ctx.strokeStyle = `rgba(201,165,92,${Math.min(ouro, 0.95)})`; ctx.lineWidth = 1.1; ctx.lineJoin = 'round'; ctx.stroke();
    }

    // pontos luminosos <-> algarismos
    const finalSettled = estado === 'settled' || (assentando && assentando.t > assentando.dur * 0.6);
    for (const { f, n } of visiveis) {
      const facing = n[2];
      const p0 = P(f.centro);
      const pisca = 0.72 + 0.28 * Math.sin(tempo * 3.1 + f.numero * 1.7);
      const ehFinal = finalSettled && f.numero === resultado;
      // pip (some enquanto revela)
      const pa = (1 - revelar) ** 1.4 * facing ** 0.8 * pisca;
      if (pa > 0.01) {
        const pr = Rr * (0.055 + 0.05 * facing) * (1 + revelar * 2.2);
        const gp = ctx.createRadialGradient(p0[0], p0[1], 0, p0[0], p0[1], pr * 4.2);
        gp.addColorStop(0, `rgba(255,226,150,${pa})`);
        gp.addColorStop(0.25, `rgba(244,178,82,${pa * 0.75})`);
        gp.addColorStop(1, 'rgba(244,178,82,0)');
        ctx.fillStyle = gp; ctx.beginPath(); ctx.arc(p0[0], p0[1], pr * 4.2, 0, Math.PI * 2); ctx.fill();
      }
      // algarismo
      const ta = clamp((revelar - 0.3) / 0.7, 0, 1);
      if (ta > 0.01 && facing > 0.12) {
        const e1 = rot(f.e1), e2 = rot(f.e2);
        const k = 0.0031 * Rr / 0.9 * (0.55 + 0.45 * ta);
        ctx.save();
        ctx.translate(p0[0], p0[1]);
        ctx.transform(e1[0] * k, e1[1] * k, -e2[0] * k, -e2[1] * k, 0, 0);
        ctx.globalAlpha = opacidade * ta * (ehFinal ? 1 : finalSettled ? 0.35 : 0.5 + 0.5 * facing);
        ctx.font = '700 100px "Cormorant Garamond", Georgia, "Times New Roman", serif';
        ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        const txt = f.numero === 6 || f.numero === 9 ? `${f.numero}.` : String(f.numero);
        if (ehFinal) {
          ctx.shadowColor = destaque === 'falha' ? 'rgba(170,60,60,.8)' : 'rgba(255,214,120,.95)';
          ctx.shadowBlur = 26;
        }
        ctx.fillStyle = ehFinal ? (destaque === 'falha' ? '#d8a9a0' : '#ffe6a6') : '#e3c277';
        ctx.fillText(txt, 0, 4);
        ctx.restore();
        ctx.globalAlpha = opacidade;
      }
    }
    // borda do resultado (sóbria)
    if (estado === 'settled') {
      ctx.strokeStyle = destaque === 'critico' ? 'rgba(255,220,130,.55)' : destaque === 'falha' ? 'rgba(150,60,60,.5)' : 'rgba(212,175,90,.35)';
      ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(cx, cy, Rr * 1.08, 0, Math.PI * 2); ctx.stroke();
    }
    ctx.globalAlpha = 1;
    posicionarHit();
  }

  function posicionarHit() {
    hit.style.transform = `translate(${x - R * 1.05}px, ${y - z - lift - R * 1.05}px)`;
    hit.style.pointerEvents = (estado === 'idle_glow' || estado === 'dragging_rolling' || estado === 'settled') ? 'auto' : 'none';
    hit.style.cursor = estado === 'settled' ? 'pointer' : segurando ? 'grabbing' : 'grab';
  }

  /* ---------- ciclo de vida ---------- */
  function ligar() {
    medir();
    iniciarEntrada();
    window.addEventListener('resize', medir);
    hit.addEventListener('pointerdown', aoPressionar);
    hit.addEventListener('pointermove', aoMover);
    hit.addEventListener('pointerup', aoSoltar);
    hit.addEventListener('pointercancel', aoSoltar);
    hit.addEventListener('keydown', aoTecla);
    aoEstado?.('entering');
    raf = requestAnimationFrame(passo);
  }

  function destruir() {
    vivo = false;
    cancelAnimationFrame(raf);
    window.clearTimeout(fimTimer); window.clearTimeout(lancamentoAgendado);
    window.removeEventListener('resize', medir);
    hit.removeEventListener('pointerdown', aoPressionar);
    hit.removeEventListener('pointermove', aoMover);
    hit.removeEventListener('pointerup', aoSoltar);
    hit.removeEventListener('pointercancel', aoSoltar);
    hit.removeEventListener('keydown', aoTecla);
  }

  ligar();
  return { fechar, cancelar: () => fechar(true), destruir, estado: () => estado, lancar: lancamentoAutomatico, orientacao: () => q, posicao: () => [x, y] };
}
