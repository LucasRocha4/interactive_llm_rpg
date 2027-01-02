// Entrypoint único das ilhas React. Cada ilha só monta se o seu container existir no DOM
// e é carregada sob demanda (chunk separado). Falhas nunca propagam para a página Django.
import './tetragon.css';

const ILHAS = [
  ['tetragon-bg-root', () => import('./islands/BackgroundIsland.jsx')],
  ['tetragon-intro-carousel-root', () => import('./islands/IntroCarouselIsland.jsx')],
  ['tetragon-dice-preview-root', () => import('./islands/DicePreviewIsland.jsx')],
  ['tetragon-dice-root', () => import('./islands/DiceIsland.jsx')],
];

for (const [id, carregar] of ILHAS) {
  const container = document.getElementById(id);
  if (!container) continue;
  carregar()
    .then((modulo) => modulo.montar(container))
    .catch((erro) => console.warn(`[Tetragon] ilha #${id} indisponível; mantendo o fallback do servidor.`, erro));
}
