import('./dado3d.js').then(() => {
  window.dispatchEvent(new Event('dado3d-pronto'));
}).catch((erro) => {
  console.warn('Dado 3D indisponível; usando a versão 2D.', erro);
});
