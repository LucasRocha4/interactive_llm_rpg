(() => {
  'use strict';

  const oficio = document.getElementById('id_oficio_id');
  const kit = document.getElementById('id_kit');
  if (!oficio || !kit) return;

  let colunas;
  let dadosOficios;
  try {
    colunas = JSON.parse(kit.dataset.kitColunas || '{}');
    dadosOficios = JSON.parse(oficio.dataset.kitOficios || '{}');
  } catch (erro) {
    return;
  }

  const opcoes = Array.from(kit.options).slice(1);
  const placeholder = kit.options[0];

  function filtrarKits(limparSelecao = false) {
    const selecionado = oficio.options[oficio.selectedIndex];
    const configuracao = dadosOficios[oficio.value];
    const coluna = configuracao?.coluna;
    if (limparSelecao) kit.value = '';

    opcoes.forEach((opcao) => {
      opcao.hidden = !coluna || colunas[opcao.value] !== coluna;
    });

    placeholder.textContent = !oficio.value
      ? 'Selecione um ofício primeiro'
      : configuracao?.fixo
        ? 'Este ofício não exige kit'
        : 'Selecione um kit';
    kit.disabled = !selecionado?.value || !coluna;
  }

  oficio.addEventListener('change', () => filtrarKits(true));
  filtrarKits();
})();
