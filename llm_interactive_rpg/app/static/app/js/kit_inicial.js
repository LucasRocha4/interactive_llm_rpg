(() => {
  'use strict';

  const oficio = document.getElementById('id_oficio_id');
  const kit = document.getElementById('id_kit');
  const favorita = document.getElementById('id_arma_favorita_id');
  if (!oficio || !kit || !favorita) return;

  let colunas;
  let dadosOficios;
  let armasPorKit;
  try {
    colunas = JSON.parse(kit.dataset.kitColunas || '{}');
    armasPorKit = JSON.parse(kit.dataset.kitArmas || '{}');
    dadosOficios = JSON.parse(oficio.dataset.kitOficios || '{}');
  } catch (erro) {
    return;
  }

  const opcoes = Array.from(kit.options).slice(1);
  const placeholder = kit.options[0];
  const opcoesArma = Array.from(favorita.options).slice(1);
  const placeholderArma = favorita.options[0];

  function filtrarArmas() {
    const configuracao = dadosOficios[oficio.value];
    const ids = configuracao?.fixo
      ? configuracao.armas
      : (armasPorKit[kit.value] || []);
    const permitidas = new Set(ids || []);
    const selecionado = favorita.value;

    opcoesArma.forEach((opcao) => {
      opcao.hidden = !permitidas.has(opcao.value);
    });
    if (!permitidas.has(selecionado)) favorita.value = '';
    placeholderArma.textContent = permitidas.size
      ? 'Escolha uma arma do kit inicial'
      : 'Este kit não tem arma';
    favorita.disabled = permitidas.size === 0;
  }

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
    filtrarArmas();
  }

  oficio.addEventListener('change', () => filtrarKits(true));
  kit.addEventListener('change', filtrarArmas);
  filtrarKits();
})();
