// Apresentação das introduções (arte, região, facção, cor-tema). Os dados de jogo
// (id, nome, texto_card, resumo_curto) continuam vindo do Django via json_script.
export const TEMAS = {
  auria: {
    regiao: 'Noroeste · Planícies douradas',
    faccao: 'Ordem da Vigília',
    gancho: 'Escolta de carga',
    dificuldade: 'Calma',
    imagem: 'auria.webp',
    cores: ['#0e0809', '#1f0f0c', '#3a2410', '#5a3d14', '#2a1010'],
    halo: 'rgba(190, 135, 40, .26)',
  },
  vesper: {
    regiao: 'Sudeste · Cânions de pedra vermelha',
    faccao: 'Conclave de Ferro',
    gancho: 'Carroça perdida',
    dificuldade: 'Perigosa',
    imagem: 'vesper.webp',
    cores: ['#0d0608', '#2a0a10', '#4e1016', '#6e2a1a', '#220e0e'],
    halo: 'rgba(150, 38, 36, .3)',
  },
  obsidiana: {
    regiao: 'Centro · Espinha de Obsidiana',
    faccao: 'Viajantes da Fenda',
    gancho: 'Uma visão e um nome: Kon',
    dificuldade: 'Enigmática',
    imagem: 'obsidiana.webp',
    cores: ['#09090a', '#161413', '#24231f', '#3a4238', '#1c1113'],
    halo: 'rgba(120, 140, 118, .22)',
  },
  livre: {
    regiao: 'Onde você quiser',
    faccao: 'Sem bandeira',
    gancho: 'Escreva o próprio começo',
    dificuldade: 'Sua escolha',
    imagem: null,
    cores: ['#0e0809', '#1e0c11', '#36121a', '#4a1a22', '#170b0f'],
    halo: 'rgba(201, 165, 92, .14)',
  },
};

export function temaDe(id) {
  return TEMAS[id] ?? TEMAS.livre;
}

export const CHAVE_ESCOLHA = 'tetragon:cenario';
