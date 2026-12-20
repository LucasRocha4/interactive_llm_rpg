(() => {
  'use strict';

  const opcoes = document.querySelectorAll('input[name="campanha-selecionada"]');
  const botao = document.querySelector('.comecar-jogo');
  function atualizarDestaque() {
    document.querySelectorAll('[data-campanha-card]').forEach((cartao) => {
      const selecionada = cartao.querySelector('input[name="campanha-selecionada"]')?.checked;
      cartao.dataset.selecionada = String(Boolean(selecionada));
    });
    if (botao) botao.disabled = !document.querySelector('input[name="campanha-selecionada"]:checked');
  }

  opcoes.forEach((opcao) => {
    opcao.addEventListener('change', atualizarDestaque);
  });
  atualizarDestaque();
  botao?.addEventListener('click', () => {
    const selecionada = document.querySelector('input[name="campanha-selecionada"]:checked');
    if (!selecionada) return;
    const base = botao.dataset.urlBase || '/jogo/0/';
    window.location.assign(base.replace(/0\/$/, `${selecionada.value}/`));
  });
})();
