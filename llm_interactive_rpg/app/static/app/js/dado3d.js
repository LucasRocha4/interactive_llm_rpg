/* d20 em 3D (Three.js) dourado, no clima da home, com três estilos: 'realista', 'meio-termo' (padrão) e 'cartoon'.
 * Escolha com data-estilo no botão ou ?estilo=... na URL.
 * Expõe window.Dado3D.rolar(valor, duracaoMs): o resultado já vem decidido e o dado gira até a face certa.
 * Marcação: <button class="dado-3d" id="dadoGrande" data-modo="3d"><canvas></canvas></button> */
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const botao = document.getElementById('dadoGrande');
const ESTILO = new URLSearchParams(window.location.search).get('estilo') || botao.dataset.estilo || 'meio-termo';
const CARTOON = ESTILO === 'cartoon';
const REALISTA = ESTILO === 'realista';
const canvas = botao.querySelector('canvas');
const contexto = canvas.getContext('webgl2', { alpha: true, antialias: true });
if (!contexto) throw new Error('WebGL2 não disponível');
const renderizador = new THREE.WebGLRenderer({ canvas, context: contexto, alpha: true, antialias: true });
renderizador.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderizador.outputColorSpace = THREE.SRGBColorSpace;
if (!CARTOON) renderizador.toneMapping = THREE.ACESFilmicToneMapping;

const cena = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 20);
camera.position.set(0, 0, 4.6);

if (CARTOON) {
  // Luz simples: o gradiente do material toon a transforma em poucas faixas de cor.
  cena.add(new THREE.AmbientLight(0xffffff, 0.75));
  const luz = new THREE.DirectionalLight(0xfff0c8, 2.2);
  luz.position.set(-2.2, 3.2, 3.5);
  cena.add(luz);
} else {
  const pmrem = new THREE.PMREMGenerator(renderizador);
  cena.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  cena.add(new THREE.AmbientLight(0xffffff, REALISTA ? 0.1 : 0.3));
  const luz = REALISTA ? new THREE.PointLight(0xffe2a0, 18, 12) : new THREE.DirectionalLight(0xfff0c8, 2.1);
  luz.position.set(REALISTA ? 2.2 : -2.2, 2.8, 3.5);
  cena.add(luz);
}

// Geometria: icosaedro (20 faces). Cada face ganha uma célula própria no atlas de números (5 x 4).
const geometria = new THREE.IcosahedronGeometry(1, 0);
const pos = geometria.attributes.position;
const COLS = 5, LINS = 4, CEL_W = 204, CEL_H = 256;
const faces = [];
for (let i = 0; i < 20; i += 1) {
  const v = [0, 1, 2].map((k) => new THREE.Vector3().fromBufferAttribute(pos, i * 3 + k));
  const centro = v[0].clone().add(v[1]).add(v[2]).divideScalar(3);
  const normal = new THREE.Vector3().crossVectors(v[1].clone().sub(v[0]), v[2].clone().sub(v[0])).normalize();
  faces.push({ centro, normal, apice: v[0].clone().sub(centro), numero: 0 });
}
// Faces opostas somam 21, como num d20 de verdade.
let proximo = 1;
faces.forEach((f, i) => {
  if (f.numero) return;
  const j = faces.findIndex((g, k) => k !== i && g.normal.dot(f.normal) < -0.99);
  f.numero = proximo; faces[j].numero = 21 - proximo; proximo += 1;
});

const atlas = document.createElement('canvas');
atlas.width = COLS * CEL_W; atlas.height = LINS * CEL_H;
const g = atlas.getContext('2d');
const uvs = new Float32Array(60 * 2);
faces.forEach((f, i) => {
  const cx = (i % COLS) * CEL_W, cy = Math.floor(i / COLS) * CEL_H;
  const ap = [cx + CEL_W / 2, cy + 6], be = [cx + 4, cy + CEL_H - 6], bd = [cx + CEL_W - 4, cy + CEL_H - 6];
  const tri = [ap, be, bd];
  tri.forEach((p, k) => { uvs[(i * 3 + k) * 2] = p[0] / atlas.width; uvs[(i * 3 + k) * 2 + 1] = 1 - p[1] / atlas.height; });
  if (CARTOON) {
    g.fillStyle = '#f2c14e';
  } else {
    const grad = g.createRadialGradient(cx + CEL_W / 2, cy + CEL_H * 0.6, 8, cx + CEL_W / 2, cy + CEL_H * 0.6, CEL_H * 0.75);
    grad.addColorStop(0, REALISTA ? '#f6d77a' : '#f3c552'); grad.addColorStop(1, REALISTA ? '#c58a2c' : '#cf9530');
    g.fillStyle = grad;
  }
  g.fillRect(cx, cy, CEL_W, CEL_H);
  g.textAlign = 'center'; g.textBaseline = 'middle';
  g.font = `${REALISTA ? 700 : 800} ${f.numero > 9 ? 96 : 112}px "Cormorant Garamond", Georgia, serif`;
  if (!REALISTA) {
    g.fillStyle = CARTOON ? '#fff3c4' : 'rgba(255,243,196,.7)';
    g.fillText(String(f.numero), cx + CEL_W / 2 + (CARTOON ? 4 : 3), cy + CEL_H * 0.64 + (CARTOON ? 5 : 4));
  }
  g.fillStyle = REALISTA ? '#4a1420' : '#5b1a28';
  g.fillText(String(f.numero), cx + CEL_W / 2, cy + CEL_H * 0.64);
  if (f.numero === 6 || f.numero === 9) g.fillRect(cx + CEL_W / 2 - 22, cy + CEL_H * 0.64 + 52, 44, 7);
});
geometria.setAttribute('uv', new THREE.BufferAttribute(uvs, 2));
const textura = new THREE.CanvasTexture(atlas);
textura.colorSpace = THREE.SRGBColorSpace;
textura.anisotropy = 8;

let material;
if (CARTOON) {
  // Faixas do cel-shading: sombra, meio-tom e luz.
  const faixas = new THREE.DataTexture(new Uint8Array([70, 150, 255]), 3, 1, THREE.RedFormat);
  faixas.minFilter = faixas.magFilter = THREE.NearestFilter;
  faixas.needsUpdate = true;
  material = new THREE.MeshToonMaterial({ map: textura, gradientMap: faixas });
} else if (REALISTA) {
  material = new THREE.MeshPhysicalMaterial({ map: textura, metalness: 1, roughness: 0.4, clearcoat: 0.45, clearcoatRoughness: 0.2, flatShading: true, envMapIntensity: 0.95 });
} else {
  // Meio-termo: brilho suave de metal, facetas visíveis e contorno fino de desenho.
  material = new THREE.MeshStandardMaterial({ map: textura, metalness: 0.45, roughness: 0.5, flatShading: true, envMapIntensity: 0.45 });
}
const dado = new THREE.Mesh(geometria, material);
if (!REALISTA) {
  const contorno = new THREE.Mesh(geometria, new THREE.MeshBasicMaterial({ color: CARTOON ? 0x2a0a12 : 0x3a1018, side: THREE.BackSide }));
  contorno.scale.setScalar(CARTOON ? 1.055 : 1.032);
  dado.add(contorno);
}
dado.add(new THREE.LineSegments(
  new THREE.EdgesGeometry(geometria),
  new THREE.LineBasicMaterial({ color: CARTOON ? 0x7a3d12 : REALISTA ? 0xfff1b8 : 0x9a5f1e, transparent: REALISTA, opacity: REALISTA ? 0.55 : 1 })
));
const grupo = new THREE.Group();
grupo.add(dado);
cena.add(grupo);

// Orientação que deixa a face do número voltada para a câmera, com o número em pé.
function orientacaoDaFace(numero) {
  const f = faces.find((x) => x.numero === numero);
  const q1 = new THREE.Quaternion().setFromUnitVectors(f.normal, new THREE.Vector3(0, 0, 1));
  const a = f.apice.clone().applyQuaternion(q1);
  const qz = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), Math.PI / 2 - Math.atan2(a.y, a.x));
  return qz.multiply(q1);
}

function ajustarTamanho() {
  const lado = Math.round(botao.clientWidth) || 260;
  renderizador.setSize(lado, lado, false);
  renderizador.render(cena, camera);
}
new ResizeObserver(ajustarTamanho).observe(botao);
ajustarTamanho();

let animacao = null;
let repouso = orientacaoDaFace(20);
dado.quaternion.copy(repouso);
const suave = (t) => 1 - Math.pow(1 - t, 3);
const movimentoReduzido = window.matchMedia('(prefers-reduced-motion: reduce)');
let quadroPendente = 0;
let ocultoDesde = 0;

function quadro(agora) {
  quadroPendente = 0;
  const t = agora / 1000;
  if (animacao) {
    const p = Math.min((agora - animacao.inicio) / animacao.duracao, 1);
    const resto = 1 - suave(p);
    const giro = new THREE.Quaternion().setFromAxisAngle(animacao.eixo, resto * animacao.voltas * Math.PI * 2);
    dado.quaternion.copy(animacao.alvo).multiply(giro);
    grupo.position.y = Math.abs(Math.sin(p * Math.PI * 3)) * 0.38 * (1 - p);
    grupo.scale.setScalar(1 + Math.sin(p * Math.PI) * 0.1);
    if (p >= 1) { const fim = animacao.resolver; animacao = null; fim(); }
  } else {
    grupo.position.y = Math.sin(t * 1.4) * 0.05;
    grupo.scale.setScalar(1);
    dado.quaternion.copy(repouso);
  }
  renderizador.render(cena, camera);
  if (!document.hidden && (!movimentoReduzido.matches || animacao)) {
    quadroPendente = window.requestAnimationFrame(quadro);
  }
}
function iniciarQuadros() {
  if (!document.hidden && !quadroPendente) quadroPendente = window.requestAnimationFrame(quadro);
}
document.addEventListener('visibilitychange', () => {
  if (document.hidden) {
    ocultoDesde = performance.now();
    window.cancelAnimationFrame(quadroPendente);
    quadroPendente = 0;
  } else {
    if (animacao && ocultoDesde) animacao.inicio += performance.now() - ocultoDesde;
    ocultoDesde = 0;
    iniciarQuadros();
  }
});
movimentoReduzido.addEventListener('change', iniciarQuadros);
iniciarQuadros();

window.Dado3D = {
  atualizar() {
    ajustarTamanho();
    iniciarQuadros();
  },
  rolar(valor, duracao = 1900) {
    const alvo = orientacaoDaFace(valor);
    if (!duracao) {
      repouso = alvo;
      dado.quaternion.copy(alvo);
      grupo.position.y = 0;
      renderizador.render(cena, camera);
      return Promise.resolve();
    }
    return new Promise((resolver) => {
      repouso = alvo;
      animacao = {
        inicio: performance.now(), duracao, alvo, resolver,
        eixo: new THREE.Vector3(Math.random() - 0.5, Math.random() - 0.5, Math.random() - 0.5).normalize(),
        voltas: 3 + Math.random() * 2
      };
      iniciarQuadros();
    });
  }
};
