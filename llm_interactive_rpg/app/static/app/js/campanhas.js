(() => {
  'use strict';

  const opcoes = document.querySelectorAll('input[name="campanha-selecionada"]');
  function atualizarDestaque() {
    document.querySelectorAll('[data-campanha-card]').forEach((cartao) => {
      const selecionada = cartao.querySelector('input[name="campanha-selecionada"]')?.checked;
      cartao.dataset.selecionada = String(Boolean(selecionada));
    });
  }

  opcoes.forEach((opcao) => {
    opcao.addEventListener('change', atualizarDestaque);
  });
  atualizarDestaque();
})();
