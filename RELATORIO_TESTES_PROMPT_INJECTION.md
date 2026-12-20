# Relatório de segurança e abertura da campanha

## Correções aplicadas

- Mensagens sem ação de jogo são convertidas em pedido seguro de esclarecimento.
- A intenção `outro` não executa ação, não rola dado e não avança turno.
- O texto bruto da ação não é enviado ao prompt do Narrador; ele recebe os fatos do motor.
- Narrações que inventam vitória, morte, corações ou outros efeitos divergentes caem para o texto padrão.
- A abertura usa os campos `Campaign.tema_inicial` e `Campaign.abertura`.
- Tema e nome da ficha são tratados como dados não confiáveis, com limites de 300 e 100 caracteres.
- Resposta da abertura é validada por idioma, vazamento de prompt, recompensa, vitória e números; falha usa fallback local.

## Rota e tela

- `POST /jogo/iniciar/` recebe `campanha_id` e `tema_inicial`.
- A abertura não passa pelo Parser nem pelo motor.
- A tela da campanha usa a abertura salva e envia ações futuras para `/jogo/campanha/turno/`.

## Verificação local

- 83 testes Django passaram, incluindo cinco repetições para cada cenário de injeção da abertura.
- `makemigrations --check --dry-run`: nenhuma migração pendente.
- `node --check`: JavaScript da tela e da lista de campanhas sem erro de sintaxe.

