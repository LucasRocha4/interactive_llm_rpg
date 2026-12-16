(() => {
  'use strict';

  document.querySelectorAll('[data-alternar-senha]').forEach((botao) => {
    const campo = document.getElementById(botao.dataset.alternarSenha);
    if (!campo) return;

    botao.addEventListener('click', () => {
      const mostrar = campo.type === 'password';
      campo.type = mostrar ? 'text' : 'password';
      botao.textContent = mostrar ? 'Ocultar' : 'Mostrar';
      botao.setAttribute('aria-label', `${mostrar ? 'Ocultar' : 'Mostrar'} senha`);
      botao.setAttribute('aria-pressed', String(mostrar));
      campo.focus();
    });
  });
})();
