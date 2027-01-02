// Rodar: node --test tests/
import test from 'node:test';
import assert from 'node:assert/strict';
import { orientacaoDaFace, qAngulo } from '../src/lib/diceGeometry.js';

const DT = 1 / 60;
let W = 6000, H = 6000; // grande: sem quiques nas bordas, para medir só o assentamento

function ambiente() {
  let cb = null, ts = 0;
  const alvos = {};
  const ctx = new Proxy({}, { get: (_, k) => (k === 'createRadialGradient' || k === 'createLinearGradient' ? () => ({ addColorStop() {} }) : () => ({ width: 0 })), set: () => true });
  globalThis.window = { innerWidth: W, innerHeight: H, devicePixelRatio: 1, addEventListener() {}, removeEventListener() {}, setTimeout: (f, ms) => { if (ms <= 300) f(); return 1; }, clearTimeout() {} };
  globalThis.requestAnimationFrame = (f) => { cb = f; return 1; };
  globalThis.cancelAnimationFrame = () => {};
  globalThis.performance = { now: () => ts };
  const el = () => ({ style: {}, addEventListener(t, f) { alvos[t] = f; }, removeEventListener() {}, focus() {}, setPointerCapture() {}, releasePointerCapture() {} });
  const canvas = { ...el(), getContext: () => ctx };
  const quadro = () => { ts += DT * 1000; const f = cb; cb = null; f(ts); };
  return { canvas, hit: el(), quadro };
}

// Giro corretivo = o dado quase para de girar com a face ainda longe e só então gira até ela.
// Depois do pico de giro, no primeiro quadro em que a rotação quase cessa (< 0,01 rad/quadro),
// a face sorteada já tem de estar voltada para cima, e assim permanecer.
function semGiroCorretivo(tr) {
  const pico = tr.reduce((m, t, i) => (t.salto > tr[m].salto ? i : m), 0);
  const parou = tr.findIndex((t, i) => i > pico && t.salto < 0.01);
  assert.ok(parou > 0, 'a rotação chegou a cessar');
  tr.slice(parou).forEach((t) => assert.ok(t.err < 0.6, `face errada (${t.err.toFixed(3)} rad) depois de o giro cessar`));
}

async function rolar({ resultado, reduzido = false, atraso = 0 }) {
  const { canvas, hit, quadro } = ambiente();
  const { criarDado } = await import(`../src/lib/diceEngine.js?${Math.random()}`);
  let estado = '', assentou = null, pronto = false;
  const dado = criarDado({
    canvas, hit, reduzido,
    aoEstado: (e) => { estado = e; },
    obterResultado: () => new Promise((r) => setTimeout(() => r({ resultado }), 0)).then((v) => (atraso ? new Promise((r) => { const i = setInterval(() => { if (pronto) { clearInterval(i); r(v); } }, 0); }) : v)),
    aoAssentar: (n) => { assentou = n; },
  });
  const passos = async (n, ate) => { for (let i = 0; i < n && !(ate && ate()); i++) { quadro(); await new Promise((r) => setImmediate(r)); } };
  await passos(400, () => estado === 'idle_glow');
  dado.lancar();
  const alvo = orientacaoDaFace(resultado);
  const tr = []; // trilha de erro angular por quadro
  let antes = null, pos = null, frames = 0;
  for (let i = 0; i < 900 && estado !== 'settled'; i++) {
    if (atraso && i === atraso) pronto = true;
    await passos(1);
    const q = dado.orientacao();
    const [px, py] = dado.posicao();
    tr.push({ estado, err: qAngulo(q, alvo), salto: antes ? qAngulo(q, antes) : 0, mov: pos ? Math.hypot(px - pos[0], py - pos[1]) : 0 });
    pos = [px, py];
    antes = q; frames = i;
  }
  const qSettled = dado.orientacao();
  await passos(30);
  return { dado, estado, assentou, alvo, tr, qSettled, depois: dado.orientacao(), frames };
}

for (const n of [1, 7, 20]) {
  test(`face ${n}: chega à face durante a desaceleração, sem giro depois de settled`, async () => {
    const r = await rolar({ resultado: n });
    assert.equal(r.estado, 'settled');
    assert.equal(r.assentou, n);
    assert.ok(qAngulo(r.qSettled, r.alvo) < 1e-3, 'face sorteada voltada para cima ao settled');
    assert.ok(qAngulo(r.qSettled, r.depois) < 1e-6, 'não gira depois de settled');
    // sem giro corretivo: o erro angular nunca volta a crescer no final e o último quadro não salta
    semGiroCorretivo(r.tr);
  });
}

test('resultado chegando com o dado quase parado: transição contínua até a face', async () => {
  const r = await rolar({ resultado: 13, atraso: 240 });
  assert.equal(r.estado, 'settled');
  assert.ok(qAngulo(r.qSettled, r.alvo) < 1e-3);
  // girar parado é o defeito: depois da chegada, todo giro acima do balanço de espera (0,02 rad/quadro) vem com deslocamento
  r.tr.slice(240).forEach((t, i, v) => { if (t.salto > 0.02) assert.ok(t.mov > 0.05 || v[i + 1]?.mov > 0.05, `girou parado (quadro ${i}): giro ${t.salto.toFixed(3)} rad, deslocamento ${t.mov.toFixed(3)} px`); });
  assert.ok(Math.max(...r.tr.slice(240).map((t) => t.salto)) < 0.2, 'sem salto de orientação (giro contínuo até a face)');
  assert.ok(qAngulo(r.qSettled, r.depois) < 1e-6);
});

test('com quiques nas bordas: ainda converge para a face e fica parado', async () => {
  W = 900; H = 600;
  try {
    for (const n of [2, 19]) {
      const r = await rolar({ resultado: n });
      assert.equal(r.estado, 'settled');
      assert.ok(qAngulo(r.qSettled, r.alvo) < 1e-3);
      assert.ok(qAngulo(r.qSettled, r.depois) < 1e-6);
    }
  } finally { W = H = 6000; }
});

test('movimento reduzido: assenta direto na face sorteada', async () => {
  const r = await rolar({ resultado: 20, reduzido: true });
  assert.equal(r.estado, 'settled');
  assert.ok(qAngulo(r.qSettled, r.alvo) < 1e-3);
  assert.ok(qAngulo(r.qSettled, r.depois) < 1e-6);
});
