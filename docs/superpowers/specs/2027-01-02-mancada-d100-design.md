# Mancada com tabela d100

## Intent

Adicionar punições mecânicas além da desgraça engraçada quando o jogador tirar 1 natural em um d20.

## Goals

- Rolar um d100 somente após uma mancada de d20 do jogador.
- Mapear o resultado em 17 faixas de 1 a 100, com dois extremos piores e o centro mais leve.
- Registrar o resultado natural do d100 e a punição aplicada na rolagem.
- Aplicar punições reais já compatíveis com o motor: dano, condições temporárias, perda de recurso, desvantagem ou perda do próximo turno.

## Non-goals

- Aplicar a tabela a mancadas de inimigos controlados pelo narrador.
- Tornar o 1 natural diretamente mortal.
- Alterar o resultado crítico de 20 natural ou a lógica geral de sucesso/falha.

## Constraints

- A punição não pode chamar aleatoriedade novamente em ações que não tenham mancada.
- Uma mancada continua sendo falha mesmo com modificadores altos.
- O estado derrotado por 0 corações usa a condição existente `caido`; não usa morte direta.
- A tabela deve ser carregada em JSON pelas regras existentes.

## Approaches

1. Fazer a IA inventar uma punição livre. Foi descartada porque não seria determinística, não persistiria e não poderia ser validada pelo motor.
2. Aplicar texto fixo em casos de 1 natural. Foi descartada porque não entrega severidade proporcional ao d100.
3. **Tabela d100 de 17 faixas aplicada pelo motor:** selecionada por cobrir os resultados pedidos, manter regras auditáveis e reutilizar condições, inventário e corações já existentes.

## Table

| Faixa | Punição |
|---|---|
| 1-6 | Perde 3 corações e fica Caído |
| 7-12 | Perde 2 corações e fica Derrubado |
| 13-18 | Perde 2 corações e fica Zonzo |
| 19-24 | Perde 2 corações |
| 25-30 | Perde 1 coração e 1 recurso aleatório do inventário |
| 31-36 | Perde 1 coração e o próximo turno |
| 37-42 | Perde 1 coração |
| 43-48 | Desvantagem no próximo teste |
| 49-52 | Nenhum efeito mecânico além da mancada |
| 53-58 | Desvantagem no próximo teste |
| 59-64 | Perde 1 coração |
| 65-70 | Perde 1 coração e o próximo turno |
| 71-76 | Perde 1 coração e 1 recurso aleatório do inventário |
| 77-82 | Perde 2 corações |
| 83-88 | Perde 2 corações e fica Zonzo |
| 89-94 | Perde 2 corações e fica Derrubado |
| 95-100 | Perde 3 corações e fica Caído |
